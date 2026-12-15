from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    unimsg_sale_template_id = fields.Many2one(
        related="website_id.unimsg_sale_template_id", readonly=False
    )
