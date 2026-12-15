from odoo import _, api, fields, models


class MarketingTrace(models.Model):
    _inherit = "marketing.trace"

    unimsg_message_id = fields.Many2one(
        "unimsg.message", string="Unimsg Message", index="btree_not_null"
    )

    @api.depends("mailing_trace_ids", "unimsg_message_id.links_click_datetime")
    def _compute_links_click_datetime(self):
        unimsg_traces = self.filtered("unimsg_message_id")
        super(MarketingTrace, self - unimsg_traces)._compute_links_click_datetime()
        for trace in unimsg_traces:
            trace.links_click_datetime = trace.unimsg_message_id.links_click_datetime

    def process_event(self, action):
        self.ensure_one()
        res = super().process_event(action)
        if not res:
            return res
        # (trigger fired) -> (trigger type of the children it makes pointless)
        cancel_rules = {
            "unimsg_read": (
                lambda t: t.activity_id.trigger_type == "unimsg_not_read",
                _("Parent message was read"),
            ),
            "unimsg_replied": (
                lambda t: t.activity_id.trigger_type == "unimsg_not_replied",
                _("Parent message was replied to"),
            ),
            "unimsg_click": (
                lambda t: t.activity_id.trigger_type == "unimsg_not_click",
                _("Parent message was clicked"),
            ),
            "unimsg_bounced": (
                lambda t: t.activity_id.trigger_type != "unimsg_bounced",
                _("Parent message was bounced"),
            ),
        }
        if action in cancel_rules:
            condition, message = cancel_rules[action]
            self.child_ids.filtered(
                lambda t: t.state == "scheduled" and condition(t)
            ).action_cancel(message=message)
        return res
