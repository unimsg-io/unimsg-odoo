from odoo.tests import tagged

from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_hr_referral", "post_install", "-at_install")
class TestUnimsgHrReferral(UnimsgCommon):
    def test_smoke(self):
        wizard = self.env["hr.referral.link.to.share"].create({})
        self.assertEqual(
            wizard._get_unimsg_safe_fields(),
            {"job_id.name", "job_id.company_id.name", "url", "recipient"},
        )
        demo = self.env.ref("unimsg_hr_referral.unimsg_template_referral_sharing")
        self.assertEqual(demo.template_type, "marketing")
        self.assertEqual(demo.status, "draft")
        self.assertFalse(demo.phone_field)
        self.assertTrue(demo.use_default_recipient)
        self.assertEqual(wizard._phone_get_number_fields(), ["recipient"])

    def test_open_composer_and_send(self):
        job = self.env["hr.job"].create({"name": "Unimsg Dev"})
        action = job.action_open_unimsg_composer()
        self.assertEqual(action["res_model"], "unimsg.composer")
        self.assertEqual(action["context"]["active_model"], "hr.referral.link.to.share")
        template = self._make_template(
            model_id=self.env["ir.model"]._get_id("hr.referral.link.to.share"),
            phone_field=False,
            use_default_recipient=True,
            body="Join {{1}}",
            variable_ids=[
                (
                    0,
                    0,
                    {
                        "name": "{{1}}",
                        "line_type": "body",
                        "field_type": "field",
                        "field_name": "job_id.name",
                        "demo_value": "Dev",
                    },
                )
            ],
        )
        composer = (
            self.env["unimsg.composer"]
            .with_context(**action["context"])
            .create({"phone": "+32 456 11 22 33"})
        )
        self.assertEqual(composer.template_id, template)
        with self.mockUnimsgGateway():
            messages = composer._send_unimsg_template()
        self.assertEqual(messages.recipient_formatted, "32456112233")
        self.assertIn("Unimsg Dev", messages.mail_message_id.body)
