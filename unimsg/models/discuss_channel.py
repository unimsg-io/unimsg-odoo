import logging
import threading
from datetime import timedelta

from markupsafe import Markup

from odoo import Command, _, api, fields, models, tools
from odoo.exceptions import ValidationError

from odoo.addons.mail.tools.discuss import Store
from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi
from odoo.addons.unimsg.tools.unimsg_exception import UnimsgError

_logger = logging.getLogger(__name__)


class DiscussChannel(models.Model):
    """Conversation with one contact of a unimsg account (any platform)."""

    _inherit = "discuss.channel"

    channel_type = fields.Selection(
        selection_add=[("unimsg", "Unimsg Conversation")],
        ondelete={"unimsg": "cascade"},
    )
    unimsg_identifier = fields.Char(string="Contact Identifier", index="btree_not_null")
    unimsg_account_id = fields.Many2one("unimsg.account", string="Unimsg Account")
    unimsg_identity_id = fields.Many2one(
        "unimsg.contact.identity", string="Contact Identity", index="btree_not_null"
    )
    unimsg_partner_id = fields.Many2one(
        "res.partner", string="Unimsg Partner", index="btree_not_null"
    )
    unimsg_platform = fields.Selection(
        related="unimsg_account_id.platform", string="Platform"
    )
    last_unimsg_mail_message_id = fields.Many2one(
        "mail.message", string="Last Contact Message", index="btree_not_null"
    )
    unimsg_read_pending_uid = fields.Char(
        copy=False, help="Last customer message an agent read, not yet acknowledged."
    )
    unimsg_read_acked_uid = fields.Char(
        copy=False, help="Last customer message acknowledged to unimsg as read."
    )
    unimsg_typing_pending = fields.Boolean(copy=False)
    unimsg_typing_at = fields.Datetime(copy=False)
    unimsg_window_enforced = fields.Boolean(compute="_compute_unimsg_window")
    unimsg_channel_valid_until = fields.Datetime(compute="_compute_unimsg_window")
    unimsg_channel_active = fields.Boolean(compute="_compute_unimsg_window")

    _sql_constraints = [
        (
            "group_public_id_check",
            "CHECK (channel_type = 'channel' OR channel_type = 'unimsg' "
            "OR group_public_id IS NULL)",
            "Group authorization and group auto-subscription are only supported "
            "on channels and unimsg conversations.",
        ),
    ]

    @staticmethod
    def _unimsg_widen_group_check(definition: str) -> str:
        """Let ``unimsg`` conversations carry an authorized group.

        Another module may declare the same constraint (same name, its own
        channel type) and win depending on the load order; the definition is
        completed instead of replaced so every channel type keeps working.
        """
        if "'unimsg'" in definition:
            return definition
        return definition.replace(
            "OR group_public_id IS NULL",
            "OR channel_type = 'unimsg' OR group_public_id IS NULL",
        )

    def _add_sql_constraints(self):
        cls = type(self)
        cls._sql_constraints = [
            (
                key,
                (
                    self._unimsg_widen_group_check(definition)
                    if key == "group_public_id_check"
                    else definition
                ),
                message,
            )
            for key, definition, message in cls._sql_constraints
        ]
        return super()._add_sql_constraints()

    # ------------------------------------------------------------
    # CONSTRAINTS / COMPUTES
    # ------------------------------------------------------------

    @api.constrains("channel_type", "unimsg_identifier", "unimsg_identity_id")
    def _check_unimsg_identifier(self):
        missing = self.filtered(
            lambda c: c.channel_type == "unimsg"
            and not (c.unimsg_identifier or c.unimsg_identity_id)
        )
        if missing:
            raise ValidationError(
                _(
                    "A contact identifier is required for unimsg conversations %(names)s",
                    names=", ".join(missing.mapped("display_name")),
                )
            )

    @api.constrains("group_public_id", "group_ids")
    def _constraint_group_id_channel(self):
        valid = self.filtered(lambda c: c.channel_type == "unimsg")
        super(DiscussChannel, self - valid)._constraint_group_id_channel()

    @api.depends(
        "channel_type",
        "last_unimsg_mail_message_id",
        "unimsg_account_id.window_policy",
        "unimsg_account_id.window_hours",
    )
    def _compute_unimsg_window(self):
        now = fields.Datetime.now()
        for channel in self:
            account = channel.unimsg_account_id
            enforced = (
                channel.channel_type == "unimsg" and account.window_policy == "enforce"
            )
            last = channel.last_unimsg_mail_message_id
            valid_until = (
                last.create_date + timedelta(hours=account.window_hours or 24)
                if enforced and last
                else False
            )
            channel.unimsg_window_enforced = enforced
            channel.unimsg_channel_valid_until = valid_until
            channel.unimsg_channel_active = (not enforced) or bool(
                valid_until and valid_until > now
            )

    def _compute_group_public_id(self):
        unimsg_channels = self.filtered(lambda c: c.channel_type == "unimsg")
        unimsg_channels.filtered(lambda c: not c.group_public_id).group_public_id = (
            self.env.ref("base.group_user")
        )
        super(DiscussChannel, self - unimsg_channels)._compute_group_public_id()

    # ------------------------------------------------------------
    # READ RECEIPTS / TYPING (queued, sent by a cron)
    # ------------------------------------------------------------

    def _unimsg_send_typing(self):
        """Queue the "typing" indicator, at most once every ten seconds."""
        now = fields.Datetime.now()
        due = self.sudo().filtered(
            lambda c: c.channel_type == "unimsg"
            and (
                not c.unimsg_typing_at
                or now - c.unimsg_typing_at > timedelta(seconds=10)
            )
        )
        if due:
            due.write({"unimsg_typing_at": now})
            self.env["unimsg.message"]._mark_read(due, typing=True)

    @api.model
    def _cron_send_read_receipts(self):
        """Tell unimsg which customer messages agents read (best effort)."""
        commit = not getattr(threading.current_thread(), "testing", False)
        channels = self.sudo().search(
            [
                "|",
                ("unimsg_read_pending_uid", "!=", False),
                ("unimsg_typing_pending", "=", True),
            ],
            limit=100,
        )
        for channel in channels:
            pending = channel.unimsg_read_pending_uid
            uid = pending or channel.unimsg_read_acked_uid
            vals = {"unimsg_read_pending_uid": False, "unimsg_typing_pending": False}
            if uid:
                try:
                    with self.env.cr.savepoint():
                        UnimsgApi(channel.unimsg_account_id).mark_read(
                            uid, typing=channel.unimsg_typing_pending
                        )
                    if pending:
                        vals["unimsg_read_acked_uid"] = pending
                except UnimsgError as err:
                    _logger.info(
                        "unimsg: read receipt of %s dropped: %s", channel.id, err
                    )
            channel.write(vals)
            if commit:
                self.env.cr.commit()

    # ------------------------------------------------------------
    # MAILING
    # ------------------------------------------------------------

    def _get_notify_valid_parameters(self):
        if self.channel_type == "unimsg":
            return super()._get_notify_valid_parameters() | {"unimsg_inbound_msg_uid"}
        return super()._get_notify_valid_parameters()

    def _notify_thread(self, message, msg_vals=False, **kwargs):
        parent_msg_id = kwargs.pop("parent_msg_id", False)
        extra = kwargs.pop("unimsg_inbound_extra", None) or {}
        # the unimsg message must exist before notifying to be part of the store
        uid = kwargs.get("unimsg_inbound_msg_uid")
        if uid and self.channel_type == "unimsg":
            self.env["unimsg.message"].create(
                self._get_inbound_unimsg_message_values(
                    message, uid, parent_msg_id, extra
                )
            )
        return super()._notify_thread(message, msg_vals=msg_vals, **kwargs)

    def _get_inbound_unimsg_message_values(
        self, mail_message, uid, parent_msg_id=False, extra=None
    ):
        self.ensure_one()
        values = {
            "mail_message_id": mail_message.id,
            "message_type": "inbound",
            "msg_uid": uid,
            "parent_id": parent_msg_id,
            "state": "received",
            "account_id": self.unimsg_account_id.id,
            "identity_id": self.unimsg_identity_id.id,
        }
        if self.unimsg_identifier:
            kind = self.unimsg_identity_id.identifier_kind
            prefix = (
                "+" if kind == "phone" or self.unimsg_platform == "whatsapp" else ""
            )
            values["recipient"] = f"{prefix}{self.unimsg_identifier}"
        return values | (extra or {})

    def message_post(
        self,
        *args,
        body="",
        attachment_ids=None,
        message_type="notification",
        parent_id=False,
        **kwargs,
    ):
        valid_parent_id = False
        if parent_id and self.unimsg_identifier:
            parent_msg = self.env["mail.message"].browse(parent_id).unimsg_message_ids
            if (
                len(parent_msg) == 1
                and parent_msg.message_type == "outbound"
                and parent_msg.recipient_formatted == self.unimsg_identifier
            ):
                valid_parent_id = parent_id

        if message_type != "unimsg_message" or self.channel_type != "unimsg":
            message = super().message_post(
                *args,
                body=body,
                attachment_ids=attachment_ids,
                message_type=message_type,
                parent_id=parent_id,
                **kwargs,
            )
            if valid_parent_id:
                message.parent_id = valid_parent_id
            return message

        messages = None
        # a single media per message: audio is sent apart from the text
        if not kwargs.get("unimsg_inbound_msg_uid") and attachment_ids and body:
            audio_types = self.env["unimsg.message"]._SUPPORTED_ATTACHMENT_TYPE["audio"]
            attachments = self.env["ir.attachment"].browse(attachment_ids)
            audio = attachments.filtered(lambda a: a.mimetype in audio_types)
            if audio:
                body_message = super().message_post(
                    *args,
                    message_type=message_type,
                    body=body,
                    attachment_ids=(attachments - audio).ids,
                    parent_id=parent_id,
                    **kwargs,
                )
                audio_message = super().message_post(
                    *args,
                    message_type=message_type,
                    attachment_ids=audio.ids,
                    parent_id=parent_id,
                    **kwargs,
                )
                messages = body_message + audio_message
        if not messages:
            messages = super().message_post(
                *args,
                body=body,
                message_type=message_type,
                attachment_ids=attachment_ids,
                parent_id=parent_id,
                **kwargs,
            )

        outbound_vals = []
        for new_msg in messages:
            if not new_msg.unimsg_message_ids:
                outbound_vals.append(self._get_outbound_unimsg_message_values(new_msg))
        if messages.author_id == self.unimsg_partner_id:
            self.last_unimsg_mail_message_id = new_msg
            self._bus_send_store(
                self,
                {
                    "unimsg_channel_valid_until": self.unimsg_channel_valid_until,
                    "unimsg_window_enforced": self.unimsg_window_enforced,
                },
            )
        if outbound_vals:
            self.env["unimsg.message"].create(outbound_vals)._send()
        if valid_parent_id:
            messages.parent_id = valid_parent_id
        return messages[0]

    def _get_outbound_unimsg_message_values(self, mail_message):
        self.ensure_one()
        values = {
            "body": mail_message.body,
            "mail_message_id": mail_message.id,
            "message_type": "outbound",
            "account_id": self.unimsg_account_id.id,
            "identity_id": self.unimsg_identity_id.id,
        }
        number = (
            self.unimsg_identifier
            and (
                f"+{self.unimsg_identifier}"
                if self.unimsg_identity_id.identifier_kind == "phone"
                or self.unimsg_platform == "whatsapp"
                else self.unimsg_identifier
            )
        ) or self.unimsg_partner_id.phone_sanitized
        if number:
            values["recipient"] = number
        return values

    # ------------------------------------------------------------
    # CHANNEL LOOKUP / CREATION
    # ------------------------------------------------------------

    def _get_unimsg_channel_domain(self, account, identifiers):
        """Domain of the channel holding ``identifiers`` on ``account``."""
        if identifiers.get("identifier"):
            return [
                ("channel_type", "=", "unimsg"),
                ("unimsg_account_id", "=", account.id),
                ("unimsg_identifier", "=", identifiers["identifier"]),
            ]
        return []

    def _get_unimsg_channel_create_values(
        self, account, identifiers, sender_name=False
    ):
        default_name = sender_name or identifiers.get("identifier")
        if (
            not sender_name
            and default_name
            and self.env["res.partner"]._unimsg_identifier_kind(account, identifiers)
            == "phone"
        ):
            # a phone number without profile name is shown in E.164 (+ prefix)
            default_name = f"+{default_name}"
        partner = self.env["res.partner"]._find_or_create_from_unimsg_identifiers(
            identifiers, default_name, account
        )
        identity = partner._get_unimsg_identity(account, identifiers.get("identifier"))
        return {
            "name": default_name,
            "channel_type": "unimsg",
            "unimsg_account_id": account.id,
            "unimsg_partner_id": partner.id,
            "unimsg_identity_id": identity.id,
            "unimsg_identifier": identifiers.get("identifier"),
        }

    def _get_unimsg_channel_from_identifiers(
        self,
        account,
        identifiers,
        sender_name=False,
        create_if_not_found=False,
        related_message=False,
    ):
        """Find or create the channel of a contact.

        When the contact answers a template, the channel must contain the
        people responsible for the document the template was sent from.
        """
        domain = self._get_unimsg_channel_domain(account, identifiers)
        if not domain:
            return self.env["discuss.channel"]
        related_record = False
        responsible = self.env["res.partner"]
        if related_message:
            related_record = self.env[related_message.model].browse(
                related_message.res_id
            )
            responsible = related_record._unimsg_get_responsible(
                related_message=related_message,
                related_record=related_record,
                unimsg_account=account,
            ).partner_id

        channel = self.sudo().search(domain, order="create_date desc, id desc", limit=1)
        if responsible:
            channel = channel.filtered(
                lambda c: all(r in c.channel_member_ids.partner_id for r in responsible)
            )

        partners_to_notify = responsible
        record_name = None
        if related_message:
            record_name = related_message.record_name
            if not record_name and related_message.res_id:
                record_name = (
                    self.env[related_message.model]
                    .browse(related_message.res_id)
                    .display_name
                )
        if not channel and create_if_not_found:
            values = self._get_unimsg_channel_create_values(
                account, identifiers, sender_name
            )
            name = (
                f"{values['name']} ({record_name})" if record_name else values["name"]
            )
            channel = (
                self.sudo()
                .with_context(tools.clean_context(self.env.context))
                .create(values | {"name": name})
            )
            partners_to_notify |= channel.unimsg_partner_id
            if related_message:
                self._post_related_document_notes(
                    channel, related_message, related_record
                )
            if (
                partners_to_notify == channel.unimsg_partner_id
                and account.notify_user_ids.partner_id
            ):
                partners_to_notify |= account.notify_user_ids.partner_id
            channel.channel_member_ids = [Command.clear()] + [
                Command.create({"partner_id": partner.id})
                for partner in partners_to_notify
            ]
            channel._broadcast(partners_to_notify.ids)
        return channel

    def _post_related_document_notes(self, channel, related_message, related_record):
        """Link the new channel and the document it relates to, both ways."""
        model_name = self.env["ir.model"]._get(related_message.model).display_name
        record_name = related_message.record_name or related_record.display_name
        base_url = self.get_base_url()
        url = Markup("{base_url}/odoo/{model}/{res_id}").format(
            base_url=base_url,
            model=related_message.model,
            res_id=related_message.res_id,
        )
        channel.message_post(
            body=Markup(
                '<p>{info}<a target="_blank" href="{url}">{name}</a></p>'
            ).format(
                info=_("Related %(model_name)s: ", model_name=model_name),
                url=url,
                name=record_name,
            ),
            message_type="comment",
            author_id=self.env.ref("base.partner_root").id,
            subtype_xmlid="mail.mt_note",
        )
        if hasattr(related_record, "message_post"):
            channel_url = Markup("{base_url}/odoo/discuss.channel/{id}").format(
                base_url=base_url, id=channel.id
            )
            related_record.message_post(
                author_id=self.env.ref("base.partner_root").id,
                body=Markup(
                    '<p>{info} <a target="_blank" class="o_unimsg_channel_redirect" '
                    'data-oe-id="{id}" href="{url}">{name}</a></p>'
                ).format(
                    info=_("A new unimsg channel is created for this document"),
                    id=channel.id,
                    url=channel_url,
                    name=channel.display_name,
                ),
                message_type="comment",
                subtype_xmlid="mail.mt_note",
            )

    def unimsg_channel_join_and_pin(self):
        """Join the channel as the current user and pin it."""
        self.ensure_one()
        if self.channel_type != "unimsg":
            raise ValidationError(
                _("This join method is not possible for regular channels.")
            )
        self.check_access("write")
        partner = self.env.user.partner_id
        member = self.channel_member_ids.filtered(lambda m: m.partner_id == partner)
        if member:
            if not member.is_pinned:
                member.write({"unpin_dt": False})
        else:
            new_member = (
                self.env["discuss.channel.member"]
                .with_context(tools.clean_context(self.env.context))
                .sudo()
                .create([{"partner_id": partner.id, "channel_id": self.id}])
            )
            new_member.channel_id.message_post(
                body=Markup('<div class="o_mail_notification">{}</div>').format(
                    _("joined the channel")
                ),
                message_type="notification",
                subtype_xmlid="mail.mt_comment",
            )
            self._bus_send_store(
                Store(new_member).add(self, {"memberCount": self.member_count})
            )
        return Store(self).get_result()

    # ------------------------------------------------------------
    # OVERRIDES
    # ------------------------------------------------------------

    def _action_unfollow(self, partner=None, guest=None):
        if (
            partner
            and self.channel_type == "unimsg"
            and next(
                (
                    m.partner_id
                    for m in self.channel_member_ids
                    if not m.partner_id.partner_share
                ),
                self.env["res.partner"],
            )
            == partner
        ):
            msg = _(
                "You can't leave this channel. As you are the owner of this "
                "conversation, you can only delete it."
            )
            partner._bus_send_transient_message(self, msg)
            return
        super()._action_unfollow(partner, guest)

    def _to_store(self, store: Store):
        super()._to_store(store)
        for channel in self.filtered(lambda c: c.channel_type == "unimsg"):
            store.add(
                channel,
                {
                    "unimsg_channel_valid_until": channel.unimsg_channel_valid_until,
                    "unimsg_partner_id": Store.one(
                        channel.unimsg_partner_id, only_id=True
                    ),
                    "unimsg_platform": channel.unimsg_platform,
                    "unimsg_window_enforced": channel.unimsg_window_enforced,
                    "window_hours": channel.unimsg_account_id.window_hours,
                },
            )

    def _types_allowing_seen_infos(self):
        return super()._types_allowing_seen_infos() + ["unimsg"]

    def execute_command_leave(self, **kwargs):
        if self.channel_type == "unimsg":
            self.action_unfollow()
        else:
            super().execute_command_leave(**kwargs)
