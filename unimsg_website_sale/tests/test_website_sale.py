from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged

from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_website_sale", "post_install", "-at_install")
class TestUnimsgWebsiteSale(UnimsgCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env["website"].search([], limit=1)
        cls.template = cls._make_template(
            cls,
            name="Order",
            template_name="order_test",
            model_id=cls.env["ir.model"]._get_id("sale.order"),
            phone_field=False,
            use_default_recipient=True,
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Unimsg Product", "list_price": 10.0}
        )

    def _order(self, website=None):
        return self.env["sale.order"].create(
            {
                "partner_id": self.test_partner.id,
                "website_id": website.id if website else False,
                "order_line": [
                    (0, 0, {"product_id": self.product.id, "product_uom_qty": 1})
                ],
            }
        )

    def test_smoke(self):
        self.assertIn(
            "unimsg_sale_template_id", self.env["res.config.settings"]._fields
        )
        self.assertTrue(self.website._fields["unimsg_sale_template_id"])

    def test_confirm_sends(self):
        self.website.unimsg_sale_template_id = self.template
        order = self._order(self.website)
        with self.mockUnimsgGateway():
            order.action_confirm()
        self.assertEqual(order.state, "sale")
        message = self.env["unimsg.message"].search(
            [("template_id", "=", self.template.id)]
        )
        self.assertEqual(len(message), 1)
        self.assertEqual(message.recipient_formatted, "32456998877")

    def test_confirm_without_template_or_website(self):
        self.website.unimsg_sale_template_id = False
        order = self._order(self.website)
        order.action_confirm()
        self.assertEqual(order.state, "sale")
        self.website.unimsg_sale_template_id = self.template
        other = self._order()
        other.action_confirm()
        self.assertEqual(other.state, "sale")
        self.assertFalse(
            self.env["unimsg.message"].search([("template_id", "=", self.template.id)])
        )

    def test_failure_never_breaks_confirmation(self):
        self.website.unimsg_sale_template_id = self.template
        order = self._order(self.website)
        with patch(
            "odoo.addons.unimsg.wizard.unimsg_composer.UnimsgComposer."
            "_send_unimsg_template",
            side_effect=ValueError("boom"),
        ), self.assertLogs("odoo.addons.unimsg_website_sale", "ERROR"):
            order.action_confirm()
        self.assertEqual(order.state, "sale")


@tagged("unimsg", "unimsg_website_sale", "post_install", "-at_install")
class TestUnimsgAbandonedCart(UnimsgCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env["website"].create({"name": "Unimsg Cart Site"})
        cls.template = cls._make_template(
            cls,
            name="Cart",
            template_name="cart_test",
            template_uid="cart_uid",
            model_id=cls.env["ir.model"]._get_id("sale.order"),
            phone_field=False,
            use_default_recipient=True,
            body="Back to {{1}}",
            variable_ids=[
                (
                    0,
                    0,
                    {
                        "name": "{{1}}",
                        "line_type": "body",
                        "field_type": "portal_url",
                        "demo_value": "https://x",
                    },
                )
            ],
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Cart Product", "list_price": 10.0}
        )

    def _cart(self, partner=None, date_order=None):
        order = self.env["sale.order"].create(
            {
                "partner_id": (partner or self.test_partner).id,
                "website_id": self.website.id,
                "order_line": [
                    (0, 0, {"product_id": self.product.id, "product_uom_qty": 1})
                ],
            }
        )
        order.date_order = date_order or fields.Datetime.now()
        return order

    def _enable(self):
        self.website.write(
            {
                "send_abandoned_cart_followup": True,
                "unimsg_sale_cart_recovery_template_id": self.template.id,
            }
        )

    def test_demo_template_and_cron(self):
        demo = self.env.ref("unimsg_website_sale.unimsg_template_abandoned_cart")
        self.assertEqual(demo.status, "draft")
        cron = self.env.ref("unimsg_website_sale.ir_cron_send_abandoned_cart_unimsg")
        self._enable()
        self.assertTrue(cron.active)
        self.website.unimsg_sale_cart_recovery_template_id = False
        self.assertFalse(cron.active)

    def test_cart_template_fallback_and_url(self):
        cart = self._cart()
        self.assertEqual(
            cart._get_cart_recovery_template_unimsg(),
            self.env.ref("unimsg_website_sale.unimsg_template_abandoned_cart"),
        )
        self._enable()
        self.assertEqual(cart._get_cart_recovery_template_unimsg(), self.template)
        url = cart.with_context(
            unimsg_use_cart_recovery_url=True
        )._unimsg_get_portal_url()
        self.assertTrue(url.startswith(f"/shop/cart?id={cart.id}&access_token="))

    def test_send_batch(self):
        self._enable()
        carts = self._cart() | self._cart()
        with self.mockUnimsgGateway():
            carts._cart_recovery_unimsg_send()
        self.assertTrue(all(carts.mapped("cart_recovery_unimsg_sent")))
        messages = self.env["unimsg.message"].search(
            [("template_id", "=", self.template.id)]
        )
        self.assertEqual(len(messages), 2)

    def test_cron_only_recent_carts_and_flags_phoneless(self):
        old = self._cart(date_order=fields.Datetime.now() - timedelta(days=3))
        self._enable()
        self.website.send_abandoned_cart_unimsg_activation_time = (
            fields.Datetime.now() - timedelta(days=1)
        )
        nophone_partner = self.env["res.partner"].create({"name": "No Phone"})
        nophone = self._cart(nophone_partner, fields.Datetime.now() - timedelta(hours=1))
        ok = self._cart(date_order=fields.Datetime.now() - timedelta(hours=1))
        carts = old | nophone | ok
        self.env["sale.order"].invalidate_model(["is_abandoned_cart"])
        self.website.cart_abandoned_delay = 0.0001
        with (
            self.mockUnimsgGateway(),
            patch.object(self.env.registry["ir.cron"], "_commit_progress"),
        ):
            self.env["website"]._cron_send_abandoned_cart_unimsg()
        self.assertFalse(old.cart_recovery_unimsg_sent)
        self.assertTrue(nophone.cart_recovery_unimsg_sent)
        self.assertTrue(ok.cart_recovery_unimsg_sent)
        messages = self.env["unimsg.message"].search(
            [("template_id", "=", self.template.id)]
        )
        self.assertEqual(len(messages), 1)
        self.assertTrue(carts)
