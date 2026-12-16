import json
import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    cart_recovery_unimsg_sent = fields.Boolean(
        string="Cart recovery Unimsg already sent"
    )

    def _unimsg_get_portal_url(self):
        self.ensure_one()
        if self.env.context.get("unimsg_use_cart_recovery_url"):
            self._portal_ensure_token()
            return f"/shop/cart?id={self.id}&access_token={self.access_token}"
        return super()._unimsg_get_portal_url()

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

    def _get_cart_recovery_template_unimsg(self):
        """Template used to recover this cart through unimsg.

        The website's abandoned cart template, else the module's default one,
        else an empty recordset.
        """
        self.ensure_one()
        template = self.website_id.unimsg_sale_cart_recovery_template_id
        template = template or self.env.ref(
            "unimsg_website_sale.unimsg_template_abandoned_cart",
            raise_if_not_found=False,
        )
        return template or self.env["unimsg.template"]

    def _cart_recovery_unimsg_send(self):
        """Queue the recovery message of the carts and flag them as sent."""
        sent_orders = self.env["sale.order"]
        for template, sale_orders in self.grouped(
            lambda order: order._get_cart_recovery_template_unimsg()
        ).items():
            if not template:
                continue
            composer = (
                self.env["unimsg.composer"]
                .with_context(unimsg_use_cart_recovery_url=True)
                .create(
                    {
                        "batch_mode": True,
                        "template_id": template.id,
                        "res_model": "sale.order",
                        "res_ids": json.dumps(sale_orders.ids),
                    }
                )
            )
            composer.sudo()._send_unimsg_template(force_send_by_cron=True)
            sent_orders += sale_orders
        sent_orders.write({"cart_recovery_unimsg_sent": True})
