from odoo.tests import tagged

from .common import MockIncomingUnimsg, UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestWebhookFlow(UnimsgCommon, MockIncomingUnimsg):
    def _receive(self, account, sender, body, msg_uid, name="Sender"):
        value = self._text_value(sender, body, msg_uid, name=name)
        account._process_webhook_event("messages", value)

    def test_inbound_creates_channel_and_message(self):
        self._receive(self.account, "32456998877", "hello there", "wamid.in1", "Ann")
        channel = self.env["discuss.channel"].search(
            [
                ("channel_type", "=", "unimsg"),
                ("unimsg_account_id", "=", self.account.id),
            ]
        )
        self.assertEqual(len(channel), 1)
        self.assertEqual(channel.unimsg_platform, "whatsapp")
        self.assertIn("hello there", channel.message_ids[0].body)
        self.assertEqual(channel.message_ids[0].message_type, "unimsg_message")

    def test_duplicate_message_ignored(self):
        self._receive(self.account, "32456998877", "once", "wamid.in2")
        self._receive(self.account, "32456998877", "once", "wamid.in2")
        channel = self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", self.account.id)]
        )
        self.assertEqual(len(channel.message_ids), 1)

    def test_same_sender_reuses_channel(self):
        self._receive(self.account, "32456998877", "one", "wamid.in3")
        self._receive(self.account, "32456998877", "two", "wamid.in4")
        channel = self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", self.account.id)]
        )
        self.assertEqual(len(channel), 1)
        self.assertEqual(len(channel.message_ids), 2)

    def test_two_accounts_two_channels(self):
        self._receive(self.account, "32456998877", "wa", "wamid.in5")
        self._receive(self.account_telegram, "32456998877", "tg", "wamid.in6")
        channels = self.env["discuss.channel"].search([("channel_type", "=", "unimsg")])
        self.assertEqual(
            set(channels.mapped("unimsg_platform")) >= {"whatsapp", "telegram"}, True
        )

    def test_known_partner_is_linked(self):
        self._receive(self.account, "32456998877", "hi", "wamid.in7")
        channel = self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", self.account.id)]
        )
        self.assertEqual(channel.unimsg_partner_id, self.test_partner)

    def test_events_processed_by_cron(self):
        value = self._text_value("32456000002", "queued", "wamid.in8")
        event = self.env["unimsg.webhook.event"]._store(
            self.account, "hash-1", "messages", value
        )
        self.assertTrue(event)
        self.env["unimsg.webhook.event"]._cron_process()
        self.assertEqual(event.state, "done")
        self.assertTrue(
            self.env["discuss.channel"].search_count(
                [("unimsg_account_id", "=", self.account.id)]
            )
        )

    def test_phone_sender_without_name_is_shown_in_e164(self):
        value = self._text_value("32456000003", "hi", "wamid.in9", name=None)
        self.account._process_webhook_event("messages", value)
        channel = self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", self.account.id)]
        )
        self.assertEqual(channel.name, "+32456000003")
        self.assertEqual(channel.unimsg_partner_id.name, "+32456000003")
        self.assertEqual(channel.unimsg_partner_id.mobile, "+32456000003")

    def test_failed_event_can_be_retried(self):
        value = self._text_value("32456000003", "retry me", "wamid.retry1")
        event = self.env["unimsg.webhook.event"]._store(
            self.account, "hash-retry", "messages", value
        )
        event.write({"state": "error", "error": "boom"})
        event.action_retry()
        self.assertEqual((event.state, event.error), ("new", False))
        self.env["unimsg.webhook.event"]._cron_process()
        self.assertEqual(event.state, "done")
        self.assertTrue(
            self.env["unimsg.message"].search([("msg_uid", "=", "wamid.retry1")])
        )

    def test_bale_inbound_uses_the_phone_for_replies(self):
        bale = self.env["unimsg.account"].create(
            {
                "name": "Bale",
                "platform": "bale",
                "app_uid": "b1",
                "app_secret": "balesecret" * 3,
                "account_uid": "bw",
                "phone_uid": "bp",
                "token": "tok",
                "notify_user_ids": [(6, 0, self.user_admin_unimsg.ids)],
            }
        )
        bale._process_webhook_event(
            "messages", self._text_value("989921267228", "salam", "wamid.bale1")
        )
        channel = self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", bale.id)]
        )
        self.assertEqual(channel.unimsg_identifier, "989921267228")
        self.assertEqual(channel.unimsg_platform, "bale")
