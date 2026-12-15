from odoo import models
from odoo.osv import expression


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    def message_post(self, *args, **kwargs):
        """Mark the campaign message an inbound message answers as replied.

        The answered message is, in order: the one the customer replied to
        (``context.id``, stored as ``parent_id``), else the latest template
        message sent to the same contact (identity first, then recipient) that
        has marketing traces and is neither failed nor already replied.
        """
        new_msg = super().message_post(*args, **kwargs)
        if kwargs.get("message_type") != "unimsg_message" or not kwargs.get(
            "unimsg_inbound_msg_uid"
        ):
            return new_msg
        received = new_msg.sudo().unimsg_message_ids.filtered(
            lambda m: m.message_type == "inbound"
        )[:1]
        if not received:
            return new_msg
        Message = self.env["unimsg.message"].sudo()
        parent = received.parent_id
        if not parent:
            contact_domain = [
                ("recipient_formatted", "=", received.recipient_formatted)
            ]
            if received.identity_id:
                contact_domain = expression.OR(
                    [[("identity_id", "=", received.identity_id.id)], contact_domain]
                )
            parent = Message.search(
                expression.AND(
                    [
                        contact_domain,
                        [
                            ("message_type", "=", "outbound"),
                            ("account_id", "=", received.account_id.id),
                            ("template_id", "!=", False),
                            ("marketing_trace_ids", "!=", False),
                            ("state", "not in", ["error", "replied"]),
                        ],
                    ]
                ),
                order="id DESC",
                limit=1,
            )
        if parent.marketing_trace_ids:
            for trace in parent.marketing_trace_ids:
                trace.process_event("unimsg_replied")
            parent.state = "replied"
        return new_msg
