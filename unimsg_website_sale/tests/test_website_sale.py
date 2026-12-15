from unittest.mock import patch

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
            phone_field="partner_id.mobile",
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
