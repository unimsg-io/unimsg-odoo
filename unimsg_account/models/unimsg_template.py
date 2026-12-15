from odoo import models


class UnimsgTemplate(models.Model):
    _inherit = "unimsg.template"

    def _get_sample_record(self):
        """Journal entries cannot render the invoice report: skip them."""
        if self.model == "account.move":
            return self.env[self.model].search([("move_type", "!=", "entry")], limit=1)
        return super()._get_sample_record()
