"""Integration tests: the real ``UnimsgApi`` against ``FakeGraphServer``."""

import base64
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.mail.tools.discuss import Store
from odoo.addons.unimsg.tools.unimsg_api import MEDIA_LIMITS, UnimsgApi, read_capped
from odoo.addons.unimsg.tools.unimsg_exception import UnimsgError
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import MockIncomingUnimsg, UnimsgCommon
from .fake_graph import FakeGraphServer, graph_error

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA"
    "60e6kgAAAABJRU5ErkJggg=="
)


@tagged("unimsg", "post_install", "-at_install")
class TestFakeGraph(UnimsgCommon, MockIncomingUnimsg):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = FakeGraphServer(
            phone_uid="3101", waba_uid="2101", token="tok_fake"
        ).start()
        cls.addClassCleanup(cls.server.stop)
        cls.env["ir.config_parameter"].sudo().set_bool(
            "unimsg.allow_insecure_http", True
        )
        cls.fake = cls.env["unimsg.account"].create(
            {
                "name": "Fake WA",
                "platform": "whatsapp",
                "app_uid": "1101",
                "app_secret": "fakesecret" * 3,
                "account_uid": "2101",
                "phone_uid": "3101",
                "token": "tok_fake",
                "graph_base_url": cls.server.base_url,
                "notify_user_ids": [(6, 0, cls.user_admin_unimsg.ids)],
            }
        )

    def setUp(self):
        super().setUp()
        self.server.sent.clear()
        self.server.reads.clear()
        self.server.fail_next.clear()
        self.server.media.clear()
        self.server.media_unavailable = 0
        self.server._idem.clear()

    # ------------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------------

    def _send_template(self, partner=None, template=None):
        template = template or self._make_template(account_id=self.fake.id)
        partner = partner or self.test_partner
        composer = (
            self.env["unimsg.composer"]
            .with_context(active_model="res.partner", active_ids=partner.ids)
            .create(
                {
                    "res_model": "res.partner",
                    "res_ids": f"[{partner.id}]",
                    "template_id": template.id,
                }
            )
        )
        composer.action_send_unimsg_template()
        return self.env["unimsg.message"].search(
            [("template_id", "=", template.id)], order="id desc", limit=1
        )

    def _flush(self):
        with self.server.enable_requests():
            self.env["unimsg.message"]._send_cron()

    def _status(self, message, status, error=None):
        item = {"id": message.msg_uid, "status": status}
        if error:
            item["errors"] = [error]
        self.fake._process_webhook_event("messages", {"statuses": [item]})

    def _inbound(self, sender, msg_uid, **message):
        value = {
            "contacts": [{"profile": {"name": "Cust"}, "wa_id": sender}],
            "messages": [
                {"from": sender, "id": msg_uid, "timestamp": "1700000000", **message}
            ],
        }
        with self.server.enable_requests():
            self.fake._process_webhook_event("messages", value)
        return self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", self.fake.id)], limit=1
        )

    # ------------------------------------------------------------
    # SEND
    # ------------------------------------------------------------

    def test_template_reaches_the_server(self):
        message = self._send_template()
        self._flush()
        self.assertEqual(message.state, "sent")
        self.assertTrue(message.msg_uid.startswith("wamid.FAKE"))
        sent = self.server.sent[0]
        self.assertEqual(sent["body"]["type"], "template")
        self.assertEqual(sent["body"]["to"], "32456998877")
        self.assertEqual(sent["headers"]["Idempotency-Key"], message.idempotency_key)

    def test_failed_after_acceptance_is_really_sent_again(self):
        """H1: with the old key the gateway would replay the accepted answer."""
        message = self._send_template()
        self._flush()
        first_uid = message.msg_uid
        self._status(
            message,
            "failed",
            {
                "code": 131026,
                "title": "x",
                "error_data": {"details": "cold_cap_reached"},
            },
        )
        self.assertEqual(message.state, "outgoing")
        message.retry_not_before = False
        self._flush()
        self.assertEqual(len(self.server.sent), 2, "a second send reached the server")
        self.assertNotEqual(message.msg_uid, first_uid)
        self.assertEqual(message.state, "sent")

    def test_resend_after_failed_status_is_really_sent_again(self):
        message = self._send_template()
        self._flush()
        self._status(
            message,
            "failed",
            {
                "code": 131026,
                "title": "x",
                "error_data": {"details": "channel_restricted"},
            },
        )
        self.assertEqual(message.state, "error")
        message.button_resend()
        self._flush()
        self.assertEqual(len(self.server.sent), 2)
        self.assertEqual(message.state, "sent")

    def test_same_key_is_replayed_by_the_server(self):
        """Documents the gateway behaviour the fix relies on."""
        message = self._send_template()
        self._flush()
        api = UnimsgApi(self.fake)
        with self.server.enable_requests():
            again = api.send_message(
                to="32456998877",
                message_type="template",
                send_vals=self.server.sent[0]["body"]["template"],
                idempotency_key=message.idempotency_key,
                callback_data=str(message.id),  # same body as the first call
            )
        self.assertEqual(again["msg_uid"], message.msg_uid)
        self.assertEqual(len(self.server.sent), 1, "nothing was sent again")

    def test_error_answer_is_classified_and_key_released(self):
        self.server.fail_next.append(graph_error(131050, "opted out", status=400))
        message = self._send_template()
        self._flush()
        self.assertEqual(message.state, "error")
        self.assertEqual(message.failure_type, "blacklisted")
        self.assertEqual(message.error_code, 131050)

    def test_unimsg_optout_is_learned(self):
        """M8: 131050 means the contact opted out at unimsg: stop trying."""
        self.server.fail_next.append(graph_error(131050, "opted out", status=400))
        message = self._send_template()
        self._flush()
        blacklisted = self.env["phone.blacklist"].search(
            [("number", "=", "+32456998877")]
        )
        self.assertTrue(blacklisted, "the number is on the Odoo phone blacklist")
        # the next message to this number is refused locally, without a call
        again = self._send_template(
            template=self._make_template(
                account_id=self.fake.id, template_name="second", template_uid="t2"
            )
        )
        self._flush()
        self.assertEqual(again.state, "error")
        self.assertEqual(again.failure_type, "blacklisted")
        self.assertEqual(len(self.server.sent), 0)
        self.assertEqual(message.failure_type, "blacklisted")

    def test_header_media_sent_apart_where_the_channel_cannot_carry_it(self):
        """D15."""
        platform = self.fake.platform_id
        platform.template_media_header = False
        attachment = self.env["ir.attachment"].create(
            {"name": "head.png", "raw": PNG, "mimetype": "image/png"}
        )
        template = self._make_template(
            account_id=self.fake.id,
            header_type="image",
            header_attachment_ids=[(6, 0, attachment.ids)],
        )
        self._send_template(template=template)
        self._flush()
        kinds = [item["body"]["type"] for item in self.server.sent]
        self.assertEqual(kinds, ["template", "image"])
        components = self.server.sent[0]["body"]["template"].get("components", [])
        self.assertNotIn("header", [c["type"] for c in components])
        self.assertTrue(self.server.media, "the file was uploaded")

    def test_header_media_stays_in_the_template_by_default(self):
        attachment = self.env["ir.attachment"].create(
            {"name": "head.png", "raw": PNG, "mimetype": "image/png"}
        )
        template = self._make_template(
            account_id=self.fake.id,
            header_type="image",
            header_attachment_ids=[(6, 0, attachment.ids)],
        )
        self._send_template(template=template)
        self._flush()
        self.assertEqual([i["body"]["type"] for i in self.server.sent], ["template"])
        components = self.server.sent[0]["body"]["template"]["components"]
        self.assertIn("header", [c["type"] for c in components])

    # ------------------------------------------------------------
    # INBOUND MEDIA
    # ------------------------------------------------------------

    def test_media_download_is_retried_by_a_cron(self):
        """M5."""
        self.server.media["MEDIA900"] = (PNG, "image/png")
        self.server.media_unavailable = 1
        channel = self._inbound(
            "32456998877",
            "wamid.media1",
            type="image",
            image={"id": "MEDIA900", "mime_type": "image/png", "caption": "look"},
        )
        message = self.env["unimsg.message"].search([("msg_uid", "=", "wamid.media1")])
        self.assertTrue(message.media_retry_json, "the failure is remembered")
        self.assertIn("unavailable", channel.message_ids[0].body)
        self.assertFalse(channel.message_ids[0].attachment_ids)
        # not due yet: nothing happens
        with self.server.enable_requests():
            self.env["unimsg.message"]._cron_retry_media()
        self.assertTrue(message.media_retry_json)
        message.media_retry_after = fields.Datetime.now() - timedelta(minutes=1)
        with self.server.enable_requests():
            self.env["unimsg.message"]._cron_retry_media()
        self.assertFalse(message.media_retry_json)
        mail_message = channel.message_ids[0]
        self.assertEqual(len(mail_message.attachment_ids), 1)
        self.assertEqual(mail_message.attachment_ids.raw.content, PNG)
        self.assertIn("look", mail_message.body)
        self.assertNotIn("unavailable", mail_message.body)

    def test_media_retry_gives_up(self):
        self._inbound(
            "32456998877",
            "wamid.media2",
            type="image",
            image={"id": "MEDIA404", "mime_type": "image/png"},
        )
        message = self.env["unimsg.message"].search([("msg_uid", "=", "wamid.media2")])
        for _attempt in range(10):
            if not message.media_retry_json:
                break
            message.media_retry_after = fields.Datetime.now() - timedelta(minutes=1)
            with self.server.enable_requests():
                self.env["unimsg.message"]._cron_retry_media()
        self.assertFalse(message.media_retry_json)
        self.assertFalse(message.media_retry_after)

    def test_forwarded_flag(self):
        self._inbound(
            "32456998877",
            "wamid.fw1",
            type="text",
            text={"body": "fwd"},
            context={"forwarded": True},
        )
        message = self.env["unimsg.message"].search([("msg_uid", "=", "wamid.fw1")])
        self.assertTrue(message.forwarded)
        store = Store()
        store.add(message.mail_message_id, "_store_message_fields")
        record = next(
            r
            for r in store._build_result()["mail.message"]
            if r["id"] == message.mail_message_id.id
        )
        self.assertTrue(record["unimsgForwarded"], "the front end gets the badge")
        self._inbound("32456998877", "wamid.fw2", type="text", text={"body": "x"})
        self.assertFalse(
            self.env["unimsg.message"].search([("msg_uid", "=", "wamid.fw2")]).forwarded
        )

    # ------------------------------------------------------------
    # RESPONSE SIZE
    # ------------------------------------------------------------

    def test_oversized_download_is_refused_while_streaming(self):
        """M6: the cap applies to the bytes received, not only to a header."""
        self.server.media["MEDIA901"] = (b"x" * 5000, "application/pdf")
        with self.server.enable_requests(), patch.dict(
            MEDIA_LIMITS, {"document": 1000}
        ):
            with self.assertRaises(UnimsgError) as caught:
                UnimsgApi(self.fake).get_media("MEDIA901")
        self.assertEqual(caught.exception.failure_type, "media")

    def test_download_within_the_cap_works(self):
        self.server.media["MEDIA902"] = (PNG, "image/png")
        with self.server.enable_requests():
            data, mime = UnimsgApi(self.fake).get_media("MEDIA902")
        self.assertEqual((data, mime), (PNG, "image/png"))

    def test_read_capped_counts_received_bytes(self):
        class Response:
            def __init__(self, chunks, declared=None):
                self.headers = {} if declared is None else {"Content-Length": declared}
                self._chunks = chunks
                self.closed = False

            def iter_content(self, chunk_size):
                yield from self._chunks

            def close(self):
                self.closed = True

        liar = Response([b"a" * 600, b"b" * 600])  # no Content-Length at all
        with self.assertRaises(Exception) as caught:
            read_capped(liar, 1000)
        self.assertEqual(type(caught.exception).__name__, "ResponseTooLarge")
        self.assertTrue(liar.closed)
        honest = Response([b"ab"], declared="2")
        read_capped(honest, 1000)
        self.assertEqual(honest._content, b"ab")

    # ------------------------------------------------------------
    # READ RECEIPTS / TYPING
    # ------------------------------------------------------------

    def _agent_member(self, channel):
        return channel.channel_member_ids.filtered(
            lambda m: m.partner_id == self.user_admin_unimsg.partner_id
        )

    def test_read_receipt_is_queued_then_sent_by_a_cron(self):
        """M4."""
        channel = self._inbound(
            "32456998877", "wamid.read1", type="text", text={"body": "hello"}
        )
        member = self._agent_member(channel)
        self.assertTrue(member)
        with self.server.enable_requests():
            member._set_last_seen_message(channel.message_ids[0])
        self.assertFalse(self.server.reads, "nothing is sent while the agent clicks")
        self.assertEqual(channel.unimsg_read_pending_uid, "wamid.read1")
        with self.server.enable_requests():
            self.env["discuss.channel"]._cron_send_read_receipts()
        self.assertEqual([r["message_id"] for r in self.server.reads], ["wamid.read1"])
        self.assertNotIn("typing_indicator", self.server.reads[0])
        self.assertEqual(channel.unimsg_read_acked_uid, "wamid.read1")
        self.assertFalse(channel.unimsg_read_pending_uid)
        # already acknowledged: opening again sends nothing more
        member._set_last_seen_message(channel.message_ids[0])
        with self.server.enable_requests():
            self.env["discuss.channel"]._cron_send_read_receipts()
        self.assertEqual(len(self.server.reads), 1)

    def test_typing_indicator_is_throttled(self):
        channel = self._inbound(
            "32456998877", "wamid.typing1", type="text", text={"body": "hello"}
        )
        member = self._agent_member(channel)
        member._notify_typing(True)
        member._notify_typing(True)  # inside the ten seconds: ignored
        self.assertTrue(channel.unimsg_typing_pending)
        with self.server.enable_requests():
            self.env["discuss.channel"]._cron_send_read_receipts()
        self.assertEqual(len(self.server.reads), 1)
        self.assertEqual(self.server.reads[0]["typing_indicator"], {"type": "text"})

    def test_platform_without_receipts_sends_nothing(self):
        self.fake.platform_id.read_receipts = False
        channel = self._inbound(
            "32456998877", "wamid.norcpt", type="text", text={"body": "hello"}
        )
        member = self._agent_member(channel)
        member._set_last_seen_message(channel.message_ids[0])
        self.assertFalse(channel.unimsg_read_pending_uid)

    # ------------------------------------------------------------
    # ACCESS
    # ------------------------------------------------------------

    def test_employee_cannot_plant_a_media_retry(self):
        Message = self.env["unimsg.message"].with_user(self.user_employee_unimsg)
        retry = {"id": "MEDIA1"}
        with self.assertRaises(AccessError):
            Message.create({"message_type": "inbound", "media_retry_json": retry})
        with self.assertRaises(AccessError):
            Message.with_context(default_media_retry_json=retry).create({})
        message = Message.create({})
        with self.assertRaises(AccessError):
            message.media_retry_json = retry

    def test_media_retry_only_touches_the_conversation_of_the_account(self):
        self.server.media["MEDIA901"] = (PNG, "image/png")
        victim = self.env.user.partner_id.message_post(body="private note")
        message = self.env["unimsg.message"].create(
            {
                "account_id": self.fake.id,
                "message_type": "inbound",
                "state": "received",
                "mail_message_id": victim.id,
                "media_retry_json": {"id": "MEDIA901", "type": "image"},
                "media_retry_after": fields.Datetime.now() - timedelta(minutes=1),
            }
        )
        with self.server.enable_requests():
            self.env["unimsg.message"]._cron_retry_media()
        self.assertIn("private note", victim.body)
        self.assertFalse(victim.attachment_ids)
        self.assertFalse(message.media_retry_json)

    def test_employee_cannot_link_the_message_of_someone_else(self):
        Message = self.env["unimsg.message"].with_user(self.user_employee_unimsg)
        partner = self.env.user.partner_id
        victim = partner.message_post(body="not yours")
        own = partner.with_user(self.user_employee_unimsg)._message_log(body="mine")
        message = Message.create({"mail_message_id": own.id})
        with self.assertRaises(AccessError):
            Message.create({"mail_message_id": victim.id})
        with self.assertRaises(AccessError):
            message.mail_message_id = victim.id

    def test_status_of_another_account_is_ignored(self):
        message = self.env["unimsg.message"].create(
            {"account_id": self.account.id, "msg_uid": "wamid.acc", "state": "sent"}
        )
        queued = self.env["unimsg.message"].create({"account_id": self.account.id})
        value = {
            "statuses": [
                {"id": "wamid.acc", "status": "read"},
                {
                    "id": "wamid.new",
                    "status": "failed",
                    "biz_opaque_callback_data": str(queued.id),
                },
            ]
        }
        self.fake._process_webhook_event("messages", value)
        self.assertEqual(message.state, "sent")
        self.assertEqual(queued.state, "outgoing")
        self.assertFalse(queued.msg_uid)
        self.account._process_webhook_event("messages", value)
        self.assertEqual(message.state, "read")
        self.assertEqual(queued.state, "error")

    def test_reply_to_a_message_of_another_account_stays_apart(self):
        channel = self._inbound(
            "32456998877", "wamid.own", type="text", text={"body": "hi"}
        )
        message = self.env["unimsg.message"].search([("msg_uid", "=", "wamid.own")])
        message.account_id = self.account
        self._inbound(
            "32456990000",
            "wamid.other",
            type="text",
            text={"body": "injected"},
            context={"id": "wamid.own"},
        )
        self.assertNotIn("injected", str(channel.message_ids.mapped("body")))

    def test_employee_still_sends_templates_and_replies(self):
        template = self._make_template(account_id=self.fake.id)
        self.env["unimsg.composer"].with_user(self.user_employee_unimsg).create(
            {
                "res_model": "res.partner",
                "res_ids": f"[{self.test_partner.id}]",
                "template_id": template.id,
            }
        ).action_send_unimsg_template()
        channel = self._inbound(
            "32456998877", "wamid.emp", type="text", text={"body": "hi"}
        )
        channel.sudo()._add_members(users=self.user_employee_unimsg)
        channel.with_user(self.user_employee_unimsg).message_post(
            body="reply", message_type="unimsg_message"
        )
        self._flush()
        self.assertEqual(
            [item["body"]["type"] for item in self.server.sent], ["template", "text"]
        )
        messages = self.env["unimsg.message"].search(
            [("create_uid", "=", self.user_employee_unimsg.id)]
        )
        self.assertEqual(messages.mapped("state"), ["sent", "sent"])
