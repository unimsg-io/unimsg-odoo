from odoo.addons.mail.tools.discuss import Store
from odoo.tests import tagged

from .common import MockIncomingUnimsg, UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestStore(UnimsgCommon, MockIncomingUnimsg):
    def _store_data(self, mail_message):
        store = Store().add(mail_message, "_store_message_fields")
        return store._build_result()["mail.message"][0]

    def test_inbound_message_carries_its_platform(self):
        self.account_telegram._process_webhook_event(
            "messages", self._text_value("555000111", "salam", "um.in.store1")
        )
        message = (
            self.env["unimsg.message"]
            .search([("msg_uid", "=", "um.in.store1")])
            .mail_message_id
        )
        self.assertEqual(self._store_data(message)["unimsgPlatformKey"], "telegram")

    def test_record_message_carries_the_sending_platform(self):
        template = self._make_template(account_id=self.account_telegram.id)
        composer = self.env["unimsg.composer"].create(
            {
                "res_model": "res.partner",
                "res_ids": f"[{self.test_partner.id}]",
                "template_id": template.id,
            }
        )
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        message = (
            self.env["unimsg.message"]
            .search([("template_id", "=", template.id)])
            .mail_message_id
        )
        self.assertEqual(message.model, "res.partner")
        self.assertEqual(self._store_data(message)["unimsgPlatformKey"], "telegram")
