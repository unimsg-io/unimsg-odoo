from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    def _get_unimsg_safe_fields(self) -> set:
        """Fields a non-admin template author may use."""
        return {
            "partner_id.name",
            "name",
            "company_id.name",
            "currency_id.symbol",
            "amount_total",
            "amount_residual",
            "invoice_date_due",
        }
