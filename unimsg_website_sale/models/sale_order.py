import logging

from odoo import models

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def action_confirm(self):
        res = super().action_confirm()
        for order in self.filtered(lambda o: o.website_id.unimsg_sale_template_id):
            order._unimsg_send_confirmation()
        return res

    def _unimsg_send_confirmation(self):
        """Queue the website template for this order; never raise.

        A failure here must not undo or block the confirmation, so the send
        runs in a savepoint and errors are only logged.
        """
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                composer = (
                    self.env["unimsg.composer"]
                    .with_context(active_model="sale.order", active_id=self.id)
                    .create(
                        {
                            "template_id": self.website_id.unimsg_sale_template_id.id,
                            "res_model": "sale.order",
                            "res_ids": f"[{self.id}]",
                        }
                    )
                )
                composer.sudo()._send_unimsg_template(force_send_by_cron=True)
        except Exception:
            _logger.exception(
                "Unimsg: could not send order details of %s", self.display_name
            )
