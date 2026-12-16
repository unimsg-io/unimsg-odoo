import json
import logging
import mimetypes
import re
import threading
import time
import uuid
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import groupby, html2plaintext, plaintext2html

from odoo.addons.mail.tools.discuss import Store

from odoo.addons.unimsg.tools.error_codes import MAX_AUTOMATIC_ATTEMPTS, classify
from odoo.addons.unimsg.tools.phone_validation import (
    identifier_kind,
    unimsg_phone_format,
    unimsg_phone_format_for_blacklist,
)
from odoo.addons.unimsg.tools.unimsg_api import (
    MEDIA_LIMITS,
    MEDIA_RETRY_DELAYS,
    UnimsgApi,
)
from odoo.addons.unimsg.tools.unimsg_exception import UnimsgError

_logger = logging.getLogger(__name__)

DEFAULT_OPT_OUT_KEYWORDS = "stop,unsubscribe,stop promotions,لغو,توقف"
STATE_ORDER = {"sent": 1, "delivered": 2, "read": 3}

# The send cron works in small committed chunks and stops after this many
# seconds (it re-triggers itself), so it never hits the cron time limit.
SEND_CHUNK = 20
SEND_BUDGET_SECONDS = 60


def _word_key(text) -> str:
    """Lower-case ``text`` keeping only Unicode word characters."""
    return "".join(re.findall(r"\w+", (text or "").lower()))


class UnimsgMessage(models.Model):
    """Ledger of every message sent to / received from unimsg."""

    _name = "unimsg.message"
    _description = "Unimsg Messages"
    _order = "id desc"
    _rec_name = "recipient"

    # Media types accepted by the Graph facade, per message type.
    _SUPPORTED_ATTACHMENT_TYPE = {
        "audio": ("audio/aac", "audio/mp4", "audio/mpeg", "audio/amr", "audio/ogg"),
        "document": (
            "text/plain",
            "application/pdf",
            "application/vnd.ms-powerpoint",
            "application/msword",
            "application/vnd.ms-excel",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        "image": ("image/jpeg", "image/png", "image/webp"),
        "video": ("video/mp4", "video/3gpp"),
    }
    # Days during which a message is considered active (GC, channel lookup).
    _ACTIVE_THRESHOLD_DAYS = 15

    recipient = fields.Char(string="Sent To")
    recipient_formatted = fields.Char(
        string="Recipient Formatted",
        compute="_compute_recipient_formatted",
        readonly=False,
        store=True,
        index=True,
    )
    message_type = fields.Selection(
        [("outbound", "Outbound"), ("inbound", "Inbound")],
        string="Message Type",
        default="outbound",
    )
    state = fields.Selection(
        [
            ("outgoing", "In Queue"),
            ("sent", "Sent"),
            ("delivered", "Delivered"),
            ("read", "Read"),
            ("replied", "Replied"),
            ("received", "Received"),
            ("error", "Failed"),
            ("bounced", "Bounced"),
            ("cancel", "Cancelled"),
        ],
        default="outgoing",
        index=True,
    )
    failure_type = fields.Selection(
        [
            ("account", "Account Error"),
            ("blacklisted", "Blacklisted Phone Number"),
            ("network", "Network Error"),
            ("outdated_channel", "The channel is no longer active"),
            ("phone_invalid", "Wrong Number Format"),
            ("template", "Template Not Usable"),
            ("unknown", "Unknown Error"),
            ("unimsg_recoverable", "Identified Error"),
            ("unimsg_unrecoverable", "Other Technical Error"),
            ("rate_limited", "Rate Limited"),
            ("channel_restricted", "Channel Restricted"),
            ("unsupported_type", "Unsupported Message Type"),
            ("media", "Media Error"),
        ]
    )
    failure_reason = fields.Char(help="Usually an error message from unimsg")
    error_code = fields.Integer()
    error_details = fields.Char()
    attempt_count = fields.Integer(default=0)
    retry_not_before = fields.Datetime()
    free_text_json = fields.Json(string="Free Text Template Parameters")
    template_id = fields.Many2one("unimsg.template", index="btree_not_null")
    msg_uid = fields.Char(string="Message ID", index="btree_not_null")
    account_id = fields.Many2one("unimsg.account", string="Account", index=True)
    platform = fields.Selection(related="account_id.platform", store=True)
    parent_id = fields.Many2one(
        "unimsg.message", "Response To", index="btree_not_null", ondelete="set null"
    )
    identity_id = fields.Many2one(
        "unimsg.contact.identity", index="btree_not_null", ondelete="set null"
    )
    recipient_wa_id = fields.Char(string="Recipient Remote ID", index="btree_not_null")
    degraded = fields.Boolean(
        help="unimsg delivered the message in a simplified form on this channel."
    )
    degraded_note = fields.Char()
    idempotency_key = fields.Char(copy=False, default=lambda self: uuid.uuid4().hex)
    forwarded = fields.Boolean(
        copy=False, help="The customer forwarded this message to the conversation."
    )
    # the retry cron acts on these as superuser: no user may set them
    media_retry_json = fields.Json(
        copy=False,
        groups="base.group_system",
        help="Inbound media that could not be downloaded yet "
        "(media id, type, name, caption). Retried by a cron.",
    )
    media_retry_count = fields.Integer(copy=False, groups="base.group_system")
    media_retry_after = fields.Datetime(
        copy=False, index="btree_not_null", groups="base.group_system"
    )

    mail_message_id = fields.Many2one("mail.message", index=True)
    body = fields.Html(
        related="mail_message_id.body", string="Body", related_sudo=False
    )

    _sql_constraints = [
        (
            "unique_msg_uid",
            "unique(msg_uid)",
            "Each unimsg message should correspond to a single message uuid.",
        )
    ]

    # ------------------------------------------------------------
    # COMPUTES
    # ------------------------------------------------------------

    @api.depends("recipient", "account_id.platform", "identity_id.identifier_kind")
    def _compute_recipient_formatted(self):
        for message in self:
            platform = message.account_id.platform or "whatsapp"
            raw = (message.recipient or "").strip()
            kind = message.identity_id.identifier_kind or identifier_kind(platform, raw)
            if platform == "whatsapp" or kind == "phone":
                recipient_partner = message.mail_message_id.partner_ids[:1]
                country = recipient_partner.country_id or self.env.company.country_id
                formatted = unimsg_phone_format(
                    message,
                    number=raw,
                    country=country,
                    force_format="WHATSAPP",
                    raise_exception=False,
                )
                message.recipient_formatted = formatted or ""
            else:
                message.recipient_formatted = raw

    # ------------------------------------------------------------
    # CRUD / OPT-OUT
    # ------------------------------------------------------------

    @api.model
    def _get_opt_out_message(self) -> set:
        """Return the normalised opt-out keywords."""
        param = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("unimsg.optout_keywords", DEFAULT_OPT_OUT_KEYWORDS)
        )
        return {_word_key(word) for word in param.split(",") if _word_key(word)}

    @api.model_create_multi
    def create(self, vals_list):
        """Apply opt-out / opt-in rules to inbound messages."""
        messages = super().create(vals_list)
        messages._check_mail_message_owner()
        # create() does not check the groups of the fields
        if not self.env.su and any(messages.sudo().mapped("media_retry_json")):
            raise AccessError(_("The media retry is reserved to the webhook."))
        for message in messages.filtered(lambda m: m.message_type == "inbound"):
            message._apply_opt_out_rules()
        messages.filtered(lambda m: m.message_type == "outbound")._notify_status()
        return messages

    def write(self, vals):
        """Push state changes to the open Discuss threads.

        Messages are sent by a cron, so the state moves outside the request of
        the user who wrote the message: the thread must be told.
        """
        res = super().write(vals)
        if "mail_message_id" in vals:
            self._check_mail_message_owner()
        if vals.keys() & {"state", "degraded"}:
            self.filtered(lambda m: m.message_type == "outbound")._notify_status()
        return res

    def _check_mail_message_owner(self):
        """Refuse to link a message that the current user did not write.

        The linked message is shown, sent and updated on behalf of this record.
        """
        if self.env.su:
            return
        if self.sudo().mail_message_id.create_uid - self.env.user:
            raise AccessError(_("You can only link your own messages."))

    def _notify_status(self):
        """Send the delivery state of the messages to their Discuss thread."""
        for message in self.sudo():
            mail_message = message.mail_message_id
            if mail_message.model != "discuss.channel" or not mail_message.res_id:
                continue
            store = Store()
            store.add(
                mail_message,
                {
                    "unimsgStatus": message.state,
                    "unimsgDegraded": message.degraded,
                    "unimsgPlatformKey": message.platform or False,
                },
            )
            self.env["discuss.channel"].browse(mail_message.res_id)._bus_send_store(
                store
            )

    def _apply_opt_out_rules(self):
        """Opt the sender out on a keyword, back in on any other message (D17)."""
        self.ensure_one()
        if not (self.recipient_formatted or self.identity_id):
            return
        keyword = _word_key(html2plaintext(self.body or ""))
        opt_out = keyword in self._get_opt_out_message()
        opt_in_allowed = self.env["ir.config_parameter"].sudo().get_param(
            "unimsg.optin_on_inbound", "True"
        ) not in ("False", "0", "")
        if not opt_out and not opt_in_allowed:
            return
        self._set_opted_out(opt_out)

    def _set_opted_out(self, opt_out: bool):
        """Record that the contact of this message (no longer) wants messages.

        Sets the flag of the identity and, for phone numbers, the Odoo phone
        blacklist, so every module sees it.
        """
        self.ensure_one()
        identity = self.identity_id.sudo()
        if identity:
            identity.opted_out = opt_out
        platform = self.account_id.platform
        kind = identity.identifier_kind or identifier_kind(
            platform, self.recipient or ""
        )
        if platform != "whatsapp" and kind != "phone":
            return
        number = unimsg_phone_format_for_blacklist(self.recipient_formatted)
        if not number:
            return
        blacklist = self.env["phone.blacklist"].sudo()
        try:
            if opt_out:
                blacklist.add(
                    number=number,
                    message=_("User has been opt out of receiving unimsg messages"),
                )
            else:
                blacklist.remove(
                    number=number,
                    message=_("User has opted in to receiving unimsg messages"),
                )
        except UserError:
            _logger.warning(
                "unimsg: impossible to change opt-in status of %s (unimsg.message-%s)",
                self.recipient,
                self.id,
            )

    # ------------------------------------------------------------
    # READ RECEIPTS / TYPING
    # ------------------------------------------------------------

    @api.model
    def _mark_read(self, channels, typing=False):
        """Queue a read receipt (and a typing indicator) for ``channels``.

        Called when an agent opens or answers a thread. Nothing is sent here: the
        channel remembers the id of the last customer message to acknowledge and
        a cron tells unimsg, so the agent never waits for the network. Channels
        whose platform has no read receipts are ignored.

        Args:
            channels: ``discuss.channel`` records.
            typing: also show the "typing" indicator to the customer.
        """
        queued = False
        for channel in channels.sudo():
            if (
                channel.channel_type != "unimsg"
                or not channel.unimsg_account_id.platform_id.read_receipts
            ):
                continue
            uid = channel.last_unimsg_mail_message_id.unimsg_message_ids[:1].msg_uid
            vals = {}
            if uid and uid != channel.unimsg_read_acked_uid:
                vals["unimsg_read_pending_uid"] = uid
            if typing and uid:
                vals["unimsg_typing_pending"] = True
            if vals:
                channel.write(vals)
                queued = True
        if queued:
            self.env.ref("unimsg.ir_cron_send_read_receipts")._trigger()

    # ------------------------------------------------------------
    # INBOUND MEDIA THAT COULD NOT BE DOWNLOADED YET
    # ------------------------------------------------------------

    @api.model
    def _cron_retry_media(self):
        """Fetch the inbound media that was unavailable when the message came.

        The media id of unimsg lives seven days; the attempts are spread over
        the first hours (:data:`MEDIA_RETRY_DELAYS`).
        """
        messages = self.search(
            [
                ("media_retry_json", "!=", False),
                ("media_retry_after", "<=", fields.Datetime.now()),
            ],
            limit=50,
        )
        for message in messages:
            try:
                with self.env.cr.savepoint():
                    message._retry_media()
            except Exception:  # noqa: BLE001 - one media must not stop the others
                _logger.exception(
                    "unimsg: media retry of message %s failed", message.id
                )

    def _retry_media(self):
        """One attempt to download the media of an inbound message."""
        self.ensure_one()
        info = self.media_retry_json or {}
        mail_message = self.mail_message_id.sudo()
        channel = self.env["discuss.channel"].sudo()
        if mail_message.model == channel._name:
            channel = channel.browse(mail_message.res_id).exists()
        if (
            self.message_type != "inbound"
            or not channel.unimsg_account_id
            or channel.unimsg_account_id != self.account_id
        ):
            self.write({"media_retry_json": False, "media_retry_after": False})
            return
        try:
            datas, fetched_mime = UnimsgApi(self.account_id).get_media(info["id"])
        except UnimsgError as err:
            count = self.media_retry_count + 1
            _logger.info("unimsg: media %s still unavailable: %s", info.get("id"), err)
            if count >= len(MEDIA_RETRY_DELAYS):
                self.write({"media_retry_json": False, "media_retry_after": False})
            else:
                self.write(
                    {
                        "media_retry_count": count,
                        "media_retry_after": fields.Datetime.now()
                        + timedelta(seconds=MEDIA_RETRY_DELAYS[count]),
                    }
                )
            return
        mime_type = (info.get("mime_type") or fetched_mime or "").split(";")[0]
        filename = info.get("filename") or info.get("type", "file") + (
            mimetypes.guess_extension(mime_type) or ""
        )
        attachment = (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": filename,
                    "raw": datas,
                    "mimetype": mime_type or False,
                    "res_model": mail_message.model,
                    "res_id": mail_message.res_id,
                }
            )
        )
        if info.get("voice"):
            attachment._set_voice_metadata()
        mail_message.write(
            {
                "attachment_ids": [Command.link(attachment.id)],
                "body": plaintext2html(info["caption"]) if info.get("caption") else "",
            }
        )
        self.write({"media_retry_json": False, "media_retry_after": False})
        mail_message._bus_send_store(
            mail_message,
            {
                "attachment_ids": Store.many(mail_message.attachment_ids.sorted("id")),
                "body": mail_message.body,
            },
        )

    @api.autovacuum
    def _gc_unimsg_messages(self):
        """Remove delivered messages older than 15 days.

        They are only used to tie a customer answer to a document channel; the
        conversation itself is kept in ``discuss.channel``/``mail.message``.
        """
        self.search(self._get_gc_domain()).unlink()

    def _get_gc_domain(self):
        threshold = fields.Datetime.now() - timedelta(days=self._ACTIVE_THRESHOLD_DAYS)
        return [
            ("create_date", "<", threshold),
            ("state", "not in", ["outgoing", "error", "cancel"]),
        ]

    # ------------------------------------------------------------
    # ACTIONS
    # ------------------------------------------------------------

    def button_resend(self):
        """Resend failed messages."""
        if self.filtered(lambda rec: rec.state != "error"):
            raise UserError(
                _("You can not resend message which is not in failed state.")
            )
        self._resend_failed()

    def button_cancel_send(self):
        """Cancel messages waiting in the queue."""
        if self.filtered(lambda rec: rec.state != "outgoing"):
            raise UserError(_("You can only cancel messages which are in the queue."))
        self.state = "cancel"

    def _resend_failed(self):
        """Resend failed template messages and messages in active channels."""
        retryable = self.filtered(
            lambda msg: msg.state == "error"
            and msg.failure_type != "unimsg_unrecoverable"
        )
        discuss_messages = retryable.filtered(
            lambda msg: msg.mail_message_id.model == "discuss.channel"
        )
        channels = (
            self.env["discuss.channel"]
            .browse(discuss_messages.mail_message_id.mapped("res_id"))
            .exists()
        )
        now = fields.Datetime.now()
        valid_channels = channels.filtered(
            lambda ch: not ch.unimsg_window_enforced
            or (ch.unimsg_channel_valid_until and ch.unimsg_channel_valid_until >= now)
        )
        cancelled = discuss_messages.filtered(
            lambda msg: msg.mail_message_id.res_id not in valid_channels.ids
        )
        retryable -= cancelled
        cancelled.write({"state": "cancel", "failure_type": "outdated_channel"})
        # a new key: unimsg replays the stored answer of a key it accepted, so a
        # message that failed after acceptance would never really be sent again
        for message in retryable:
            message.write(
                {
                    "state": "outgoing",
                    "failure_type": False,
                    "failure_reason": False,
                    "attempt_count": 0,
                    "retry_not_before": False,
                    "idempotency_key": uuid.uuid4().hex,
                }
            )
        self.env.ref("unimsg.ir_cron_send_unimsg_queue")._trigger()

    # ------------------------------------------------------------
    # SEND
    # ------------------------------------------------------------

    @api.model
    def _send_cron(self):
        """Send the queued messages.

        Works in small chunks, commits after each message and stops after
        :data:`SEND_BUDGET_SECONDS`, then triggers itself again: a slow or
        unreachable unimsg never holds the cron past its time limit.
        """
        started = time.monotonic()
        with_commit = not getattr(threading.current_thread(), "testing", False)
        done = 0
        seen = set()
        while True:
            now = fields.Datetime.now()
            records = self.search(
                [
                    ("state", "=", "outgoing"),
                    ("id", "not in", list(seen)),
                    "|",
                    ("retry_not_before", "=", False),
                    ("retry_not_before", "<=", now),
                ],
                order="template_id, id",
                limit=SEND_CHUNK,
            )
            if not records:
                break
            if time.monotonic() - started > SEND_BUDGET_SECONDS:
                self.env.ref("unimsg.ir_cron_send_unimsg_queue")._trigger()
                break
            seen.update(records.ids)
            records._send_message(with_commit=with_commit)
            done += len(records)
            self.env["ir.cron"]._notify_progress(done=done, remaining=0)

    def _send(self):
        """Queue the messages; never call unimsg in the caller's transaction.

        Whatever triggers a message (a click, an automation, a scheduler, the
        POS) must not wait for the network. The cron is triggered when the
        transaction commits (and not at all if it rolls back) and sends the
        message from its own worker; the Discuss thread is told the new state.
        """
        if self:
            self.env.ref("unimsg.ir_cron_send_unimsg_queue")._trigger()

    def _assert_recipient(self) -> str:
        """Return the ``to`` value of the Graph call or raise ``phone_invalid``."""
        if not self.recipient_formatted:
            raise UnimsgError(failure_type="phone_invalid")
        return self.recipient_formatted

    def _check_number_blacklist(self):
        """Refuse to send to a blacklisted phone or an opted-out identity."""
        if self.identity_id.opted_out:
            raise UnimsgError(failure_type="blacklisted")
        platform = self.account_id.platform
        kind = self.identity_id.identifier_kind or identifier_kind(
            platform, self.recipient or ""
        )
        if platform != "whatsapp" and kind != "phone":
            return
        number = unimsg_phone_format_for_blacklist(self.recipient_formatted)
        if number and self.env["phone.blacklist"].sudo().search_count(
            [("number", "ilike", number), ("active", "=", True)], limit=1
        ):
            raise UnimsgError(failure_type="blacklisted")

    def _check_window(self):
        """Refuse a free-form message once the reply window is closed."""
        if self.template_id or self.account_id.window_policy != "enforce":
            return
        mail_message = self.mail_message_id
        if mail_message.model != "discuss.channel" or not mail_message.res_id:
            return
        channel = self.env["discuss.channel"].sudo().browse(mail_message.res_id)
        if (
            channel.exists()
            and channel.unimsg_channel_valid_until
            and channel.unimsg_channel_valid_until < fields.Datetime.now()
        ):
            raise UnimsgError(failure_type="outdated_channel", error_code=131047)

    def _get_sent_message_values(self, send_response: dict) -> dict:
        """Values written once the message is accepted by unimsg."""
        vals = {
            "state": "sent",
            "msg_uid": send_response.get("msg_uid"),
            "degraded": send_response.get("degraded", False),
            "degraded_note": send_response.get("degraded_note", False),
        }
        if send_response.get("wa_id"):
            vals["recipient_wa_id"] = send_response["wa_id"]
        return vals

    def _dispatch(self, api: UnimsgApi, **send_kwargs) -> dict:
        """Call the API for this message."""
        return api.send_message(
            to=self._assert_recipient(),
            idempotency_key=self.idempotency_key or "",
            callback_data=str(self.id),
            **send_kwargs,
        )

    @staticmethod
    def _strip_markup(text: str) -> str:
        """Remove WhatsApp ``*bold*``/``_italic_``/``~strike~`` markup."""
        text = re.sub(r"```(.*?)```", r"\1", text, flags=re.S)
        return re.sub(r"(?<!\w)([*_~])(\S(?:[^\n]*?\S)?)\1(?!\w)", r"\2", text)

    def _build_payload(self, sent_keys: set):
        """Return ``(message_type, send_vals, is_duplicate)`` for this message."""
        body = html2plaintext(self.body, include_references=False)
        platform = self.account_id.platform_id
        if self.account_id.platform != "whatsapp" and not platform.formatting:
            body = self._strip_markup(body)
        template = self.template_id
        if template:
            if template.status != "approved":
                raise UnimsgError(failure_type="template")
            if self.mail_message_id.model != template.model:
                raise UnimsgError(failure_type="template")
            self.message_type = "outbound"
            record = (
                self.env[self.mail_message_id.model]
                .with_user(self.env.user)
                .browse(self.mail_message_id.res_id)
            )
            if (
                template.report_id
                and template.header_type == "document"
                and self.mail_message_id.attachment_ids
            ):
                self.mail_message_id.attachment_ids.unlink()
            send_vals, attachment = template._get_send_template_vals(record, self)
            is_duplicate = False
            if not template.report_id:
                comparable = dict(send_vals)
                if template.header_type in ("image", "video", "document"):
                    comparable["components"] = [
                        c
                        for c in send_vals.get("components", [])
                        if c["type"] != "header"
                    ]
                key = (
                    self._assert_recipient(),
                    json.dumps(comparable, sort_keys=True, default=str),
                )
                if key in sent_keys:
                    is_duplicate = True
                sent_keys.add(key)
            if attachment and attachment not in self.mail_message_id.attachment_ids:
                clone = attachment.copy(
                    {
                        "res_model": self.mail_message_id.model,
                        "res_id": self.mail_message_id.res_id,
                    }
                )
                self.mail_message_id.attachment_ids = [(4, clone.id)]
            return "template", send_vals, is_duplicate
        if self.mail_message_id.attachment_ids:
            vals = self._prepare_attachment_vals(
                self.mail_message_id.attachment_ids[0], self.account_id
            )
            message_type = vals["type"]
            send_vals = vals[message_type]
            if body and message_type != "audio":
                send_vals["caption"] = body
            return message_type, send_vals, False
        return "text", {"preview_url": True, "body": body}, False

    def _send_message(self, with_commit=False):
        """Send the messages through the Graph API (template, media or text).

        Errors never propagate: they are written on the message.
        """
        apis = {}
        for account, messages in groupby(self, lambda msg: msg.account_id):
            if not account:
                orphans = self.env["unimsg.message"].concat(*messages)
                orphans.write(
                    {
                        "failure_type": "unknown",
                        "failure_reason": "Missing unimsg account for message.",
                        "state": "error",
                    }
                )
                self -= orphans
                continue
            api = UnimsgApi(account)
            for message in messages:
                apis[message] = api

        sent_keys = set()
        for message in self:
            api = apis[message]
            if message.create_uid._is_internal():
                message = message.with_user(message.create_uid)
            if message.state != "outgoing":
                _logger.info("Message in %s state will not be sent.", message.state)
                continue
            send_response = {}
            is_duplicate = False
            message_type = "text"
            try:
                # whatever fails while preparing or sending this message leaves
                # the others of the batch untouched
                with self.env.cr.savepoint():
                    message._assert_recipient()
                    message._check_number_blacklist()
                    message._check_window()
                    message_type, send_vals, is_duplicate = message._build_payload(
                        sent_keys
                    )
                    parent_wamid = False
                    parent = message.mail_message_id.parent_id.unimsg_message_ids[:1]
                    if parent:
                        parent_wamid = parent.msg_uid
                    if not is_duplicate:
                        send_response = message._dispatch(
                            api,
                            message_type=message_type,
                            send_vals=send_vals,
                            parent_wamid=parent_wamid or "",
                        )
            except UnimsgError as err:
                message._handle_error(
                    failure_type=err.failure_type,
                    error_code=err.error_code,
                    error_message=err.error_message,
                    details=err.details,
                    retry_after=err.retry_after,
                )
            except (UserError, ValidationError) as err:
                message._handle_error(failure_type="unknown", error_message=str(err))
            except (
                Exception
            ) as err:  # noqa: BLE001 - one message must not block the queue
                _logger.exception("unimsg message %s could not be sent", message.id)
                message._handle_error(
                    failure_type="unknown",
                    error_message=_("Unexpected error: %s", err),
                )
            else:
                if is_duplicate:
                    message.state = "cancel"
                elif message.state == "outgoing":
                    if not send_response.get("msg_uid"):
                        message._handle_error(failure_type="unknown")
                    else:
                        if message_type == "template":
                            try:
                                with self.env.cr.savepoint():
                                    message._post_message_in_active_channel()
                            except Exception:  # noqa: BLE001 - the message is sent
                                _logger.exception(
                                    "unimsg: channel note of message %s failed",
                                    message.id,
                                )
                        message.write(message._get_sent_message_values(send_response))
                        if message_type == "template":
                            message._send_header_media_apart(api)
            if with_commit:
                self._cr.commit()

    def _send_header_media_apart(self, api):
        """Send the media header of a template as a message of its own (D15).

        Only for channels that cannot carry a media header in the template: the
        text went first, the file follows. A failure is recorded on the message
        but does not undo the template that was already delivered.
        """
        self.ensure_one()
        template = self.template_id
        if (
            template.header_type not in ("image", "video", "document")
            or self.account_id.platform_id.template_media_header
        ):
            return
        attachment = self.mail_message_id.attachment_ids[:1]
        if not attachment:
            return
        try:
            with self.env.cr.savepoint():
                vals = self._prepare_attachment_vals(attachment, self.account_id)
                api.send_message(
                    to=self._assert_recipient(),
                    message_type=vals["type"],
                    send_vals=vals[vals["type"]],
                    idempotency_key=uuid.uuid4().hex,
                    callback_data=str(self.id),
                )
        except Exception as err:  # noqa: BLE001 - the template itself was sent
            _logger.warning("unimsg: header media of message %s: %s", self.id, err)
            self.write(
                {
                    "degraded": True,
                    "degraded_note": _("The template header file could not be sent."),
                }
            )

    def _handle_error(
        self,
        failure_type=False,
        error_code=False,
        error_message=False,
        details="",
        retry_after=0,
    ):
        """Classify an error and write it on the message."""
        self.ensure_one()
        values = {"failure_reason": error_message}
        if error_code:
            outcome = classify(error_code, details)
            failure_type = outcome.failure_type
            state = outcome.state
            try:
                values["error_code"] = int(error_code)
            except (TypeError, ValueError):
                pass
            values["error_details"] = details or False
            if state == "outgoing":
                # unimsg answered with an error (or the message failed after it
                # was accepted): the stored answer of the old key must not be
                # replayed by the next attempt
                values["idempotency_key"] = uuid.uuid4().hex
                attempts = self.attempt_count + 1
                values["attempt_count"] = attempts
                if attempts >= MAX_AUTOMATIC_ATTEMPTS:
                    state = "error"
                    failure_type = "unimsg_recoverable"
                else:
                    wait = retry_after or (
                        3600 if failure_type == "rate_limited" else 60
                    )
                    values["retry_not_before"] = fields.Datetime.now() + timedelta(
                        seconds=wait
                    )
        else:
            state = "error"
            if failure_type == "network":
                attempts = self.attempt_count + 1
                values["attempt_count"] = attempts
                if attempts < MAX_AUTOMATIC_ATTEMPTS:
                    state = "outgoing"
                    values["retry_not_before"] = fields.Datetime.now() + timedelta(
                        seconds=60
                    )
        values.update({"failure_type": failure_type or "unknown", "state": state})
        self.write(values)
        if state == "outgoing" and values.get("retry_not_before"):
            # wake the send cron when the retry is due, not at its next interval
            self.env.ref("unimsg.ir_cron_send_unimsg_queue")._trigger(
                at=values["retry_not_before"]
            )
        if values.get("error_code") == 131050:
            # unimsg knows that the contact opted out: learn it, stop trying
            self._set_opted_out(True)

    def _post_message_in_active_channel(self):
        """Tell the active channel that a template was sent to its contact."""
        self.ensure_one()
        if not self.template_id:
            return
        channel = self.account_id._find_active_channel(self.recipient_formatted)
        if not channel:
            return
        if channel.is_member:
            body = self.body
            message_type = "comment"
        else:
            record_name = self.mail_message_id.record_name
            if self.mail_message_id.model and self.mail_message_id.res_id:
                if not record_name:
                    record_name = (
                        self.env[self.mail_message_id.model]
                        .browse(self.mail_message_id.res_id)
                        .display_name
                    )
                url = (
                    f"{self.get_base_url()}/odoo/{self.mail_message_id.model}/"
                    f"{self.mail_message_id.res_id}"
                )
                record_link = Markup(
                    "<a target='_blank' href='{url}'>{name}</a>"
                ).format(url=url, name=record_name)
            else:
                record_link = escape(record_name or _("another document"))
            # ``_`` escapes its template when an argument is Markup: keep the
            # line break outside of the translated strings
            body = (
                _(
                    "A new template was sent on %(record_link)s.",
                    record_link=record_link,
                )
                + Markup("<br>")
                + _("Future replies will be transferred to a new chat.")
            )
            message_type = "notification"
        channel.sudo().message_post(
            body=body, message_type=message_type, subtype_xmlid="mail.mt_comment"
        )

    @api.model
    def _prepare_attachment_vals(self, attachment, account):
        """Upload ``attachment`` and return ``{'type': t, t: {'id': ...}}``.

        Local attachments are always uploaded and referenced by id; unimsg
        fetches nothing from the Odoo instance.
        """
        media_type = next(
            (
                kind
                for kind, mimetypes in self._SUPPORTED_ATTACHMENT_TYPE.items()
                if attachment.mimetype in mimetypes
            ),
            False,
        )
        if not media_type:
            raise UnimsgError(
                _("Attachment mimetype is not supported: %s.", attachment.mimetype),
                failure_type="unsupported_type",
            )
        limit = MEDIA_LIMITS[media_type]
        platform = account.platform_id
        if platform and platform.max_file_mb:
            limit = min(limit, platform.max_file_mb * 1024 * 1024)
        if attachment.file_size and attachment.file_size > limit:
            raise UnimsgError(
                _(
                    "The attachment is larger than the %(limit)s MB allowed.",
                    limit=limit // (1024 * 1024),
                ),
                failure_type="media",
            )
        media_id = UnimsgApi(account).upload_media(attachment)
        vals = {"type": media_type, media_type: {"id": media_id}}
        if media_type == "document":
            vals[media_type]["filename"] = attachment.name
        return vals

    # ------------------------------------------------------------
    # CALLBACK
    # ------------------------------------------------------------

    @api.model
    def _process_statuses(self, value: dict, account):
        """Apply ``sent``/``delivered``/``read``/``failed`` statuses.

        Only the messages of ``account``, which signed the callback, are
        updated. A status never moves a message backwards (``read`` then a late
        ``delivered``). Returns the processed messages.
        """
        mapping = {"failed": "error", "cancelled": "cancel"}
        processed = self.browse()
        for status in value.get("statuses", []):
            message = self.sudo().search(
                [("msg_uid", "=", status.get("id")), ("account_id", "=", account.id)],
                limit=1,
            )
            if (
                not message
                and str(status.get("biz_opaque_callback_data", "")).isdigit()
            ):
                message = (
                    self.sudo().browse(int(status["biz_opaque_callback_data"])).exists()
                )
            if not message or message.account_id != account:
                continue
            new_state = mapping.get(status.get("status"), status.get("status"))
            if (
                new_state in STATE_ORDER
                and message.state in STATE_ORDER
                and STATE_ORDER[new_state] < STATE_ORDER[message.state]
            ):
                continue
            if new_state not in dict(self._fields["state"].selection):
                continue
            vals = {"state": new_state}
            if not message.msg_uid and status.get("id"):
                vals["msg_uid"] = status["id"]
            message.write(vals)
            processed |= message
            message._update_message_fetched_seen()
            if status.get("status") == "failed":
                error = (status.get("errors") or [None])[0]
                if error:
                    message._handle_error(
                        error_code=error.get("code"),
                        error_message=f"{error.get('code')} : {error.get('title', '')}",
                        details=(error.get("error_data") or {}).get("details", ""),
                    )
        return processed.sudo()

    def _update_message_fetched_seen(self):
        """Move the customer's ``seen``/``fetched`` marks in Discuss."""
        self.ensure_one()
        if self.mail_message_id.model != "discuss.channel":
            return
        channel = self.env["discuss.channel"].browse(self.mail_message_id.res_id)
        member = channel.channel_member_ids.filtered(
            lambda m: m.partner_id == channel.unimsg_partner_id
        )[:1]
        if not member:
            return
        notification_type = None
        if self.state == "read":
            member.write(
                {
                    "fetched_message_id": max(
                        member.fetched_message_id.id, self.mail_message_id.id
                    ),
                    "seen_message_id": self.mail_message_id.id,
                    "last_seen_dt": fields.Datetime.now(),
                }
            )
            notification_type = "discuss.channel.member/seen"
        elif self.state == "delivered":
            member.write({"fetched_message_id": self.mail_message_id.id})
            notification_type = "discuss.channel.member/fetched"
        if notification_type:
            channel._bus_send(
                notification_type,
                {
                    "channel_id": channel.id,
                    "id": member.id,
                    "last_message_id": self.mail_message_id.id,
                    "partner_id": channel.unimsg_partner_id.id,
                },
            )
