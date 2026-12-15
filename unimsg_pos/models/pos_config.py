from odoo import fields, models


class PosConfig(models.Model):
    _inherit = "pos.config"

    unimsg_enabled = fields.Boolean("Unimsg Enabled", default=False)
    unimsg_receipt_template_id = fields.Many2one(
        "unimsg.template",
        string="Receipt template",
        domain=[("model", "=", "pos.order"), ("status", "=", "approved")],
    )
    unimsg_invoice_template_id = fields.Many2one(
        "unimsg.template",
        string="Invoice template",
        domain=[("model", "=", "account.move"), ("status", "=", "approved")],
    )
