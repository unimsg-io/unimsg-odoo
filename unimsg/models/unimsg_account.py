import hashlib
import hmac
import logging
import mimetypes
import re
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from markupsafe import Markup

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.fields import Domain
from odoo.exceptions import UserError, ValidationError
from odoo.modules.registry import Registry
from odoo.tools import plaintext2html

from odoo.addons.unimsg.tools.phone_validation import (
    identifier_kind,
    normalize_digits,
    unimsg_phone_format,
)
from odoo.addons.unimsg.tools.unimsg_api import MEDIA_RETRY_DELAYS, UnimsgApi
from odoo.addons.unimsg.tools.unimsg_exception import UnimsgError

_logger = logging.getLogger(__name__)

PLATFORM_SELECTION = [
    ("whatsapp", "WhatsApp"),
    ("telegram", "Telegram"),
    ("instagram", "Instagram"),
    ("bale", "Bale"),
    ("rubika", "Rubika"),
    ("eitaa", "Eitaa"),
    ("webchat", "Live chat"),
    ("other", "Other"),
]

WEBHOOK_FIELDS = [
    "messages",
    "message_template_status_update",
    "template_category_update",
    "message_template_quality_update",
    "account_update",
    "phone_number_quality_update",
]


class UnimsgAccount(models.Model):
    """One unimsg App = one channel account (a WhatsApp/Telegram/... number)."""

    _name = "unimsg.account"
    _inherit = ["mail.thread"]
    _description = "Unimsg Account"

    name = fields.Char(string="Name", tracking=1)
    active = fields.Boolean(default=True, tracking=6)
    platform = fields.Selection(
        PLATFORM_SELECTION, required=True, default="whatsapp", tracking=7
    )
    platform_id = fields.Many2one(
        "unimsg.platform", compute="_compute_platform_id", string="Platform data"
    )
    platform_icon_url = fields.Char(compute="_compute_platform_icon_url", string="Icon")
    graph_base_url = fields.Char(
        string="Graph API URL",
        required=True,
        default="https://graph.unimsg.ir",
        tracking=8,
        help="Base URL of the unimsg Graph host, e.g. https://graph.unimsg.ir "
        "(an optional /vNN.N suffix is ignored by unimsg).",
    )

    app_uid = fields.Char(string="App ID", required=True, tracking=2)
    app_secret = fields.Char(
        string="App Secret", groups="unimsg.group_unimsg_admin", required=True
    )
    app_secret_previous = fields.Char(
        string="Previous App Secret",
        groups="unimsg.group_unimsg_admin",
        copy=False,
        help="Kept for 48 hours after a rotation so retried callbacks signed "
        "with the old secret are still accepted.",
    )
    app_secret_previous_at = fields.Datetime(copy=False)
    account_uid = fields.Char(string="Account ID", required=True, tracking=3)
    phone_uid = fields.Char(string="Phone Number ID", required=True, tracking=4)
    token = fields.Char(
        string="Access Token", required=True, groups="unimsg.group_unimsg_admin"
    )
    webhook_verify_token = fields.Char(
        string="Webhook Verify Token",
        groups="unimsg.group_unimsg_admin",
        copy=False,
        default=lambda self: secrets.token_urlsafe(18),
        readonly=True,
    )
    callback_url = fields.Char(
        string="Callback URL",
        compute="_compute_callback_url",
        copy=False,
        help="This account's own callback URL (it carries an opaque routing key). "
        "Register it again after upgrading; the shared /unimsg/webhook URL keeps "
        "working for accounts registered earlier.",
    )
    webhook_state = fields.Selection(
        [("unknown", "Not registered"), ("verified", "Registered"), ("error", "Error")],
        default="unknown",
        copy=False,
    )
    last_webhook_at = fields.Datetime(copy=False)

    allowed_company_ids = fields.Many2many(
        comodel_name="res.company",
        string="Allowed Company",
        default=lambda self: self.env.company,
    )
    notify_user_ids = fields.Many2many(
        comodel_name="res.users",
        default=lambda self: self.env.user,
        domain=[("share", "=", False)],
        required=True,
        tracking=5,
        help="Users to notify when a message is received and there is no "
        "template sent in the last 15 days",
    )

    window_policy = fields.Selection(
        [("off", "Off"), ("warn", "Warn"), ("enforce", "Enforce")],
        string="Reply window",
        default="enforce",
        required=True,
        help="Mirror of the App's service window. 'Enforce' disables the "
        "composer once the window has expired (WhatsApp: 24 hours); unimsg is "
        "the real enforcer and answers error 131047.",
    )
    debug_logging = fields.Boolean(
        string="Debug logging",
        help="Log the API requests and responses in order to ease debugging.",
    )
    window_hours = fields.Integer(string="Window (hours)", default=24)

    display_identifier = fields.Char(readonly=True, copy=False)
    connection_state = fields.Selection(
        [
            ("unknown", "Unknown"),
            ("connected", "Connected"),
            ("disconnected", "Disconnected"),
            ("error", "Error"),
        ],
        default="unknown",
        copy=False,
        readonly=True,
    )
    quality_rating = fields.Char(readonly=True, copy=False)
    messaging_limit_tier = fields.Char(readonly=True, copy=False)
    last_health_at = fields.Datetime(readonly=True, copy=False)
    connection_error = fields.Char(readonly=True, copy=False)

    templates_count = fields.Integer(compute="_compute_templates_count")
    messages_count = fields.Integer(compute="_compute_messages_count")

    _phone_uid_unique = models.Constraint(
        'unique(phone_uid, graph_base_url)',
        "The same phone number ID already exists",
    )
    _verify_token_unique = models.Constraint(
        'unique(webhook_verify_token)',
        "The webhook verify token must be unique.",
    )

    # ------------------------------------------------------------
    # CONSTRAINTS / COMPUTES
    # ------------------------------------------------------------

    @api.constrains("notify_user_ids")
    def _check_notify_user_ids(self):
        for account in self:
            if len(account.notify_user_ids) < 1:
                raise ValidationError(_("Users to notify is required"))

    @api.constrains("graph_base_url")
    def _check_graph_base_url(self):
        allow_http = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_bool("unimsg.allow_insecure_http")
        )
        for account in self:
            parts = urlsplit(account.graph_base_url or "")
            if not parts.netloc or parts.query or parts.fragment:
                raise ValidationError(_("The Graph API URL is not valid."))
            if parts.scheme != "https" and not (parts.scheme == "http" and allow_http):
                raise ValidationError(_("The Graph API URL must use https."))

    @api.constrains("window_hours")
    def _check_window_hours(self):
        for account in self:
            if account.window_hours < 1:
                raise ValidationError(_("The window must be at least one hour."))

    @api.depends("platform")
    def _compute_platform_id(self):
        Platform = self.env["unimsg.platform"]
        for account in self:
            account.platform_id = Platform._get_by_key(account.platform)

    def _webhook_key(self) -> str:
        """Opaque routing key of this account's own callback URL.

        ``<id>-<hmac>``: the id finds the account, the MAC (keyed with the
        database secret) makes the URL impossible to guess. The key only routes;
        the request signature is still verified with the account's App secret.
        """
        self.ensure_one()
        secret = self.env["ir.config_parameter"].sudo().get_str("database.secret")
        mac = hmac.new(
            (secret or "").encode(),
            msg=f"unimsg-webhook:{self.id}".encode(),
            digestmod=hashlib.sha256,
        ).hexdigest()
        return f"{self.id}-{mac[:16]}"

    @api.model
    def _find_by_webhook_key(self, key: str):
        """Return the account whose callback URL carries ``key`` (or empty)."""
        account_id, _sep, _mac = (key or "").partition("-")
        if not account_id.isdigit():
            return self.browse()
        account = self.sudo().browse(int(account_id)).exists()
        if account and hmac.compare_digest(account._webhook_key(), key):
            return account
        return self.browse()

    @api.depends("platform")
    def _compute_platform_icon_url(self):
        Platform = self.env["unimsg.platform"]
        for account in self:
            account.platform_icon_url = Platform._get_by_key(account.platform).icon_url

    def _compute_callback_url(self):
        for account in self:
            key = account._webhook_key() if account.id else ""
            account.callback_url = (
                f"{account.get_base_url()}/unimsg/webhook/{key}"
                if key
                else f"{account.get_base_url()}/unimsg/webhook"
            )

    def _compute_templates_count(self):
        counts = dict(
            self.env["unimsg.template"]
            .with_context(active_test=False)
            ._read_group([("account_id", "in", self.ids)], ["account_id"], ["__count"])
        )
        for account in self:
            account.templates_count = counts.get(account, 0)

    def _compute_messages_count(self):
        counts = dict(
            self.env["unimsg.message"]._read_group(
                [("account_id", "in", self.ids)], ["account_id"], ["__count"]
            )
        )
        for account in self:
            account.messages_count = counts.get(account, 0)

    @api.onchange("platform")
    def _onchange_platform(self):
        platform = self.env["unimsg.platform"]._get_by_key(self.platform)
        if platform:
            self.window_policy = "enforce" if platform.window_default else "off"

    # ------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------

    def write(self, vals):
        """Keep the previous App secret for 48 hours after a rotation."""
        if "app_secret" in vals:
            for account in self:
                old = account.sudo().app_secret
                if old and old != vals["app_secret"]:
                    super(UnimsgAccount, account).write(
                        dict(
                            vals,
                            app_secret_previous=old,
                            app_secret_previous_at=fields.Datetime.now(),
                        )
                    )
                else:
                    super(UnimsgAccount, account).write(vals)
            return True
        return super().write(vals)

    # ------------------------------------------------------------
    # BUTTONS
    # ------------------------------------------------------------

    def button_test_connection(self):
        """Test the credentials and refresh the health fields."""
        self.ensure_one()
        try:
            node = UnimsgApi(self).test_connection()
        except UnimsgError as err:
            self._set_health_error(str(err))
            raise UserError(str(err)) from err
        self._apply_phone_node(node)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": "success", "message": _("Credentials look good!")},
        }

    def button_register_webhook(self):
        """Register the callback URL on unimsg (hub.challenge handshake)."""
        self.ensure_one()
        if not self.callback_url.startswith("https://"):
            raise UserError(
                _(
                    "unimsg only accepts HTTPS callback URLs, but this database "
                    "builds %(url)s. Set the system parameter web.base.url to the "
                    "public https:// address of this Odoo (reachable from the "
                    "internet), then register again.",
                    url=self.callback_url,
                )
            )
        try:
            UnimsgApi(self).register_webhook(
                self.callback_url, self.sudo().webhook_verify_token, WEBHOOK_FIELDS
            )
        except UnimsgError as err:
            self.webhook_state = "error"
            raise UserError(str(err)) from err
        self.webhook_state = "verified"
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": "success", "message": _("Webhook registered.")},
        }

    def button_sync_unimsg_account_templates(self):
        """Create/update the templates of this account from unimsg."""
        self.ensure_one()
        try:
            response = UnimsgApi(self).list_templates(fetch_all=True)
        except UnimsgError as err:
            raise ValidationError(str(err)) from err
        # the same click refreshes the health fields (best effort)
        try:
            self._apply_phone_node(UnimsgApi(self).get_phone_node())
        except UnimsgError as err:
            self._set_health_error(str(err))

        Template = self.env["unimsg.template"]
        existing = Template.with_context(active_test=False).search(
            [("account_id", "=", self.id)]
        )
        existing_by_uid = {t.template_uid: t for t in existing}
        updated = created = 0
        create_vals = []
        for remote in response.get("data", []):
            template = existing_by_uid.get(str(remote["id"]))
            if template:
                updated += 1
                template._update_template_from_response(remote)
            else:
                created += 1
                create_vals.append(
                    Template._create_template_from_response(remote, self)
                )
        if create_vals:
            Template.create(create_vals)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Templates synchronized!"),
                "type": "success",
                "message": _(
                    "%(create_count)s were created, %(update_count)s were updated",
                    create_count=created,
                    update_count=updated,
                ),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def action_debug(self):
        """Enable the logging of the API requests."""
        self.ensure_one()
        previous = self.debug_logging
        self.debug_logging = True
        if previous:
            return None
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Warning"),
                "type": "warning",
                "message": _(
                    "Enabling debug logging stops medias (pictures, videos, pdf, "
                    "...) from being received."
                ),
            },
        }

    def action_stop_debug(self):
        """Disable the logging of the API requests."""
        self.ensure_one()
        self.debug_logging = False

    def _add_ir_log(self, name: str, message: str, func: str = ""):
        """Write an ``ir.logging`` line with a new cursor (survives a rollback)."""
        self.ensure_one()
        self.env.flush_all()
        db_name = self.env.cr.dbname
        try:
            with Registry(db_name).cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                env["ir.logging"].create(
                    {
                        "dbname": db_name,
                        "func": func,
                        "level": "DEBUG",
                        "line": "",
                        "message": message,
                        "name": name,
                        "path": f"unimsg.account,id={self.id},name={self.name}",
                        "type": "server",
                    }
                )
        except Exception:  # noqa: BLE001 - logging must never break a request
            _logger.warning("unimsg: debug log of account %s dropped", self.id)

    def action_open_templates(self):
        self.ensure_one()
        return {
            "name": _("Templates Of %(account_name)s", account_name=self.name),
            "view_mode": "list,form",
            "res_model": "unimsg.template",
            "domain": [("account_id", "=", self.id)],
            "type": "ir.actions.act_window",
            "context": {"default_account_id": self.id},
        }

    def action_open_messages(self):
        self.ensure_one()
        return {
            "name": _("Messages Of %(account_name)s", account_name=self.name),
            "view_mode": "list,graph",
            "res_model": "unimsg.message",
            "domain": [("account_id", "=", self.id)],
            "type": "ir.actions.act_window",
        }

    # ------------------------------------------------------------
    # HEALTH
    # ------------------------------------------------------------

    def _apply_phone_node(self, node: dict):
        """Store the health fields from a ``GET /{phone}`` answer."""
        status = (node.get("status") or "").upper()
        state = {"CONNECTED": "connected", "DISCONNECTED": "disconnected"}.get(
            status, "unknown"
        )
        self.write(
            {
                "display_identifier": node.get("display_phone_number")
                or node.get("verified_name"),
                "connection_state": state,
                "quality_rating": node.get("quality_rating"),
                "messaging_limit_tier": node.get("messaging_limit_tier"),
                "last_health_at": fields.Datetime.now(),
                "connection_error": False,
            }
        )

    def _set_health_error(self, message: str):
        self.write(
            {
                "connection_state": "error",
                "connection_error": (message or "")[:250],
                "last_health_at": fields.Datetime.now(),
            }
        )

    @api.model
    def _cron_refresh_health(self):
        """Refresh the connection state of every active account."""
        for account in self.search([]):
            try:
                account._apply_phone_node(UnimsgApi(account).get_phone_node())
            except Exception as err:  # noqa: BLE001 - never stop the cron
                account._set_health_error(str(err))

    @api.model
    def _cron_gc_previous_secret(self):
        """Forget previous App secrets older than 48 hours."""
        limit = fields.Datetime.now() - timedelta(hours=48)
        self.search(
            [
                ("app_secret_previous_at", "<", limit),
                ("app_secret_previous", "!=", False),
            ]
        ).write({"app_secret_previous": False, "app_secret_previous_at": False})

    # ------------------------------------------------------------
    # WEBHOOK SECURITY
    # ------------------------------------------------------------

    def _check_signature(self, raw: bytes, header: str) -> bool:
        """Check ``X-Hub-Signature-256`` against the current/previous secret."""
        self.ensure_one()
        if not header or not header.startswith("sha256=") or len(header) != 71:
            return False
        account = self.sudo()
        for secret in (account.app_secret, account.app_secret_previous):
            if not secret:
                continue
            expected = hmac.new(secret.encode(), msg=raw, digestmod=hashlib.sha256)
            if hmac.compare_digest(header[7:], expected.hexdigest()):
                return True
        return False

    # ------------------------------------------------------------
    # EVENT DISPATCH (called by the webhook event cron)
    # ------------------------------------------------------------

    def _process_webhook_event(self, field: str, value: dict):
        """Process one change of a webhook callback.

        Args:
            field: Graph change field (``messages``, ``message_template_*``...).
            value: the ``value`` of the change.
        """
        self.ensure_one()
        if field == "messages":
            self.env["unimsg.message"]._process_statuses(value, self)
            self._process_messages(value)
        elif field == "smb_message_echoes":
            self._process_echoes(value)
        elif field in (
            "message_template_status_update",
            "message_template_quality_update",
            "template_category_update",
        ):
            self.env["unimsg.template"]._process_webhook(field, value)
        elif field in ("account_update", "phone_number_quality_update"):
            self._process_account_event(field, value)
        else:
            _logger.warning("Unknown unimsg webhook field %s", field)
            return False
        return True

    def _process_account_event(self, field: str, value: dict):
        """Refresh the health of the account after an account-level callback."""
        self.ensure_one()
        vals = {"last_health_at": fields.Datetime.now()}
        event = (value.get("event") or "").upper()
        if field == "phone_number_quality_update" and value.get("current_limit"):
            vals["messaging_limit_tier"] = value["current_limit"]
        if event in ("DISABLED_UPDATE", "ACCOUNT_VIOLATION", "ACCOUNT_RESTRICTION"):
            vals["connection_state"] = "error"
            vals["connection_error"] = event.lower()
            self.message_post(body=_("Account event: %s", event.lower()))
        elif event in ("ACCOUNT_DISCONNECTED", "DISCONNECTED"):
            vals["connection_state"] = "disconnected"
            self.message_post(body=_("The channel was disconnected in unimsg."))
        self.write(vals)

    # ------------------------------------------------------------
    # INBOUND IDENTITY / CHANNEL LOOKUP
    # ------------------------------------------------------------

    def _normalize_identifier(self, identifier: str) -> str:
        """Return the canonical form of an inbound identifier."""
        self.ensure_one()
        identifier = normalize_digits((identifier or "").strip())
        if (
            self.platform == "whatsapp"
            or identifier_kind(self.platform, identifier) == "phone"
        ):
            digits = re.sub(r"\D", "", identifier)
            formatted = unimsg_phone_format(
                self.env.company,
                number="+" + digits,
                force_format="WHATSAPP",
                raise_exception=False,
            )
            return formatted or digits
        return identifier

    def _build_identifiers(self, message_values: dict, contacts: list) -> dict:
        """Build the ``identifiers`` dict of an inbound message."""
        self.ensure_one()
        sender = message_values.get("from") or ""
        contact = next(
            (c for c in contacts or [] if c.get("wa_id") and c["wa_id"] == sender),
            (contacts or [{}])[0],
        )
        return {
            "identifier": self._normalize_identifier(sender),
            "raw": sender,
            "wa_id": contact.get("wa_id"),
            "name": (contact.get("profile") or {}).get("name"),
        }

    def _find_active_channel(
        self, identifier, sender_name=False, create_if_not_found=False
    ):
        """Find (or create) the channel of ``identifier``; thin wrapper."""
        self.ensure_one()
        return self._find_active_channel_from_identifiers(
            {"identifier": identifier}, sender_name, create_if_not_found
        )

    def _get_message_identifiers_domain(self, identifiers: dict) -> Domain:
        if identifiers.get("identifier"):
            return Domain("recipient_formatted", "=", identifiers["identifier"])
        return Domain.FALSE

    def _find_active_channel_from_identifiers(
        self, identifiers, sender_name=False, create_if_not_found=False
    ):
        """Find the channel for ``identifiers`` and sync new identifiers.

        The latest *template* message sent to the recipient tells which document
        the customer is replying to, hence who must be in the channel.
        """
        self.ensure_one()
        domain = self._get_message_identifiers_domain(identifiers) & Domain(
            [
                ("account_id", "=", self.id),
                ("template_id", "!=", False),
                ("state", "not in", ["outgoing", "error", "cancel"]),
            ]
        )
        message = (
            self.env["unimsg.message"].sudo().search(domain, limit=1, order="id desc")
        )
        channel = (
            self.env["discuss.channel"]
            .sudo()
            ._get_unimsg_channel_from_identifiers(
                self,
                identifiers,
                sender_name=sender_name,
                create_if_not_found=create_if_not_found,
                related_message=message.mail_message_id,
            )
        )
        if channel.unimsg_partner_id:
            channel.unimsg_partner_id._update_from_unimsg_identifiers(identifiers, self)
        return channel

    # ------------------------------------------------------------
    # INBOUND MESSAGES
    # ------------------------------------------------------------

    def _process_messages(self, value: dict):
        """Post the inbound messages of a ``messages`` change in Discuss.

        Supported: text, button, interactive replies, media, location,
        contacts, reactions and ``unsupported`` placeholders. A message whose
        id is already known is skipped (callbacks are retried for 7 days).
        """
        self.ensure_one()
        api = UnimsgApi(self)
        Message = self.env["unimsg.message"].sudo()
        for msg in value.get("messages", []):
            if Message.search_count([("msg_uid", "=", msg.get("id"))]):
                continue
            parent_msg_id, parent_id, channel = self._find_inbound_parent(msg)
            context = msg.get("context") or {}
            forwarded = bool(
                context.get("forwarded") or context.get("frequently_forwarded")
            )
            identifiers = self._build_identifiers(msg, value.get("contacts"))
            if not channel:
                channel = self._find_active_channel_from_identifiers(
                    identifiers,
                    sender_name=identifiers.get("name"),
                    create_if_not_found=True,
                )
            if not channel:
                _logger.warning("No channel for unimsg message %s", msg.get("id"))
                continue
            kwargs = {
                "message_type": "unimsg_message",
                "author_id": channel.unimsg_partner_id.id,
                "parent_msg_id": parent_msg_id,
                "subtype_xmlid": "mail.mt_comment",
                "parent_id": parent_id.id if parent_id else None,
            }
            self._post_inbound(api, msg, channel, kwargs, {"forwarded": forwarded})

    def _find_inbound_parent(self, msg: dict):
        """Resolve the message a callback message replies to.

        Returns:
            ``(parent unimsg.message id, parent mail.message, channel)``, the
            values being falsy when the message is not a known reply.
        """
        self.ensure_one()
        Message = self.env["unimsg.message"].sudo()
        channel = self.env["discuss.channel"]
        parent_id = self.env["mail.message"]
        parent = Message.browse()
        context_id = (msg.get("context") or {}).get("id")
        if context_id:
            parent = Message.search(
                [("msg_uid", "=", context_id), ("account_id", "=", self.id)],
                limit=1,
            )
            parent_id = parent.mail_message_id
            if parent_id:
                channel = (
                    self.env["discuss.channel"]
                    .sudo()
                    .search([("message_ids", "in", parent_id.id)], limit=1)
                )
        return parent.id or False, parent_id, channel

    def _post_inbound(self, api, msg, channel, kwargs, extra):
        """Post one callback message in ``channel`` and store its ledger row.

        ``extra`` overrides the values of the ``unimsg.message`` created with
        the post (an echo is an already sent outbound message).
        """
        kwargs_or_skip = self._inbound_content(api, msg, channel, kwargs)
        if kwargs_or_skip is None:
            return
        retry = kwargs_or_skip.pop("_media_retry", None)
        if retry:
            extra = dict(
                extra,
                media_retry_json=retry,
                media_retry_after=fields.Datetime.now()
                + timedelta(seconds=MEDIA_RETRY_DELAYS[0]),
            )
        channel.message_post(
            unimsg_inbound_msg_uid=msg["id"],
            unimsg_inbound_extra=extra,
            **kwargs_or_skip,
        )

    def _process_echoes(self, value: dict):
        """Post in Discuss the messages the business sent from elsewhere.

        ``smb_message_echoes`` carries what was sent from the unimsg inbox, a
        workflow, another key or the phone itself (``to`` is the contact).
        They are shown as already sent outbound messages and never sent again.
        An echo with no existing channel is skipped: the channel is created by
        the first message of the contact, not by the business writing first.
        """
        self.ensure_one()
        api = UnimsgApi(self)
        Message = self.env["unimsg.message"].sudo()
        author = (self.allowed_company_ids[:1] or self.env.company).partner_id
        for msg in value.get("message_echoes", []):
            if not msg.get("id") or Message.search_count(
                [("msg_uid", "=", msg["id"])]
            ):
                continue
            if msg.get("type") == "reaction":
                continue
            parent_msg_id, parent_id, channel = self._find_inbound_parent(msg)
            if not channel:
                channel = self._find_active_channel_from_identifiers(
                    self._build_identifiers({"from": msg.get("to")}, None)
                )
            if not channel:
                _logger.info("No channel for unimsg echo %s", msg["id"])
                continue
            self._post_inbound(
                api,
                msg,
                channel,
                {
                    "message_type": "unimsg_message",
                    "author_id": author.id,
                    "parent_msg_id": parent_msg_id,
                    "subtype_xmlid": "mail.mt_comment",
                    "parent_id": parent_id.id if parent_id else None,
                },
                {"message_type": "outbound", "state": "sent"},
            )

    def _inbound_content(self, api, msg, channel, kwargs):
        """Fill ``kwargs`` (body, attachments) from an inbound message.

        Returns:
            the updated kwargs, or None when the message must not be posted
            (reaction handled, unsupported or unknown type).
        """
        message_type = msg.get("type")
        if message_type == "text":
            kwargs["body"] = plaintext2html(msg["text"]["body"])
        elif message_type == "button":
            kwargs["body"] = plaintext2html(msg["button"].get("text", ""))
        elif message_type == "interactive":
            reply = (
                msg["interactive"].get("button_reply")
                or msg["interactive"].get("list_reply")
                or {}
            )
            text = reply.get("title", "")
            if reply.get("description"):
                text = f"{text}\n{reply['description']}"
            kwargs["body"] = plaintext2html(text)
        elif message_type in ("document", "image", "audio", "video", "sticker"):
            media = msg[message_type]
            mime_type = media.get("mime_type") or ""
            filename = media.get("filename") or ""
            try:
                datas, fetched_mime = api.get_media(media["id"])
            except UnimsgError as err:
                _logger.warning("Media %s unavailable: %s", media.get("id"), err)
                kwargs["body"] = plaintext2html(
                    (media.get("caption") or "") + "\n" + _("[attachment unavailable]")
                )
                # the media id lives seven days: a cron tries again
                kwargs["_media_retry"] = {
                    "id": media.get("id"),
                    "type": message_type,
                    "mime_type": mime_type,
                    "filename": filename,
                    "caption": media.get("caption") or "",
                    "voice": bool(media.get("voice")),
                }
                datas = None
            if datas is not None:
                mime_type = mime_type or fetched_mime
                if not filename:
                    filename = message_type + (
                        mimetypes.guess_extension(mime_type.split(";")[0]) or ""
                    )
                kwargs["attachments"] = [
                    (filename, datas, {"voice": media.get("voice")})
                ]
                if media.get("caption"):
                    kwargs["body"] = plaintext2html(media["caption"])
        elif message_type == "location":
            location = msg["location"]
            url = Markup(
                "https://maps.google.com/maps?q={latitude},{longitude}"
            ).format(latitude=location["latitude"], longitude=location["longitude"])
            body = Markup(
                '<a target="_blank" href="{url}"> <i class="oi" data-icon="location_on"/> '
                "{label} </a>"
            ).format(url=url, label=_("Location"))
            if location.get("name"):
                body += Markup("<br/>{name}").format(name=location["name"])
            if location.get("address"):
                body += Markup("<br/>{address}").format(address=location["address"])
            kwargs["body"] = body
        elif message_type == "contacts":
            body = Markup("")
            for contact in msg["contacts"]:
                body += Markup("<i class='oi' data-icon='contact_page'/> {name} <br/>").format(
                    name=(contact.get("name") or {}).get("formatted_name", "")
                )
                for phone in contact.get("phones") or []:
                    body += Markup("{type}: {number}<br/>").format(
                        type=phone.get("type"), number=phone.get("phone")
                    )
            kwargs["body"] = body
        elif message_type == "reaction":
            target = (
                self.env["unimsg.message"]
                .sudo()
                .search(
                    [
                        ("msg_uid", "=", msg["reaction"].get("message_id")),
                        ("account_id", "=", self.id),
                    ],
                    limit=1,
                )
            )
            if target and target.mail_message_id:
                target.mail_message_id._post_unimsg_reaction(
                    msg["reaction"].get("emoji"), channel.unimsg_partner_id
                )
            return None
        elif message_type == "unsupported":
            kwargs["body"] = plaintext2html(_("[unsupported message type]"))
        else:
            _logger.warning("Unsupported unimsg message type: %s", message_type)
            return None
        return kwargs
