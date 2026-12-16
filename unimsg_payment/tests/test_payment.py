from odoo.tests import tagged

from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_payment", "post_install", "-at_install")
class TestUnimsgPayment(UnimsgCommon):
    def _wizard(self):
        return self.env["payment.link.wizard"].create(
            {
                "res_model": "res.partner",
                "res_id": self.test_partner.id,
                "amount": 50.0,
                "currency_id": self.env.company.currency_id.id,
                "partner_id": self.test_partner.id,
            }
        )

    def test_smoke(self):
        wizard = self._wizard()
        self.assertEqual(
            wizard._get_unimsg_safe_fields(),
            {
                "partner_id.name",
                "currency_id.symbol",
                "amount",
                "company_id.name",
                "description",
                "link",
            },
        )
        demo = self.env.ref("unimsg_payment.unimsg_template_payment_link")
        self.assertEqual(demo.model, "payment.link.wizard")
        self.assertEqual(demo.status, "draft")
        self.assertEqual(len(demo.variable_ids), 5)

    def test_action_send_logs_on_record(self):
        wizard = self._wizard()
        record = self.env[wizard.res_model].browse(wizard.res_id)
        if "message_ids" not in record._fields:
            self.skipTest("payment link record has no chatter")
        before = len(record.message_ids)
        wizard.action_send_unimsg()
        self.assertEqual(len(record.message_ids), before + 1)
        self.assertIn("for unimsg", record.message_ids[0].body)

    def test_can_send_flag(self):
        wizard = self._wizard().with_user(self.user_employee_unimsg)
        self.assertFalse(wizard.can_send_unimsg)
        self._make_template(
            model_id=self.env["ir.model"]._get_id("payment.link.wizard"),
            phone_field="partner_id.phone",
        )
        wizard.invalidate_recordset()
        self.assertTrue(wizard.can_send_unimsg)

    def test_send_on_transient_model(self):
        template = self._make_template(
            model_id=self.env["ir.model"]._get_id("payment.link.wizard"),
            phone_field="partner_id.phone",
            body="Pay {{1}}",
            variable_ids=[
                (
                    0,
                    0,
                    {
                        "name": "{{1}}",
                        "line_type": "body",
                        "field_type": "field",
                        "field_name": "amount",
                        "demo_value": "10",
                    },
                )
            ],
        )
        wizard = self._wizard()
        action = wizard.action_send_unimsg()
        self.assertEqual(action["res_model"], "unimsg.composer")
        composer = (
            self.env["unimsg.composer"].with_context(**action["context"]).create({})
        )
        self.assertEqual(composer.res_model, "payment.link.wizard")
        self.assertEqual(composer._get_res_ids(), [wizard.id])
        self.assertEqual(composer.template_id, template)
        self.assertEqual(composer.phone, self.test_partner.phone)
        with self.mockUnimsgGateway():
            messages = composer._send_unimsg_template(force_send_by_cron=False)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages.recipient_formatted, "32456998877")
        self.assertEqual(len(self._sent), 1)
