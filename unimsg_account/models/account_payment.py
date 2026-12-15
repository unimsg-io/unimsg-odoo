from odoo import models


class AccountPayment(models.Model):
    _inherit = "account.payment"

    def _get_unimsg_safe_fields(self) -> set:
        """Fields a non-admin template author may use."""
        return {
            "partner_id.mobile",
            "currency_id.symbol",
        }
