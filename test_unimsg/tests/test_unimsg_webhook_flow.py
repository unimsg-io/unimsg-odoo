from odoo.addons.mail.tests.common import mail_new_test_user
from odoo.tests import HttpCase, tagged, users

from .common import UnimsgFullCase


class UnimsgWebhookCase(UnimsgFullCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for index in (1, 2, 3):
            user = mail_new_test_user(
                cls.env, groups="base.group_user", login=f"user_salesperson_{index}"
            )
            setattr(cls, f"user_salesperson_{index}", user)
        cls.user_salesperson = cls.user_salesperson_1

    def _reset_channels(self):
        self.env.cr.flush()  # bus notifications still refer to the channels
        self.env["discuss.channel"].search([("channel_type", "=", "unimsg")]).unlink()


@tagged("unimsg", "unimsg_webhook", "post_install", "-at_install")
class TestUnimsgWebhookFlow(UnimsgWebhookCase):
    @users("unimsg_admin")
    def test_blocklist_message(self):
        """Receiving 'stop' blacklists the number; any other message reverts it."""
        test_record = self.test_base_record_nopartner.with_env(self.env)
        template = self.unimsg_template.with_env(self.env)

        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account,
                "How can I remove my number from your listing?",
                "32499123456",
            )
        channel = self.assertUnimsgDiscussChannel(
            "32499123456", um_message_fields_values={"state": "received"}
        ).with_env(self.env)

        with self.mockUnimsgGateway():
            channel.message_post(
                body="Hello, you can just send 'stop' to this number.",
                message_type="unimsg_message",
            )
        self.assertUnimsgDiscussChannel(
            "32499123456",
            msg_count=2,
            um_msg_count=2,
            um_message_fields_values={"state": "sent"},
        )

        with self.mockUnimsgGateway():
            self._receive_unimsg_message(self.account, "Stop", "32499123456")
        self.assertUnimsgDiscussChannel(
            "32499123456",
            msg_count=3,
            um_msg_count=3,
            um_message_fields_values={"state": "received"},
        )
        blacklist = (
            self.env["phone.blacklist"]
            .sudo()
            .with_context(active_test=False)
            .search([("number", "=", "+32499123456"), ("active", "=", True)])
        )
        self.assertTrue(blacklist)

        # a regular message is not sent
        with self.mockUnimsgGateway():
            not_sent = channel.message_post(
                body="Hello, Did it work?", message_type="unimsg_message"
            )
        self.assertEqual(self._sent, [])
        self.assertUnimsgMessage(
            "error",
            fields_values={
                "failure_type": "blacklisted",
                "mail_message_id": not_sent,
                "recipient": "+32499123456",
            },
        )

        # a template is not sent either
        composer = self._instanciate_unimsg_composer_from_records(template, test_record)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        self.assertUnimsgMessage(
            "error",
            fields_values={"failure_type": "blacklisted", "recipient": "+32499123456"},
        )

        # opting in again lifts the blacklist
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account,
                "Hello, I would like to receive messages again.",
                "32499123456",
            )
        blacklist = (
            self.env["phone.blacklist"]
            .sudo()
            .with_context(active_test=False)
            .search([("number", "=", "+32499123456")])
        )
        self.assertEqual(len(blacklist), 1)
        self.assertFalse(blacklist.active)

        with self.mockUnimsgGateway():
            sent = channel.message_post(
                body="Welcome back!", message_type="unimsg_message"
            )
        self.assertUnimsgMessage(
            "sent",
            fields_values={
                "failure_type": False,
                "mail_message_id": sent,
                "recipient": "+32499123456",
            },
        )

    @users("unimsg_admin")
    def test_conversation_match(self):
        """Answers are linked to the existing active channel, also after a template."""
        test_record = self.test_base_record_nopartner.with_env(self.env)
        template = self.unimsg_template.with_env(self.env)

        with self.mockUnimsgGateway():
            self._receive_unimsg_message(self.account, "Hey there", "32499123456")
        channel = self.assertUnimsgDiscussChannel("32499123456")

        with self.mockUnimsgGateway():
            operator_message = channel.with_env(self.env).message_post(
                body="Hello, feel free to ask any questions you may have!",
                message_type="unimsg_message",
            )
        self.assertEqual(len(channel.message_ids), 2)
        self.assertUnimsgMessage(
            "sent", fields_values={"mail_message_id": operator_message}
        )

        composer = self._instanciate_unimsg_composer_from_records(template, test_record)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account, "Hello, why are you sending me this?", "32499123456"
            )
        same_channel = self.assertUnimsgDiscussChannel(
            "32499123456",
            channel_domain=[("id", "=", channel.id)],
            msg_count=4,
            um_msg_count=3,
        )
        with self.mockUnimsgGateway():
            same_channel.with_env(self.env).message_post(
                body="Hello, sorry it was a mistake.", message_type="unimsg_message"
            )
        self.assertEqual(len(same_channel.message_ids), 5)

    @users("admin")
    def test_conversation_match_multi_user(self):
        """Templates sent by one user share a channel; another user gets a new one."""
        record_1 = self.test_base_record_nopartner.with_env(self.env)
        record_2 = self.env["unimsg.test.nothread"].create(
            {"name": "Test Record 2", "phone": "+32 499 12 34 56"}
        )
        template_1 = self.unimsg_template.with_env(self.env)
        template_2 = template_1.copy(
            {
                "model_id": self.env["ir.model"]._get_id("unimsg.test.nothread"),
                "name": "No Responsible Template",
                "status": "approved",
                "template_name": "no_responsible_template",
            }
        )
        channel = self.simulate_conversation(
            template_1, record_1, "32499123456", exp_msg_count=2, exp_um_msg_count=1
        )
        first_channel_msg = self._last_inbound_msg

        # another model, same sender: same channel
        self.simulate_conversation(
            template_2,
            record_2,
            "32499123456",
            exp_channel_domain=[("id", "=", channel.id)],
            exp_msg_count=4,
            exp_um_msg_count=2,
        )
        # a reply to a message of the first channel stays in that channel
        self.simulate_conversation(
            False,
            record_1,
            "32499123456",
            exp_channel_domain=[("id", "=", channel.id)],
            exp_msg_count=5,
            exp_um_msg_count=3,
            receive_message_values={"context": {"id": first_channel_msg.msg_uid}},
        )
        # another user sends a template: new channel
        new_channel = self.simulate_conversation(
            template_1,
            record_1,
            "32499123456",
            template_with_user=self.user_salesperson_2,
            exp_channel_domain=[("id", "!=", channel.id)],
            exp_msg_count=2,
            exp_um_msg_count=1,
        )
        # a reply to a message of the first channel still goes there
        self.simulate_conversation(
            False,
            record_1,
            "32499123456",
            exp_channel_domain=[("id", "=", channel.id)],
            exp_msg_count=7,
            exp_um_msg_count=4,
            receive_message_values={"context": {"id": first_channel_msg.msg_uid}},
        )
        # the first user sends again: yet another channel
        self.simulate_conversation(
            template_1,
            record_1,
            "32499123456",
            exp_channel_domain=[("id", "not in", [channel.id, new_channel.id])],
            exp_msg_count=2,
            exp_um_msg_count=1,
        )

    @users("unimsg_admin")
    def test_conversation_match_multi_account(self):
        """The same number on two accounts gives two channels."""
        test_record = self.test_base_record_nopartner.with_env(self.env)
        composer = self._instanciate_unimsg_composer_from_records(
            self.unimsg_template.with_env(self.env), test_record
        )
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account, "Hello,can you help me?", "32499123456"
            )
        channel_1 = self.assertUnimsgDiscussChannel(
            "32499123456", account=self.account, msg_count=2
        )
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account_2, "Hello,can you help me?", "32499123456"
            )
        channel_2 = self.assertUnimsgDiscussChannel(
            "32499123456", account=self.account_2, msg_count=1
        )
        self.assertNotEqual(channel_1, channel_2)
        self.assertEqual(len(channel_1.message_ids), 2)

    def test_receive_no_document(self):
        """A message with no document creates a standalone channel and a partner."""
        existing_partners = self.env["res.partner"].search([])
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account, "Hello, I have a question please.", "32499123456"
            )
        channel = self.assertUnimsgDiscussChannel(
            "32499123456",
            um_mail_message_values={"body": "<p>Hello, I have a question please.</p>"},
        )
        new_partner = self.env["res.partner"].search(
            [("id", "not in", existing_partners.ids)]
        )
        self.assertEqual(len(new_partner), 1)
        self.assertEqual(
            channel.channel_partner_ids,
            self.user_unimsg_admin.partner_id + new_partner,
        )
        self.assertEqual(new_partner.phone, "+32499123456")
        self.assertEqual(new_partner.name, "+32499123456")

    def test_responsible_with_template(self):
        """Who is notified when a customer answers a template."""
        model_id = self.env["ir.model"]._get_id
        template = self.unimsg_template.copy(
            {
                "model_id": model_id("unimsg.test.responsible"),
                "name": "Responsible Template",
                "template_name": "responsible_template",
                "status": "approved",
            }
        )
        template_no_record = template.copy(
            {
                "model_id": model_id("unimsg.test.nothread"),
                "name": "No Responsible Template",
                "template_name": "no_responsible_template",
                "status": "approved",
            }
        )
        record = self.env["unimsg.test.responsible"].create(
            {"name": "Test Record", "phone": "+32 497 99 99 99"}
        )
        record_no_responsible = self.env["unimsg.test.nothread"].create(
            {"name": "Test Record No Responsible", "phone": "+32 497 11 11 11"}
        )
        s1, s2, s3 = (
            self.user_salesperson_1,
            self.user_salesperson_2,
            self.user_salesperson_3,
        )

        # superuser sends, nothing to find a responsible: account fallback
        with self.subTest(case="account fallback, no record helper"):
            self._test_responsible_with_template(
                record_no_responsible,
                "+32497111111",
                self.user_unimsg_admin,
                template_no_record,
            )
        self._reset_channels()
        with self.subTest(case="account fallback"):
            self._test_responsible_with_template(
                record, "+32497999999", self.user_unimsg_admin, template
            )
        self._reset_channels()

        record.with_user(s1).write({"name": "Edited name"})
        with self.subTest(case="write_uid fallback"):
            self._test_responsible_with_template(record, "+32497999999", s1, template)
        self._reset_channels()
        with self.subTest(case="author"):
            self._test_responsible_with_template(
                record, "+32497999999", s2, template, context_user=s2
            )
        self._reset_channels()

        record.write({"user_id": s3.id})
        with self.subTest(case="user_id"):
            self._test_responsible_with_template(record, "+32497999999", s3, template)
        self._reset_channels()
        with self.subTest(case="user_id + author"):
            self._test_responsible_with_template(
                record, "+32497999999", s2 | s3, template, context_user=s2
            )
        self._reset_channels()
        record.user_id = False
        record.write({"user_ids": (s1 | s3).ids})
        with self.subTest(case="user_ids + author"):
            self._test_responsible_with_template(
                record, "+32497999999", s1 | s2 | s3, template, context_user=s2
            )

    def _test_responsible_with_template(
        self, record, exp_name, expected_responsible, template, context_user=False
    ):
        customer_number = record.phone.lstrip("+").replace(" ", "")
        with self.mockUnimsgGateway():
            composer = self._instanciate_unimsg_composer_from_records(
                template, record, with_user=context_user
            )
            composer._send_unimsg_template()
            self._receive_unimsg_message(
                self.account, "Hello, I have already paid this.", customer_number
            )
        channel = self.env["discuss.channel"].search(
            [("unimsg_identifier", "=", customer_number)]
        )
        self.assertTrue(channel)
        self.assertEqual(len(channel.message_ids), 2)
        context_message, customer_message = channel.message_ids.sorted("id")
        model_name = self.env["ir.model"]._get(record._name).display_name
        self.assertIn(f"Related {model_name}:", context_message.body)
        self.assertIn(record.name, context_message.body)
        self.assertIn(f"/odoo/{record._name}/{record.id}", context_message.body)
        self.assertEqual(
            customer_message.body, "<p>Hello, I have already paid this.</p>"
        )
        for user in expected_responsible:
            self.assertIn(user.partner_id, channel.channel_partner_ids)
        customer = channel.channel_partner_ids - expected_responsible.partner_id
        self.assertEqual(len(customer), 1)
        self.assertEqual(customer.name, exp_name)


@tagged("unimsg", "unimsg_webhook", "post_install", "-at_install")
class TestUnimsgWebhookHttp(UnimsgWebhookCase, HttpCase):
    def test_conversation_match_multi_account_same_waba(self):
        """Accounts of one WABA: the HMAC is checked against the right account.

        Both accounts have the same ``account_uid`` but their own phone id and
        app secret; a callback signed with the secret of one must be processed
        for that one only.
        """
        account_3 = self.env["unimsg.account"].create(
            {
                "name": "Test WA 3",
                "platform": "whatsapp",
                "app_uid": self.account.app_uid,
                "app_secret": "third-s3cr3t" * 3,
                "account_uid": self.account.account_uid,
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": "9876543210",
                "token": "tok_test_3",
                "notify_user_ids": [(6, 0, self.user_unimsg_admin.ids)],
            }
        )
        accounts = self.env["unimsg.account"].search(
            [("account_uid", "=", self.account.account_uid)]
        )
        self.assertEqual(accounts, self.account | account_3)

        self._receive_unimsg_message(
            self.account, "Message for Account 1", "32499123456", use_http=True
        )
        channel_1 = self.assertUnimsgDiscussChannel("32499123456", account=self.account)
        self._receive_unimsg_message(
            account_3, "Message for Account 3", "32499123456", use_http=True
        )
        channel_3 = self.assertUnimsgDiscussChannel("32499123456", account=account_3)
        self.assertNotEqual(channel_1, channel_3)

        # signed with the secret of account 1 but addressed to account 3
        value = self._text_value("32499123456", "forged", "wamid.forged1")
        res = self._post_webhook(
            account_3, "messages", value, secret=self.account.app_secret
        )
        self.assertEqual(res.status_code, 403)
        self.assertFalse(
            self.env["unimsg.webhook.event"]
            .search([("body_hash", "!=", False)])
            .filtered(lambda e: "forged" in str(e.payload))
        )

        # no phone id in the callback: the secret still selects the account
        value = self._text_value("32499123457", "no phone id", "wamid.nophone1")
        value["metadata"] = {}
        res = self._post_webhook(account_3, "messages", value)
        self.assertEqual(res.status_code, 200)
        self.env["unimsg.webhook.event"]._cron_process()
        self.assertUnimsgDiscussChannel("32499123457", account=account_3)
        self.assertFalse(
            self.env["discuss.channel"].search(
                [
                    ("unimsg_identifier", "=", "32499123457"),
                    ("unimsg_account_id", "=", self.account.id),
                ]
            )
        )
