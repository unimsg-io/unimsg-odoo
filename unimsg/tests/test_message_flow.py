from odoo.addons.unimsg.tools.unimsg_exception import UnimsgError
from odoo.tests import tagged

from .common import MockIncomingUnimsg, UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestMessageFlow(UnimsgCommon, MockIncomingUnimsg):
    def _composer(self, template, partner=None):
        partner = partner or self.test_partner
        return (
            self.env["unimsg.composer"]
            .with_context(
                active_model="res.partner",
                active_ids=partner.ids,
                default_res_ids=partner.ids,
            )
            .create(
                {
                    "res_model": "res.partner",
                    "res_ids": f"[{partner.id}]",
                    "template_id": template.id,
                }
            )
        )

    def test_send_template_from_composer(self):
        template = self._make_template()
        composer = self._composer(template)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        message = self.env["unimsg.message"].search([("template_id", "=", template.id)])
        self.assertEqual(len(message), 1)
        self.assertEqual(message.state, "sent")
        self.assertEqual(message.msg_uid, "test_um_1")
        self.assertEqual(self._sent[0]["to"], "32456998877")
        self.assertEqual(self._sent[0]["type"], "template")

    def test_error_marks_message_failed(self):
        template = self._make_template()
        composer = self._composer(template)
        error = UnimsgError("(#131050) opted out", 131050)
        with self.mockUnimsgGateway(responses=[error]):
            composer.action_send_unimsg_template()
        message = self.env["unimsg.message"].search([("template_id", "=", template.id)])
        self.assertEqual(message.state, "error")
        self.assertEqual(message.failure_type, "blacklisted")

    def test_window_expired_cancels_message(self):
        template = self._make_template()
        composer = self._composer(template)
        error = UnimsgError("(#131047) re-engagement", 131047)
        with self.mockUnimsgGateway(responses=[error]):
            composer.action_send_unimsg_template()
        message = self.env["unimsg.message"].search([("template_id", "=", template.id)])
        self.assertEqual(message.state, "cancel")

    def test_status_update_progression(self):
        template = self._make_template()
        composer = self._composer(template)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        message = self.env["unimsg.message"].search([("template_id", "=", template.id)])
        for status, expected in (("delivered", "delivered"), ("read", "read")):
            self.account._process_webhook_event(
                "messages",
                {
                    "statuses": [
                        {
                            "id": message.msg_uid,
                            "status": status,
                            "recipient_id": "32456998877",
                        }
                    ]
                },
            )
            self.assertEqual(message.state, expected)
        # a late "sent" must not downgrade the state
        self.account._process_webhook_event(
            "messages",
            {
                "statuses": [
                    {
                        "id": message.msg_uid,
                        "status": "sent",
                        "recipient_id": "32456998877",
                    }
                ]
            },
        )
        self.assertEqual(message.state, "read")

    def test_opt_out_keyword_blacklists(self):
        self.account._process_webhook_event(
            "messages", self._text_value("32456998877", "STOP", "wamid.stop1")
        )
        blacklisted = (
            self.env["phone.blacklist"].sudo().search([("number", "=", "+32456998877")])
        )
        self.assertTrue(blacklisted.active)

    def test_template_notice_in_active_channel_keeps_line_break(self):
        """The 'new template sent' notice renders its line break as HTML."""
        template = self._make_template()
        with self.mockUnimsgGateway():
            self._composer(template).action_send_unimsg_template()
        self.account._process_webhook_event(
            "messages", self._text_value("32456998877", "hi", "wamid.br1")
        )
        channel = self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", self.account.id)]
        )
        with self.mockUnimsgGateway():
            self._composer(template).action_send_unimsg_template()
        notice = channel.message_ids[0].body
        self.assertIn("<br>Future replies will be transferred to a new chat.", notice)
        self.assertNotIn("&lt;br&gt;", notice)
