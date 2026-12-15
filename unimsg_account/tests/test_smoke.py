from odoo.tests import tagged
from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_account", "post_install", "-at_install")
class TestSmoke(UnimsgCommon):
    def test_safe_fields_and_demo_templates(self):
        self.assertEqual(
            self.env["account.move"]._get_unimsg_safe_fields(),
            {
                "invoice_date_due",
                "currency_id.symbol",
                "name",
                "company_id.name",
                "partner_id.name",
                "amount_total",
                "amount_residual",
            },
        )
        self.assertNotIn("amount", self.env["account.move"]._get_unimsg_safe_fields())
        self.assertEqual(
            self.env["account.payment"]._get_unimsg_safe_fields(),
            {"partner_id.mobile", "currency_id.symbol"},
        )
        for xml_id in (
            "unimsg_account.unimsg_template_invoice",
            "unimsg_account.unimsg_template_payment_receipt",
        ):
            template = self.env.ref(xml_id)
            self.assertEqual(template.status, "draft")
            self.assertEqual(template.header_type, "document")
        self.assertFalse(
            self.env.ref("unimsg_account.unimsg_template_invoice").error_msg
        )

    def test_invoice_template_usable_by_non_admin(self):
        """Regression: the invoice template only uses safe fields."""
        template = self.env.ref("unimsg_account.unimsg_template_invoice")
        safe = self.env["account.move"]._get_unimsg_safe_fields()
        used = {v.field_name for v in template.variable_ids if v.field_type == "field"}
        self.assertLessEqual(used, safe)
        # the constraint passes for a plain employee, not only for admins
        self.user_employee_unimsg.groups_id |= self.env.ref(
            "account.group_account_invoice"
        )
        template.variable_ids.with_user(self.user_employee_unimsg)._check_field_name()

    def test_sample_record_skips_entries(self):
        entry = self.env["account.move"].create({"move_type": "entry"})
        invoice = self.env["account.move"].create(
            {"move_type": "out_invoice", "partner_id": self.test_partner.id}
        )
        template = self.env.ref("unimsg_account.unimsg_template_invoice")
        sample = template._get_sample_record()
        self.assertNotEqual(sample, entry)
        self.assertEqual(sample.move_type, "out_invoice")
        self.assertTrue(invoice)
