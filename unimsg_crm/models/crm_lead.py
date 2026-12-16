from odoo import _, fields, models
from odoo.fields import Domain


class CrmLead(models.Model):
    _inherit = "crm.lead"

    unimsg_channel_count = fields.Integer(
        string="# Unimsg Chats", related="partner_id.unimsg_channel_count"
    )

    def action_open_lead_unimsg_channels(self):
        """Open the unimsg conversations of the lead's customer."""
        self.ensure_one()
        if not self.partner_id:
            domain = Domain.FALSE
        else:
            domain = Domain.AND(
                [
                    Domain("channel_type", "=", "unimsg"),
                    Domain("channel_partner_ids", "in", self.partner_id.ids),
                ]
            )
        return {
            "name": _("Unimsg Chats"),
            "type": "ir.actions.act_window",
            "res_model": "discuss.channel",
            "domain": domain,
            "views": [
                (self.env.ref("unimsg.discuss_channel_view_list_unimsg").id, "list")
            ],
        }
