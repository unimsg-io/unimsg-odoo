from odoo import fields, models


class AccountFollowupFollowupLine(models.Model):
    _inherit = "account_followup.followup.line"

    unimsg_template_id = fields.Many2one(
        comodel_name="unimsg.template",
        domain="[('model', '=', 'res.partner'), ('status', '=', 'approved')]",
    )
    send_unimsg = fields.Boolean("Unimsg")
