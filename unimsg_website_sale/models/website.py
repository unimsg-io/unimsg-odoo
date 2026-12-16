from odoo import fields, models


class Website(models.Model):
    _inherit = "website"

    unimsg_sale_template_id = fields.Many2one(
        comodel_name="unimsg.template",
        string="Order Confirmation Template",
        domain=[("model", "=", "sale.order"), ("status", "=", "approved")],
        help="Sent to the customer when an order of this website is confirmed.",
    )

    def _get_settings_to_copy_onto_new_default_website(self):
        return super()._get_settings_to_copy_onto_new_default_website() + [
            "unimsg_sale_template_id"
        ]
