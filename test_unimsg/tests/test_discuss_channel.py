from markupsafe import escape

from odoo.addons.mail.tests.common import mail_new_test_user
from odoo.tests import tagged, users

from .common import UnimsgFullCase


@tagged("unimsg", "unimsg_message", "post_install", "-at_install")
class TestDiscussChannel(UnimsgFullCase):
    def test_channel_info_link(self):
        """Information posted in a channel when a template is sent again.

        Flow: a template is sent, the customer replies, then a template is
        sent by either the responsible (member of the channel) or somebody else.
        """
        template = self.unimsg_template.with_user(self.env.user)
        test_record = self.test_base_record_nopartner.with_env(self.env)
        url = f"{test_record.get_base_url()}/odoo/{test_record._name}/{test_record.id}"
        link = f'<a target="_blank" href="{url}">{escape(test_record.display_name)}</a>'

        for reply_user, expected_body, error_msg in [
            (
                self.user_unimsg_admin,
                "<p>Hello World</p>",
                "Should contain the HTML body of the template sent",
            ),
            (
                self.user_employee,
                f"<p>A new template was sent on {link}.<br>"
                "Future replies will be transferred to a new chat.</p>",
                "Should contain channel switch message with related document link",
            ),
        ]:
            with self.subTest(reply_user=reply_user.login):
                composer = self._instanciate_unimsg_composer_from_records(
                    template, test_record
                )
                with self.mockUnimsgGateway():
                    composer.action_send_unimsg_template()
                with self.mockUnimsgGateway():
                    self._receive_unimsg_message(self.account, "Hello", "32499123456")
                composer = self._instanciate_unimsg_composer_from_records(
                    template, test_record, reply_user
                )
                with self.mockUnimsgGateway():
                    composer.action_send_unimsg_template()

                channel = self.assertUnimsgDiscussChannel(
                    "32499123456", msg_count=3, um_msg_count=1
                )
                second_info, answer, first_info = channel.message_ids
                self.assertEqual(second_info.body, expected_body, error_msg)
                self.assertEqual(answer.body, "<p>Hello</p>")
                self.assertEqual(
                    first_info.body,
                    f"<p>Related Unimsg Base Test: {link}</p>",
                    "Should link the record the template was sent from",
                )
                channel.sudo().unlink()

    @users("unimsg_admin")
    def test_channel_info_link_noname(self):
        """A model without name field uses its ``_rec_name`` in the logged info."""
        record = self.env["unimsg.test.nothread.noname"].create(
            {
                "country_id": self.env.ref("base.be").id,
                "customer_id": self.test_partner.id,
            }
        )
        template = self.unimsg_template.with_user(self.env.user)
        template.write(
            {"model_id": self.env["ir.model"]._get_id("unimsg.test.nothread.noname")}
        )
        composer = self._instanciate_unimsg_composer_from_records(template, record)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(self.account, "Hello", "32485221100")

        channel = self.assertUnimsgDiscussChannel(
            "32485221100", msg_count=2, um_msg_count=1
        )
        answer, first_info = channel.message_ids
        self.assertEqual(answer.body, "<p>Hello</p>")
        self.assertEqual(
            first_info.body,
            "<p>Related Unimsg NoThread / NoResponsible /NoName: "
            f'<a target="_blank" href="{record.get_base_url()}/odoo/{record._name}/'
            f'{record.id}">{escape(record.customer_id.name)}</a></p>',
        )

    @users("unimsg_admin")
    def test_channel_validity_date(self):
        """The validity date of a channel only moves with the customer's messages."""
        self.account.sudo().window_policy = "enforce"
        template = self.unimsg_template.with_user(self.env.user)
        test_record = self.test_base_record_nopartner.with_env(self.env)
        composer = self._instanciate_unimsg_composer_from_records(template, test_record)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(self.account, "Hello", "32499123456")

        channel = self.env["discuss.channel"].search(
            [("unimsg_identifier", "=", "32499123456")]
        )
        self.assertTrue(channel.unimsg_channel_valid_until)
        first_valid_date = channel.unimsg_channel_valid_until

        composer = self._instanciate_unimsg_composer_from_records(template, test_record)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        self.assertEqual(first_valid_date, channel.unimsg_channel_valid_until)

    def test_message_reaction(self):
        """Inbound reactions replace each other; outbound ones are sent once."""
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(self.account, "test", "32499123456")
        channel = self.assertUnimsgDiscussChannel("32499123456", msg_count=1)
        partner = self.env.user.partner_id
        guest = self.env["mail.guest"]
        message = channel.message_ids[0]
        msg_uid = message.unimsg_message_ids[0].msg_uid

        for emoji in ("😊", "👍"):
            with self.mockUnimsgGateway():
                self._receive_unimsg_message(
                    self.account,
                    "",
                    "32499123456",
                    message_type="reaction",
                    content_values={"message_id": msg_uid, "emoji": emoji},
                )
        reaction = message.reaction_ids
        self.assertEqual(len(reaction), 1, "One reaction should be present.")
        self.assertEqual(reaction.content, "👍")
        self.assertEqual(reaction.partner_id, channel.unimsg_partner_id)

        with self.mockUnimsgGateway():
            message._message_reaction("🚀", "add", partner, guest)
            self.assertSetEqual(
                set(message.reaction_ids.mapped("content")), {"🚀", "👍"}
            )
            message._message_reaction("🔥", "add", partner, guest)
            self.assertSetEqual(
                set(message.reaction_ids.mapped("content")), {"🔥", "👍"}
            )
            # same emoji again: no new API call
            message._message_reaction("🔥", "add", partner, guest)
        self.assertEqual(len(self._sent), 2, "One API call per distinct emoji")
        self.assertEqual(self._sent[-1]["type"], "reaction")
        self.assertEqual(self._sent[-1]["vals"]["emoji"], "🔥")
        self.assertEqual(self._sent[-1]["vals"]["message_id"], msg_uid)


@tagged("unimsg", "unimsg_message", "post_install", "-at_install")
class TestDiscussChannelMultiUsers(UnimsgFullCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_employee_2 = mail_new_test_user(
            cls.env,
            company_id=cls.company_admin.id,
            country_id=cls.env.ref("base.us").id,
            groups="base.group_user,mail.group_mail_template_editor",
            login="employee_2",
            name="Arthur Employee",
            notification_type="inbox",
            signature="--\nArthur",
        )
        cls.account.write(
            {
                "notify_user_ids": [
                    (4, cls.user_employee.id),
                    (4, cls.user_employee_2.id),
                ]
            }
        )
        cls.test_partner_us = cls.env["res.partner"].create(
            {
                "country_id": cls.env.ref("base.be").id,
                "email": "unimsg.customer@test.example.com",
                "mobile": "+1 804-555-0268",
                "name": "Unimsg Customer",
                "phone": "+1 804-555-0268",
            }
        )
        cls.test_base_us_record_partner = cls.env["unimsg.test.base"].create(
            {
                "country_id": cls.env.ref("base.be").id,
                "customer_id": cls.test_partner_us.id,
                "name": "Test <b>With partner</b>",
            }
        )

    def test_receiving_unformatted_number(self):
        """Formatted and unformatted senders are routed to the same channel."""
        self.send_template(
            self.unimsg_template,
            self.test_base_us_record_partner,
            with_user=self.user_employee,
        )
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(self.account, "Hello", "+1 804-555-0268")
        channel_1 = self.assertUnimsgDiscussChannel(
            "18045550268", msg_count=2, um_msg_count=1
        )
        members = channel_1.channel_member_ids.mapped("partner_id")
        self.assertEqual(len(members), 2)
        self.assertNotIn(self.user_unimsg_admin.partner_id, members)
        self.assertIn(self.user_employee.partner_id, members)
        self.assertNotIn(self.user_employee_2.partner_id, members)
        self.assertIn(self.test_partner_us, members)

        with self.mockUnimsgGateway():
            self._receive_unimsg_message(self.account, "Hello again", "18045550268")
        channel_2 = self.assertUnimsgDiscussChannel(
            "18045550268", msg_count=3, um_msg_count=2
        )
        self.assertEqual(channel_1, channel_2)
