from odoo import Command
from odoo.addons.stock.tests.common import TestStockCommon
from odoo.tests import tagged

from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_stock", "post_install", "-at_install")
class TestUnimsgStock(TestStockCommon, UnimsgCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Test Partner",
                "phone": "+32 456 11 22 33",
                "country_id": cls.env.ref("base.be").id,
            }
        )
        cls.template = cls._make_template(
            cls,
            name="Test Unimsg Stock Picking",
            template_name="test_stock_picking",
            body="The stock movement has been validated successfully.",
            model_id=cls.env["ir.model"]._get_id("stock.picking"),
            phone_field="partner_id.phone",
            template_uid="tpl_stock",
        )

    def _create_picking(self):
        return self.env["stock.picking"].sudo().create(
            {
                "location_dest_id": self.customer_location.id,
                "location_id": self.stock_location.id,
                "partner_id": self.partner.id,
                "picking_type_id": self.picking_type_out.id,
                "move_line_ids": [
                    Command.create(
                        {
                            "product_id": self.productA.id,
                            "uom_id": self.productA.uom_id.id,
                            "location_id": self.stock_location.id,
                            "location_dest_id": self.customer_location.id,
                            "quantity": 1,
                        }
                    ),
                ],
            }
        )

    def test_unimsg_stock_picking(self):
        picking = self._create_picking()
        company = self.env.company.sudo()
        company.stock_text_confirmation = True
        company.stock_confirmation_type = "unimsg"
        company.stock_confirmation_unimsg_template_id = self.template.id
        known = self.env["unimsg.message"].search([])
        with self.mockUnimsgGateway():
            picking.button_validate()
        message = self.env["unimsg.message"].search([]) - known
        self.assertEqual(len(message), 1)
        self.assertEqual(message.template_id, self.template)
        self.assertEqual(message.mail_message_id.res_id, picking.id)
        self.assertEqual(len(self._sent), 1)
        self.assertEqual(self._sent[0]["to"], "32456112233")
        self.assertNotEqual(message.state, "error")

    def test_unimsg_stock_picking_default_recipient(self):
        """Without phone field, the picking customer is the recipient."""
        self.template.sudo().write(
            {"use_default_recipient": True, "phone_field": False}
        )
        picking = self._create_picking()
        company = self.env.company.sudo()
        company.stock_text_confirmation = True
        company.stock_confirmation_type = "unimsg"
        company.stock_confirmation_unimsg_template_id = self.template.id
        with self.mockUnimsgGateway():
            picking.button_validate()
        self.assertEqual(len(self._sent), 1)
        self.assertEqual(self._sent[0]["to"], "32456112233")

    def test_no_message_when_disabled(self):
        picking = self._create_picking()
        company = self.env.company.sudo()
        company.stock_text_confirmation = True
        company.stock_confirmation_type = "sms"
        company.stock_confirmation_unimsg_template_id = self.template.id
        known = self.env["unimsg.message"].search([])
        with self.mockUnimsgGateway():
            picking.button_validate()
        self.assertFalse(self.env["unimsg.message"].search([]) - known)

    def test_demo_template(self):
        template = self.env.ref(
            "unimsg_stock.unimsg_template_stock_picking_delivery_confirmation"
        ).sudo()
        self.assertEqual(template.status, "draft")
        template.variable_ids._check_field_name()
