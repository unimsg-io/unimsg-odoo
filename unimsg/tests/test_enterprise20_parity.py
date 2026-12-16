
from odoo.addons.mail.tools.discuss import Store
from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi
from odoo.fields import Domain
from odoo.tests import tagged

from .common import MockIncomingUnimsg, UnimsgCommon
from .fake_graph import FakeGraphServer


@tagged("unimsg", "post_install", "-at_install")
class TestEnterprise20Parity(UnimsgCommon, MockIncomingUnimsg):
    def _channel(self, number="32456000003", name="Sender"):
        self.account._process_webhook_event(
            "messages", self._text_value(number, "hi", f"um.par.{number}", name=name)
        )
        return self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", self.account.id)]
        )

    def test_domains_are_domain_objects(self):
        no_id = {"identifier": False}
        self.assertTrue(self.account._get_message_identifiers_domain(no_id).is_false())
        self.assertEqual(
            self.account._get_message_identifiers_domain({"identifier": "1"}),
            Domain("recipient_formatted", "=", "1"),
        )
        Channel = self.env["discuss.channel"]
        self.assertTrue(
            Channel._get_unimsg_channel_domain(self.account, no_id).is_false()
        )
        self.assertIsInstance(
            Channel._get_unimsg_channel_domain(self.account, {"identifier": "1"}),
            Domain,
        )
        self.assertFalse(
            Channel._get_unimsg_channel_from_identifiers(
                self.account, no_id, create_if_not_found=True
            )
        )

    def test_channel_name_and_display_name(self):
        channel = self._channel()
        self.assertEqual(channel.name, "Sender (+32456000003)")
        self.assertEqual(channel.display_name, "Sender (+32456000003)")
        self.assertEqual(channel._phone_get_number_fields(), ["unimsg_identifier"])

    def test_display_name_has_no_duplicate(self):
        channel = self._channel("32456000004", name=None)
        self.assertEqual(channel.name, "+32456000004")
        self.assertEqual(channel.display_name, "+32456000004")

    def test_partner_search_uses_core_phone_search(self):
        Partner = self.env["res.partner"]
        self.assertEqual(
            Partner._unimsg_search_phone_mobile("=", "0032456998877"),
            self.test_partner,
        )
        self.assertEqual(
            Partner._unimsg_search_phone_mobile("=like", "456998877"),
            self.test_partner,
        )
        self.assertFalse(Partner._unimsg_search_phone_mobile("=", " "))

    def test_list_reply_keeps_title_and_description(self):
        value = self._text_value("32456000005", "x", "um.par.list")
        value["messages"][0].update(
            {
                "type": "interactive",
                "interactive": {
                    "type": "list_reply",
                    "list_reply": {"id": "1", "title": "Opt", "description": "Desc"},
                },
            }
        )
        value["messages"][0].pop("text", None)
        self.account._process_webhook_event("messages", value)
        message = self.env["unimsg.message"].search([("msg_uid", "=", "um.par.list")])
        self.assertIn("Opt", message.mail_message_id.body)
        self.assertIn("Desc", message.mail_message_id.body)

    def test_multi_company_store_reads_account_name(self):
        company = self.env["res.company"].create({"name": "Other Co"})
        account = self.account.copy(
            {
                "name": "Other Account",
                "notify_user_ids": [(6, 0, self.user_admin_unimsg.ids)],
                "account_uid": "2999",
                "phone_uid": "3999",
                "allowed_company_ids": [(6, 0, company.ids)],
            }
        )
        employee = self.user_employee_unimsg
        channel = self.env["discuss.channel"].create(
            {
                "name": "Other channel",
                "channel_type": "unimsg",
                "unimsg_account_id": account.id,
                "unimsg_identifier": "32456000009",
                "unimsg_partner_id": self.test_partner.id,
                "channel_partner_ids": [(4, employee.partner_id.id)],
            }
        )
        self.assertFalse(account.with_user(employee).has_access("read"))
        store = Store()
        store.add(channel.with_user(employee), "_store_channel_fields")
        data = store._build_result()
        self.assertEqual(data["unimsg.account"][0]["name"], "Other Account")


@tagged("unimsg", "post_install", "-at_install")
class TestDebugLogging(UnimsgCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = FakeGraphServer(
            phone_uid="3201", waba_uid="2201", token="tok_dbg"
        ).start()
        cls.addClassCleanup(cls.server.stop)
        cls.env["ir.config_parameter"].sudo().set_bool(
            "unimsg.allow_insecure_http", True
        )
        cls.fake = cls.env["unimsg.account"].create(
            {
                "name": "Debug WA",
                "platform": "whatsapp",
                "app_uid": "1201",
                "app_secret": "dbgsecret" * 3,
                "account_uid": "2201",
                "phone_uid": "3201",
                "token": "tok_dbg",
                "graph_base_url": cls.server.base_url,
                "notify_user_ids": [(6, 0, cls.user_admin_unimsg.ids)],
            }
        )

    def _logs(self):
        return self.env["ir.logging"].search([]).filtered(
            lambda r: r.path.startswith(f"unimsg.account,id={self.fake.id},")
        )

    def test_requests_are_logged_when_debug_is_on(self):
        self.server.media["MEDIA1"] = (b"\x00\x01bin", "application/octet-stream")
        self.assertTrue(self.fake.action_debug())  # warning on first enable
        self.assertIsNone(self.fake.action_debug())
        with self.registry_test_mode(), self.server.enable_requests():
            UnimsgApi(self.fake).get_media("MEDIA1")
        logs = self._logs()
        self.assertTrue(logs.filtered(lambda r: r.name == "Unimsg Api Call"))
        responses = logs.filtered(lambda r: r.name == "Unimsg Response")
        self.assertTrue(responses)
        self.assertTrue(any("Status Code: 200" in r.message for r in responses))
        self.assertTrue(any("[Binary Content]" in r.message for r in responses))

    def test_no_log_when_debug_is_off(self):
        self.server.media["MEDIA2"] = (b"abc", "application/octet-stream")
        self.fake.action_debug()
        self.fake.action_stop_debug()
        self.assertFalse(self.fake.debug_logging)
        with self.registry_test_mode(), self.server.enable_requests():
            UnimsgApi(self.fake).get_media("MEDIA2")
        self.assertFalse(self._logs())
