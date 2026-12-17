from odoo import fields, models
from odoo.exceptions import UserError

from odoo.addons.mail.tools.discuss import Store
from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi
from odoo.addons.unimsg.tools.unimsg_exception import UnimsgError


class MailMessage(models.Model):
    _inherit = "mail.message"

    message_type = fields.Selection(
        selection_add=[("unimsg_message", "Unimsg")],
        ondelete={
            "unimsg_message": lambda recs: recs.write({"message_type": "comment"})
        },
    )
    unimsg_message_ids = fields.One2many(
        "unimsg.message", "mail_message_id", string="Related Unimsg Messages"
    )

    def _message_reaction(self, content, action, partner, guest, store: Store = None):
        if self.message_type == "unimsg_message" and self.unimsg_message_ids:
            unimsg_msg = self.unimsg_message_ids[0]
            platform = unimsg_msg.account_id.platform_id
            if platform and not platform.reactions:
                return super()._message_reaction(content, action, partner, guest, store)
            if action == "add":
                # only one emoji per partner: replace the previous one
                previous = self.env["mail.message.reaction"].search(
                    [
                        ("message_id", "=", self.id),
                        ("partner_id", "=", partner.id),
                        ("guest_id", "=", guest.id),
                    ],
                    limit=1,
                )
                if previous:
                    previous_emoji = previous.content
                    if previous_emoji == content:
                        return
                    previous.unlink()
                    self._bus_send_reaction_group(previous_emoji)
            try:
                UnimsgApi(unimsg_msg.account_id).send_message(
                    to=unimsg_msg._assert_recipient(),
                    message_type="reaction",
                    send_vals={
                        "message_id": unimsg_msg.msg_uid,
                        "emoji": content if action == "add" else "",
                    },
                )
            except UnimsgError as err:
                raise UserError(str(err)) from err
        return super()._message_reaction(content, action, partner, guest, store)

    def _post_unimsg_reaction(self, reaction_content, partner):
        """Replace the reaction of ``partner`` (the contact) on this message."""
        self.ensure_one()
        to_delete = self.reaction_ids.filtered(lambda r: r.partner_id == partner)
        if to_delete:
            content = to_delete.content
            to_delete.unlink()
            self._bus_send_reaction_group(content)
        if reaction_content and self.id:
            self.env["mail.message.reaction"].create(
                {
                    "message_id": self.id,
                    "content": reaction_content,
                    "partner_id": partner.id,
                }
            )
            self._bus_send_reaction_group(reaction_content)

    def _to_store_defaults(self, target):
        return super()._to_store_defaults(target) + [
            "unimsgStatus",
            "unimsgDegraded",
            "unimsgPlatformKey",
            "unimsgForwarded",
        ]

    def _to_store(self, store: Store, fields, **kwargs):
        unimsg_fields = {
            "unimsgStatus",
            "unimsgDegraded",
            "unimsgPlatformKey",
            "unimsgForwarded",
        }
        super()._to_store(
            store, [f for f in fields if f not in unimsg_fields], **kwargs
        )
        if not unimsg_fields.intersection(fields):
            return
        unimsg_mail_messages = self.filtered(
            lambda m: m.message_type == "unimsg_message"
        )
        if not unimsg_mail_messages:
            return
        for unimsg_message in (
            self.env["unimsg.message"]
            .sudo()
            .search([("mail_message_id", "in", unimsg_mail_messages.ids)])
        ):
            store.add(
                unimsg_message.mail_message_id,
                {
                    "unimsgStatus": unimsg_message.state,
                    "unimsgDegraded": unimsg_message.degraded,
                    "unimsgPlatformKey": unimsg_message.platform or False,
                    "unimsgForwarded": unimsg_message.forwarded,
                },
            )
