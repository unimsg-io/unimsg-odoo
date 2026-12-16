from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    stock_confirmation_type = fields.Selection(
        selection_add=[("unimsg", "Unimsg")], ondelete={"unimsg": "set default"}
    )
    stock_confirmation_unimsg_template_id = fields.Many2one(
        "unimsg.template",
        string="Unimsg Template",
        help="Send a unimsg message to the customer once the order is delivered.",
    )
