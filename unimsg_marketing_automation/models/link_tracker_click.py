from odoo import api, fields, models


class LinkTrackerClick(models.Model):
    _inherit = "link.tracker.click"

    unimsg_message_id = fields.Many2one(
        "unimsg.message", string="Unimsg Message", ondelete="set null"
    )

    def _prepare_click_values_from_route(self, **route_values):
        click_values = super()._prepare_click_values_from_route(**route_values)
        if "campaign_id" not in click_values and route_values.get("unimsg_message_id"):
            message = self.env["unimsg.message"].browse(
                route_values["unimsg_message_id"]
            )
            campaign = message.marketing_trace_ids.activity_id.campaign_id[
                :1
            ].utm_campaign_id
            if campaign:
                click_values["campaign_id"] = campaign.id
        return click_values

    @api.model
    def add_click(self, code, **route_values):
        click = super().add_click(code, **route_values)
        if click and click.unimsg_message_id:
            click.unimsg_message_id.set_clicked()
        return click
