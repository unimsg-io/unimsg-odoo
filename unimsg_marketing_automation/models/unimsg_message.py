from odoo import _, fields, models
from odoo.osv import expression

# states that end a message without delivering it
_FINAL_FAILURE_STATES = ("error", "bounced", "cancel")


class UnimsgMessage(models.Model):
    _inherit = "unimsg.message"

    links_click_datetime = fields.Datetime(
        "Clicked On", help="Stores last click datetime in case of multi clicks."
    )
    marketing_trace_ids = fields.One2many(
        "marketing.trace", "unimsg_message_id", string="Marketing Traces"
    )

    def set_clicked(self):
        self.write({"links_click_datetime": fields.Datetime.now()})
        for trace in self.sudo().marketing_trace_ids:
            trace.process_event("unimsg_click")
        return self

    def _process_statuses(self, value, account):
        """Fire the marketing event of each processed status.

        Only ``read`` has a trigger (``unimsg_read``); ``sent`` and
        ``delivered`` are not triggers, so no event is fired for them.
        """
        processed = super()._process_statuses(value, account)
        for message in processed.filtered(lambda m: m.state == "read"):
            for trace in message.sudo().marketing_trace_ids:
                trace.process_event("unimsg_read")
        return processed

    def _get_gc_domain(self):
        """Keep the messages campaign statistics are computed from (D16)."""
        return expression.AND(
            [super()._get_gc_domain(), [("marketing_trace_ids", "=", False)]]
        )

    def _handle_error(self, *args, **kwargs):
        super()._handle_error(*args, **kwargs)
        traces = self.sudo().marketing_trace_ids
        # a message queued for a retry (rate limit, network) is not lost yet
        if not traces or self.state not in _FINAL_FAILURE_STATES:
            return
        traces.write(
            {
                "state": "canceled",
                "schedule_date": self.env.cr.now(),
                "state_msg": _("Message canceled"),
            }
        )
        if self.state == "bounced":
            for trace in traces:
                trace.process_event("unimsg_bounced")
