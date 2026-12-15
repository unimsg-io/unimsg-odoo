from datetime import timedelta

from odoo import api, fields, models
from odoo.osv import expression


class DiscussChannelMember(models.Model):
    _inherit = "discuss.channel.member"

    @api.autovacuum
    def _gc_unpin_unimsg_channels(self):
        """Unpin read unimsg conversations idle for a day (five if unread).

        Keeps the operator's sidebar clean.
        """
        now = fields.Datetime.now()
        one_day_ago = now - timedelta(days=1)
        five_days_ago = now - timedelta(days=5)
        members = self.search(
            expression.AND(
                [
                    [("is_pinned", "=", True)],
                    [("channel_id.channel_type", "=", "unimsg")],
                    expression.OR(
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
            member._bus_send("discuss.channel/unpin", {"id": member.channel_id.id})
