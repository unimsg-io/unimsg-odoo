from itertools import product
from unittest.mock import patch

from odoo.addons.base.models.ir_cron import ir_cron as IrCronModel
from odoo.addons.mail.tests.common import mail_new_test_user
from odoo.tests import tagged, users

from .common import UnimsgFullCase


@tagged("unimsg", "unimsg_message", "post_install", "-at_install")
class TestUnimsgMessage(UnimsgFullCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.public_user = mail_new_test_user(
            cls.env,
            login="public_test",
            groups="base.group_public",
            company_id=cls.company_admin.id,
            name="Public User",
        )
        cls.countries = (
            [cls.env.ref("base.be")] * 4
            + [cls.env.ref("base.in"), cls.env.ref("base.ca"), cls.env.ref("base.us")]
            + [cls.env.ref("base.br")] * 2
            + [cls.env.ref("base.ci")] * 2
            + [cls.env.ref("base.mx")] * 3
        )
        cls.mobile_numbers = [
            "0456001122",
            "32456001133",
            "+32456001144",
            "+32456001155",
            "+91 1325 537171",
            "+1-613-555-0177",  # canada, same phone code as US
            "+1-202-555-0124",  # us
            "11 6123 4560",
            "+55 11 6123 4561",
            "0708151718",
            "+225 0708151719",
            "5585460749",
            "15585440749",
            "+52 15585440659",
        ]
        cls.test_base_records = cls.env["unimsg.test.base"].create(
            [
                {
                    "country_id": country.id,
                    "name": f"Recipient-{country.code}-{phone}",
                    "phone": phone,
                }
                for country, phone in zip(cls.countries, cls.mobile_numbers)
            ]
        )
        # WhatsApp formatting: country code + national number, no '+'
        cls.mobile_numbers_formatted_wa = [
            "32456001122",
            "32456001133",
            "32456001144",
            "32456001155",
            "911325537171",
            "16135550177",
            "12025550124",
            "5511961234560",
            "5511961234561",
            "2250708151718",
            "2250708151719",
            "525585460749",
            "525585440749",
            "525585440659",
        ]
        cls.mobile_numbers_formatted = [
            "+" + number for number in cls.mobile_numbers_formatted_wa
        ]
        cls.test_template = cls.env["unimsg.template"].create(
            {
                "body": "Hello World",
                "model_id": cls.env["ir.model"]._get_id("unimsg.test.base"),
                "name": "Test-basic",
                "status": "approved",
                "account_id": cls.account.id,
            }
        )

    def test_assert_initial_values(self):
        self.assertEqual(self.test_partner.country_id, self.env.ref("base.be"))
        self.assertEqual(self.test_partner.mobile, "0485001122")
        self.assertEqual(self.test_partner.phone, "0485221100")
        self.assertEqual(self.company_admin.country_id, self.env.ref("base.us"))
        self.assertEqual(self.user_admin.country_id, self.env.ref("base.be"))
        self.assertEqual(self.account.notify_user_ids, self.user_unimsg_admin)
        self.assertEqual(self.account_2.notify_user_ids, self.user_unimsg_admin)

    def test_blacklist_enforcement_cross_country(self):
        """Blacklisting works when the company country differs from the number's."""
        self.company_admin.write({"country_id": self.env.ref("base.de").id})
        self.user_unimsg_admin.write({"country_id": False})
        partner = self.env["res.partner"].create(
            {"name": "Test Partner", "country_id": False, "mobile": "+32456001122"}
        )
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(self.account, "STOP", "32456001122")
        entries = (
            self.env["phone.blacklist"].sudo().search([("number", "=", "+32456001122")])
        )
        self.assertTrue(entries, "Blacklist entry should be created")

        composer = self._instanciate_unimsg_composer_from_records(
            self._make_template(), partner, with_user=self.user_unimsg_admin
        )
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        self.assertUnimsgMessageFromRecord(
            partner, status="error", fields_values={"failure_type": "blacklisted"}
        )

    @users("employee")
    def test_message_values_from_composer(self):
        test_records = self.test_base_records.with_env(self.env)
        template = self.test_template.with_env(self.env)
        partner_ids = (
            self.env["unimsg.account"].search([], limit=1).notify_user_ids.partner_id
        )
        composer = self._instanciate_unimsg_composer_from_records(
            template, test_records
        )
        # a batch is queued: the cron has not sent it yet
        with self.mockUnimsgGateway(flush=False):
            composer.action_send_unimsg_template()
        for record, number, number_formatted in zip(
            test_records, self.mobile_numbers, self.mobile_numbers_formatted_wa
        ):
            with self.subTest(record=record, number=number):
                self.assertUnimsgMessageFromRecord(
                    record,
                    status="outgoing",
                    fields_values={
                        "recipient": number,
                        "recipient_formatted": number_formatted,
                        "template_id": template,
                        "account_id": self.account,
                    },
                    mail_message_values={
                        "message_type": "unimsg_message",
                        "partner_ids": partner_ids,
                        "record_name": False,
                        "subtype_id": self.env.ref("mail.mt_note"),
                    },
                )

    def test_message_values_from_receive_new_number(self):
        for number_wa, number_plus, country in zip(
            self.mobile_numbers_formatted_wa,
            self.mobile_numbers_formatted,
            self.countries,
        ):
            with self.subTest(number=number_wa):
                with self.mockUnimsgGateway():
                    self._receive_unimsg_message(
                        self.account, f"Hello from {number_wa}", number_wa
                    )
                new_partner = self._new_partners
                self.assertUnimsgDiscussChannel(
                    number_wa,
                    new_partner_values={
                        "country_id": country,
                        "mobile": number_plus,
                        "name": number_plus,
                    },
                    channel_values={
                        "channel_type": "unimsg",
                        "name": number_plus,
                        "unimsg_account_id": self.account,
                        "unimsg_identifier": number_wa,
                        "unimsg_partner_id": new_partner,
                    },
                    um_message_fields_values={
                        "message_type": "inbound",
                        "recipient": number_plus,
                        "recipient_formatted": number_wa,
                        "state": "received",
                        "template_id": self.env["unimsg.template"],
                        "account_id": self.account,
                    },
                    um_mail_message_values={
                        "message_type": "unimsg_message",
                        "model": "discuss.channel",
                        "partner_ids": self.env["res.partner"],
                        "record_name": number_plus,
                        "subtype_id": self.env.ref("mail.mt_comment"),
                    },
                )

    def test_message_values_from_receive_partner(self):
        be, us = self.env.ref("base.be").id, self.env.ref("base.us").id
        incoming_numbers = ["32485221100", "+32485221100"]
        for (mobile, country_id), incoming in product(
            [
                ("0485221100", be),
                ("+32485221100", be),
                ("32485221100", be),
                ("+32 485 221 100", be),
                ("0485221100", us),  # wrong configuration
            ],
            incoming_numbers,
        ):
            with self.subTest(mobile=mobile, country_id=country_id, incoming=incoming):
                self.test_partner.write(
                    {"country_id": country_id, "mobile": mobile, "phone": False}
                )
                with self.mockUnimsgGateway():
                    self._receive_unimsg_message(
                        self.account, f"Hello from {incoming}", incoming
                    )
                    self.assertFalse(
                        self._new_partners,
                        "Should find partner even when format differs",
                    )
                    channel = self.assertUnimsgDiscussChannel(
                        "32485221100",
                        channel_values={
                            "unimsg_identifier": "32485221100",
                            "unimsg_partner_id": self.test_partner,
                        },
                        um_message_fields_values={
                            "recipient": "+32485221100",
                            "recipient_formatted": "32485221100",
                        },
                    )
                    channel.unlink()

    def test_message_values_from_forwarded_message(self):
        """A forwarded message (context without id) lands in the active channel."""
        template = self.unimsg_template.with_user(self.env.user)
        for records in (self.test_base_record_nopartner, self.test_base_records):
            composer = self._instanciate_unimsg_composer_from_records(template, records)
            with self.mockUnimsgGateway():
                composer.action_send_unimsg_template()
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account,
                "Hello",
                "32499123456",
                additional_message_values={"context": {"forwarded": True}},
            )
        self.assertUnimsgDiscussChannel(
            "32499123456",
            msg_count=2,
            um_msg_count=1,
            um_message_fields_values={"state": "received"},
        )

    def test_receive_attachment(self):
        """Inbound media are downloaded and attached to the posted message."""
        self._media_store = {"image_doc_id": self.image_attachment.raw}
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account,
                "Hello",
                "32499123456",
                message_type="image",
                content_values={
                    "mime_type": self.image_attachment.mimetype,
                    "sha256": "",
                    "id": "image_doc_id",
                },
            )
        self.assertUnimsgDiscussChannel(
            "32499123456",
            msg_count=1,
            um_msg_count=1,
            um_message_fields_values={"state": "received"},
        )
        message = self._new_msgs.filtered(lambda m: m.model == "discuss.channel")
        self.assertEqual(len(message.attachment_ids), 1)
        self.assertEqual(message.attachment_ids.raw, self.image_attachment.raw)

        # voice note
        self._media_store["audio_doc_id"] = self.audio_attachment.raw
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account,
                "Hello",
                "32499123456",
                message_type="audio",
                content_values={
                    "filename": "audio.ogg",
                    "id": "audio_doc_id",
                    "mime_type": self.audio_attachment.mimetype,
                    "sha256": "",
                    "voice": True,
                },
            )
        self.assertUnimsgDiscussChannel(
            "32499123456",
            msg_count=2,
            um_msg_count=2,
            um_message_fields_values={"state": "received"},
        )
        self.assertEqual(len(self._new_msgs), 1)
        attachment = self._new_msgs.attachment_ids
        self.assertEqual(len(attachment), 1)
        self.assertEqual(attachment.raw, self.audio_attachment.raw)
        self.assertEqual(attachment.name, "audio.ogg")
        self.assertTrue(attachment.voice_ids)

    def test_opt_out_keyword_persian(self):
        """Persian opt-out keywords blacklist the sender."""
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(self.account, "لغو", "32456001122")
        entries = (
            self.env["phone.blacklist"].sudo().search([("number", "=", "+32456001122")])
        )
        self.assertTrue(entries.active)

    @users("public_test")
    def test_send_as_public_user(self):
        """Messages created by a public user are still sent by the cron."""
        test_record = self.test_base_records[0].with_user(self.env.user)
        test_record.invalidate_recordset()
        original_trigger = IrCronModel._trigger
        send_cron = self.env.ref("unimsg.ir_cron_send_unimsg_queue")

        def patched_cron_trigger(cron, at=None):
            if at is None and cron == send_cron:
                self.test_base_records.invalidate_recordset()
                cron.with_user(self.env.ref("base.user_root")).sudo(
                    False
                ).method_direct_trigger()
                return
            return original_trigger(cron, at=at)

        self.unimsg_template.write(
            {
                "body": "Hi {{1}}, this is {{2}}",
                "status": "approved",
                "variable_ids": [
                    (5, 0, 0),
                    (
                        0,
                        0,
                        {
                            "name": "{{1}}",
                            "line_type": "body",
                            "field_type": "field",
                            "demo_value": "Customer",
                            "field_name": "name",
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": "{{2}}",
                            "line_type": "body",
                            "field_type": "user_name",
                            "demo_value": "Author",
                        },
                    ),
                ],
            }
        )
        with self.mockUnimsgGateway(), patch(
            "odoo.addons.base.models.ir_cron.ir_cron._trigger", patched_cron_trigger
        ):
            self.env["unimsg.composer"].sudo().create(
                {
                    "template_id": self.unimsg_template.id,
                    "res_model": test_record._name,
                    "res_ids": str([test_record.id]),
                }
            )._send_unimsg_template(force_send_by_cron=True)
        self.assertUnimsgMessageFromRecord(
            test_record,
            mail_message_values={
                "body": "<p>Hi Recipient-BE-0456001122, this is Public User</p>"
            },
            status="sent",
        )
