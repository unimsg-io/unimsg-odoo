from freezegun import freeze_time

from odoo.addons.account_followup.tests.test_account_followup import (
    TestAccountFollowupReports,
)
from odoo.addons.unimsg.tests.common import UnimsgCommon
from odoo.tests import Command, tagged


class _SuMixin:
    """Run the unimsg fixtures (set up after the accounting ones) as superuser."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(su=True)


@tagged("unimsg", "unimsg_account_followup", "post_install", "-at_install")
class TestUnimsgFollowup(UnimsgCommon, _SuMixin, TestAccountFollowupReports):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner_a.write(
            {"phone": "+32499123456", "country_id": cls.env.ref("base.be").id}
        )
        cls.unimsg_template = cls.env["unimsg.template"].create(
            {
                "name": "Unimsg Followup test template",
                "template_name": "unimsg_followup_test",
                "account_id": cls.account.id,
                "model_id": cls.env["ir.model"]._get_id("res.partner"),
                "phone_field": "phone",
                "body": "Unimsg Followup {{1}}",
                "status": "approved",
                "template_uid": "tpl_followup",
                "variable_ids": [
                    Command.create(
                        {
                            "name": "{{1}}",
                            "line_type": "body",
                            "field_type": "user_name",
                        }
                    ),
                ],
            }
        )

    def create_followup(self, delay):
        followup = super().create_followup(delay)
        followup.send_unimsg = True
        followup.unimsg_template_id = self.unimsg_template
        return followup

    def test_unimsg_followup_cron(self):
        cron = self.env.ref("account_followup.ir_cron_follow_up")
        self.env.company.automatic_invoice_reminder = True
        followup_10 = self.create_followup(delay=10)

        self._create_invoice_followup("2022-01-01", partner=self.partner_a, post=True)
        known = self.env["unimsg.message"].search([])
        with (
            freeze_time("2022-01-11"),
            self.mockUnimsgGateway(),
            self.enter_registry_test_mode(),
        ):
            self.assertPartnerFollowup(self.partner_a, followup_10)
            cron.method_direct_trigger()
        message = self.env["unimsg.message"].search([]) - known
        self.assertEqual(len(message), 1)
        self.assertEqual(message.template_id, self.unimsg_template)
        self.assertEqual(message.mail_message_id.res_id, self.partner_a.id)
        self.assertIn("Unimsg Followup", message.mail_message_id.body)
        self.assertEqual(len(self._sent), 1)
        self.assertEqual(self._sent[0]["to"], "32499123456")

    def test_demo_template(self):
        template = self.env.ref(
            "unimsg_account_followup.unimsg_template_payment_reminder"
        )
        self.assertEqual(template.status, "draft")
        self.assertEqual(template.button_ids.website_url, "/my/invoices/overdue")
        template.variable_ids._check_field_name()
