from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _get_unimsg_safe_fields(self) -> set:
        """Fields a non-admin template author may use."""
        return {
            "partner_id.name",
            "name",
            "company_id.name",
            "carrier_tracking_url",
        }
