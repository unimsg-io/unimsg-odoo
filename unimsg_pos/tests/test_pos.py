from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import file_open

from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_pos", "post_install", "-at_install")
class TestUnimsgPos(UnimsgCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with file_open("unimsg_pos/static/src/img/receipt.png", "rb") as handle:
            cls.png = handle.read()

    def setUp(self):
        super().setUp()
        self.pos_model = self.env["ir.model"]._get_id("pos.order")
        self.move_model = self.env["ir.model"]._get_id("account.move")
        self.receipt_tmpl = self._make_pos_template(
            template_name="pos_rcpt",
            template_type="utility",
            header_type="image",
        )
        self.marketing_tmpl = self._make_pos_template(
            template_name="pos_mkt", template_type="marketing"
        )
        self.config = self.env["pos.config"].create(
            {
                "name": "Unimsg POS",
                "unimsg_enabled": True,
                "unimsg_receipt_template_id": self.receipt_tmpl.id,
            }
        )

    def _make_pos_template(self, **kwargs):
        vals = {
            "model_id": self.pos_model,
            "phone_field": False,
            "use_default_recipient": True,
        }
        vals.update(kwargs)
        if vals.get("header_type") == "image":
            vals["header_attachment_id"] = (
                self.env["ir.attachment"]
                .create(
                    {
                        "name": "r.png",
                        "raw": self.png,
                        "mimetype": "image/png",
                        "res_model": "unimsg.template",
                    }
                )
                .id
            )
        return self._make_template(**vals)

    def _make_order(self):
        session = self.env["pos.session"].create({"config_id": self.config.id})
        return self.env["pos.order"].create(
            {
                "session_id": session.id,
                "company_id": self.env.company.id,
                "partner_id": self.test_partner.id,
                "pricelist_id": self.config.pricelist_id.id,
                "amount_tax": 0,
                "amount_total": 0,
                "amount_paid": 0,
                "amount_return": 0,
            }
        )

    def test_smoke_safe_fields_and_demo_template(self):
        self.assertEqual(
            self.env["pos.order"]._get_unimsg_safe_fields(),
            {"partner_id.name", "name", "company_id.name"},
        )
        demo = self.env.ref("unimsg_pos.unimsg_template_pos_receipt")
        self.assertEqual(demo.header_type, "image")
        self.assertEqual(demo.status, "draft")
        self.assertEqual(
            self.env.ref("unimsg_pos.unimsg_template_pos_marketing").template_type,
            "marketing",
        )

    def test_default_template_is_marketing_only(self):
        found = self.env["unimsg.template"]._find_default_for_model("pos.order")
        self.assertEqual(found, self.marketing_tmpl)
        self.marketing_tmpl.template_type = "utility"
        self.assertFalse(
            self.env["unimsg.template"]._find_default_for_model("pos.order")
        )

    def test_button_create_action_marketing_context(self):
        action = self.marketing_tmpl.button_create_action()
        self.assertIn("marketing", action.context)
        self.assertEqual(action.binding_model_id.model, "pos.order")

    def test_order_form_action_context(self):
        action = self.env["pos.order"].action_send_unimsg()
        self.assertEqual(action["context"]["template_types"], ["marketing"])

    def test_receipt_settings_constraints(self):
        settings = self.env["res.config.settings"].create(
            {"pos_config_id": self.config.id}
        )
        no_header = self._make_pos_template(template_name="pos_nohdr")
        with self.assertRaises(ValidationError):
            settings.pos_unimsg_receipt_template_id = no_header
            settings._check_unimsg_receipt_template()

    def test_invoice_constraint_uses_invoice_template(self):
        """Regression: the reference checked the receipt template's phone."""
        Template = self.env["unimsg.template"]
        # a valid invoice template, no receipt template: must pass
        invoice_ok = self._make_template(
            template_name="inv_phone",
            model_id=self.move_model,
            phone_field=False,
            use_default_recipient=True,
        )
        settings = self.env["res.config.settings"].new(
            {"pos_config_id": False, "pos_unimsg_invoice_template_id": invoice_ok.id}
        )
        self.assertFalse(settings.pos_unimsg_receipt_template_id)
        settings._check_unimsg_invoice_template()
        # an invoice template without phone field: must raise (the column is
        # required in DB, so use an unsaved record)
        invoice_bad = Template.new({"phone_field": False, "use_default_recipient": False})
        settings = self.env["res.config.settings"].new(
            {
                "pos_config_id": False,
                "pos_unimsg_receipt_template_id": self.receipt_tmpl.id,
                "pos_unimsg_invoice_template_id": invoice_bad.id,
            }
        )
        with self.assertRaises(ValidationError):
            settings._check_unimsg_invoice_template()

    def test_send_receipt(self):
        order = self._make_order()
        with (
            patch.object(
                type(order), "order_receipt_generate_image", return_value=self.png
            ),
            self.mockUnimsgGateway(),
        ):
            order.action_sent_receipt_on_unimsg("+32456998877")
        message = self.env["unimsg.message"].search(
            [("template_id", "=", self.receipt_tmpl.id)]
        )
        self.assertEqual(len(message), 1)
        self.assertEqual(order.mobile, "+32456998877")
        attachment = self.env["ir.attachment"].search(
            [("name", "=", f"Receipt-{order.name}.jpg")]
        )
        self.assertEqual(len(attachment), 1)

    def test_send_receipt_explicit_template_skips_invoice(self):
        order = self._make_order()
        order.to_invoice = True
        other = self._make_pos_template(
            template_name="pos_rcpt2", template_type="utility", header_type="image"
        )
        self.config.unimsg_enabled = False
        with (
            patch.object(
                type(order), "order_receipt_generate_image", return_value=self.png
            ),
            self.mockUnimsgGateway(),
        ):
            order.action_sent_receipt_on_unimsg("+32456998877", template=other)
        self.assertEqual(
            len(self.env["unimsg.message"].search([("template_id", "=", other.id)])),
            1,
        )

    def test_receipt_template_getter(self):
        order = self._make_order()
        self.assertEqual(order._get_unimsg_receipt_template(), self.receipt_tmpl)
        self.config.unimsg_enabled = False
        self.assertFalse(order._get_unimsg_receipt_template())

    def test_send_receipt_noop(self):
        order = self._make_order()
        before = order.mobile
        self.config.unimsg_enabled = False
        order.action_sent_receipt_on_unimsg("+32456998877")
        self.assertFalse(
            self.env["unimsg.message"].search(
                [("template_id", "=", self.receipt_tmpl.id)]
            )
        )
        self.assertEqual(order.mobile, before)

    def test_composer_returns_notification_for_pos_order(self):
        order = self._make_order()
        composer = self.env["unimsg.composer"].create(
            {
                "phone": "+32456998877",
                "template_id": self.marketing_tmpl.id,
                "res_model": "pos.order",
                "res_ids": f"[{order.id}]",
            }
        )
        with self.mockUnimsgGateway():
            res = composer._send_unimsg_template()
        self.assertEqual(res["tag"], "display_notification")
