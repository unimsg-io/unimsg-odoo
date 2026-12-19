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
                "graph_base_url": "https://graph.unimsg.example",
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

    def _channel(self, account=None):
        return self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", (account or self.account).id)]
        )

    def test_echo_shown_as_sent_outbound_without_sending(self):
        self._receive(self.account, "32456998877", "hello", "wamid.e_in1", "Ann")
        channel = self._channel()
        with self.mockUnimsgGateway():
            self.account._process_webhook_event(
                "smb_message_echoes",
                self._echo_value("32456998877", "from the inbox", "wamid.e1"),
            )
        self.assertEqual(self._sent, [])
        mail_message = channel.message_ids[0]
        self.assertIn("from the inbox", mail_message.body)
        self.assertEqual(mail_message.message_type, "unimsg_message")
        self.assertNotEqual(mail_message.author_id, channel.unimsg_partner_id)
        ledger = mail_message.unimsg_message_ids
        self.assertEqual(len(ledger), 1)
        self.assertEqual(ledger.message_type, "outbound")
        self.assertEqual(ledger.state, "sent")
        self.assertEqual(ledger.msg_uid, "wamid.e1")

    def test_echo_duplicate_ignored(self):
        self._receive(self.account, "32456998877", "hello", "wamid.e_in2")
        value = self._echo_value("32456998877", "once", "wamid.e2")
        self.account._process_webhook_event("smb_message_echoes", value)
        self.account._process_webhook_event("smb_message_echoes", value)
        self.assertEqual(len(self._channel().message_ids), 2)

    def test_echo_of_own_send_is_not_posted_twice(self):
        self._receive(self.account, "32456998877", "hello", "wamid.e_in3")
        channel = self._channel()
        with self.mockUnimsgGateway():
            channel.message_post(
                body="sent from odoo",
                message_type="unimsg_message",
                subtype_xmlid="mail.mt_comment",
            )
        uid = channel.message_ids[0].unimsg_message_ids.msg_uid
        self.assertTrue(uid)
        self.account._process_webhook_event(
            "smb_message_echoes", self._echo_value("32456998877", "sent from odoo", uid)
        )
        self.assertEqual(len(channel.message_ids), 2)

    def test_echo_without_channel_is_skipped(self):
        self.account._process_webhook_event(
            "smb_message_echoes",
            self._echo_value("32456000009", "nobody wrote yet", "wamid.e4"),
        )
        self.assertFalse(self._channel())

    def test_echo_reaction_is_skipped(self):
        self._receive(self.account, "32456998877", "hello", "wamid.e_in5")
        channel = self._channel()
        before = len(channel.message_ids)
        self.account._process_webhook_event(
            "smb_message_echoes",
            self._echo_value(
                "32456998877",
                "",
                "wamid.e5",
                type="reaction",
                reaction={"message_id": "wamid.e_in5", "emoji": "👍"},
            ),
        )
        self.assertEqual(len(channel.message_ids), before)

    def test_echo_reply_context_links_parent(self):
        self._receive(self.account, "32456998877", "question", "wamid.e_in6")
        channel = self._channel()
        self.account._process_webhook_event(
            "smb_message_echoes",
            self._echo_value(
                "32456998877",
                "answer",
                "wamid.e6",
                context={"id": "wamid.e_in6"},
            ),
        )
        answer, question = channel.message_ids[0], channel.message_ids[1]
        self.assertEqual(answer.parent_id, question)
        self.assertEqual(answer.unimsg_message_ids.parent_id, question.unimsg_message_ids)
