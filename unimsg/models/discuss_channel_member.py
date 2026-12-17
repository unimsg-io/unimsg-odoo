from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.mail.tools.discuss import Store


class DiscussChannelMember(models.Model):
    _inherit = "discuss.channel.member"

    @api.ondelete(at_uninstall=False)
    def _unlink_except_unimsg_channel_owner(self):
        """The first internal member owns the conversation and cannot leave it."""
        if self.env.su:
            return
        for member in self:
            channel = member.channel_id
            if not member.is_self or channel.channel_type != "unimsg":
                continue
            internal = channel.channel_member_ids.filtered(
                lambda m: not m.partner_id.partner_share
            )
            if member == internal[:1]:
                raise UserError(
                    _(
                        "You can't leave this channel. As you are the owner of this "
                        "conversation, you can only delete it."
                    )
                )

    def _set_last_seen_message(self, message, notify=True):
        """Tell unimsg (queued) that an agent read the customer's messages."""
        res = super()._set_last_seen_message(message, notify=notify)
        agents = self.filtered(
            lambda m: m.channel_id.channel_type == "unimsg"
            and m.partner_id != m.channel_id.unimsg_partner_id
        )
        self.env["unimsg.message"]._mark_read(agents.channel_id)
        return res

    def _notify_typing(self, is_typing):
        """Show the agent's typing to the customer (queued, throttled)."""
        res = super()._notify_typing(is_typing)
        if is_typing:
            self.filtered(
                lambda m: m.channel_id.channel_type == "unimsg"
                and m.partner_id != m.channel_id.unimsg_partner_id
            ).channel_id._unimsg_send_typing()
        return res

    @api.autovacuum
    def _gc_unpin_unimsg_channels(self):
        """Unpin read unimsg conversations idle for a day (five if unread).

        Keeps the operator's sidebar clean.
        """
        now = fields.Datetime.now()
        one_day_ago = now - timedelta(days=1)
        five_days_ago = now - timedelta(days=5)
        members = self.search(
            Domain.AND(
                [
                    [("is_pinned", "=", True)],
                    [("channel_id.channel_type", "=", "unimsg")],
                    Domain.OR(
                        [
                            [("last_seen_dt", "<", one_day_ago)],
                            [
                                ("last_seen_dt", "=", False),
                                ("channel_id.create_date", "<=", five_days_ago),
                            ],
                        ]
                    ),
                ]
            ),
            limit=1000,
        )
        to_unpin = members.filtered(
            lambda m: m.message_unread_counter == 0
            or (not m.last_seen_dt and m.channel_id.create_date <= five_days_ago)
            or (m.last_seen_dt and m.last_seen_dt <= five_days_ago)
        )
        to_unpin.unpin_dt = now
        for member in to_unpin:
            Store(bus_channel=member._bus_channel()).add(
                member.channel_id, {"close_chat_window": True}
            ).bus_send()
