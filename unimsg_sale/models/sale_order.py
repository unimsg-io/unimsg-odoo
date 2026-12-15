from odoo import models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _get_unimsg_safe_fields(self) -> set:
        """Fields a non-admin template author may use."""
        return {
            "partner_id.name",
            "name",
            "company_id.name",
            "currency_id.symbol",
            "amount_total",
            "portal_url",
        }
