from odoo import api, fields, models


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

    def _get_activity_trigger_type_ordered_list(self):
        if self.activity_id.unimsg_template_id:
            return ["unimsg_open", "unimsg_click", "unimsg_reply"]
        return super()._get_activity_trigger_type_ordered_list()
