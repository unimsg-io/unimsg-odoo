from datetime import datetime

from odoo.tests import tagged, users

from .common import UnimsgFullCase


class UnimsgComposerCase(UnimsgFullCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        model_id = cls.env["ir.model"]._get_id("unimsg.test.base")
        cls.test_base_records = cls.env["unimsg.test.base"].create(
            [
                {
                    "country_id": cls.env.ref("base.in").id,
                    "name": "Recipient-IN",
                    "phone": "+91 12345 67891",
                },
                {
                    "country_id": cls.env.ref("base.be").id,
                    "name": "Recipient-BE",
                    "phone": "0456001122",
                },
            ]
        )
        cls.template_basic, cls.template_dynamic, cls.template_dynamic_cplx = cls.env[
            "unimsg.template"
        ].create(
            [
                {
                    "body": "Hello World",
                    "model_id": model_id,
                    "name": "Test-basic",
                    "status": "approved",
                    "account_id": cls.account.id,
                },
                {
                    "body": "Hello {{1}}",
                    "model_id": model_id,
                    "name": "Test-dynamic",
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
                    ],
                    "account_id": cls.account.id,
                },
                {
                    "body": "Hello I am {{1}},\n"
                    "Here my mobile number: {{2}},\n"
                    "You are coming from {{3}}.\n"
                    "Welcome to {{4}} office",
                    "model_id": model_id,
                    "name": "Test-dynamic-complex",
                    "status": "approved",
                    "variable_ids": [
                        (5, 0, 0),
                        (
                            0,
                            0,
                            {
                                "name": "{{1}}",
                                "line_type": "body",
                                "field_type": "user_name",
                                "demo_value": "Jigar",
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": "{{2}}",
                                "line_type": "body",
                                "field_type": "user_mobile",
                                "demo_value": "+91 12345 12345",
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": "{{3}}",
                                "line_type": "body",
                                "field_type": "field",
                                "demo_value": "sample country",
                                "field_name": "country_id",
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": "{{4}}",
                                "line_type": "body",
                                "field_type": "free_text",
                                "demo_value": "Odoo In",
                            },
                        ),
                    ],
                    "account_id": cls.account.id,
                },
            ]
        )
        cls.env.flush_all()


@tagged("unimsg", "unimsg_composer", "post_install", "-at_install")
class UnimsgComposerRendering(UnimsgComposerCase):
    """Rendering of static / dynamic bodies and headers."""

    def test_assert_initial_data(self):
        self.assertEqual(self.company_admin.country_id, self.env.ref("base.us"))
        self.assertEqual(self.user_admin.country_id, self.env.ref("base.be"))

    @users("employee")
    def test_composer_tpl_base(self):
        template = self.template_basic.with_user(self.env.user)
        test_record = self.test_base_records[0]
        composer = self._instanciate_unimsg_composer_from_records(template, test_record)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        self.assertUnimsgMessageFromRecord(
            test_record, fields_values={"body": f"<p>{template.body}</p>"}
        )

    @users("employee")
    def test_composer_tpl_base_rendering(self):
        free_text = "Odoo In"
        template = self.template_dynamic_cplx.with_user(self.env.user)
        test_record = self.test_base_records[0]
        composer = self._instanciate_unimsg_composer_from_records(template, test_record)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        user = self.env.user
        self.assertUnimsgMessageFromRecord(
            test_record,
            fields_values={
                "body": f"<p>Hello I am {user.name},<br>Here my mobile number: "
                f"{user.mobile},<br>You are coming from "
                f"{test_record.country_id.name}.<br>Welcome to {free_text} office</p>",
            },
        )

    @users("employee")
    def test_composer_tpl_base_rendering_datetime(self):
        self.template_basic.write(
            {
                "body": "Hello, your dates are here {{1}}",
                "variable_ids": [
                    (5, 0, 0),
                    (
                        0,
                        0,
                        {
                            "name": "{{1}}",
                            "line_type": "body",
                            "field_type": "field",
                            "demo_value": "2023-11-15 19:00:00",
                            "field_name": "datetime",
                        },
                    ),
                ],
            }
        )
        test_template = self.template_basic.with_user(self.env.user)
        self.test_base_records[0].datetime = datetime(2024, 1, 19, 0, 0, 0)
        record_tz = self.env["unimsg.test.timezone"].create(
            {
                "country_id": self.env.ref("base.be").id,
                "name": "Recipient-IN",
                "phone": "+91 12345 67891",
                "datetime": datetime(2024, 1, 19, 0, 0, 0),
                "tz": "Europe/Brussels",
            }
        )
        base_model = self.env["ir.model"]._get_id("unimsg.test.base")
        tz_model = self.env["ir.model"]._get_id("unimsg.test.timezone")
        record_tz_false = record_tz.copy({"tz": False})
        record_datetime_false = record_tz.copy({"datetime": False})

        for test_record, user_tz, model_id, expected in [
            (
                self.test_base_records[0],
                "Asia/Kolkata",
                base_model,
                "Jan 19, 2024, 5:30:00 AM Asia/Kolkata",
            ),
            (
                self.test_base_records[0],
                False,
                base_model,
                "Jan 19, 2024, 12:00:00 AM UTC",
            ),
            (
                record_tz,
                "Asia/Kolkata",
                tz_model,
                "Jan 19, 2024, 1:00:00 AM Europe/Brussels",
            ),
            (record_tz, False, tz_model, "Jan 19, 2024, 1:00:00 AM Europe/Brussels"),
            (
                record_tz_false,
                "Asia/Kolkata",
                tz_model,
                "Jan 19, 2024, 5:30:00 AM Asia/Kolkata",
            ),
            (record_tz_false, False, tz_model, "Jan 19, 2024, 12:00:00 AM UTC"),
            (record_datetime_false, "Asia/Kolkata", tz_model, ""),
        ]:
            with self.subTest(record=test_record, user_tz=user_tz, model=model_id):
                self.env.user.tz = user_tz
                test_template.with_user(self.user_admin).model_id = model_id
                composer = self._instanciate_unimsg_composer_from_records(
                    test_template, test_record
                )
                with self.mockUnimsgGateway():
                    composer.action_send_unimsg_template()
                self.assertUnimsgMessageFromRecord(
                    test_record,
                    fields_values={
                        "body": f"<p>Hello, your dates are here {expected}</p>"
                    },
                )

    @users("employee")
    def test_composer_tpl_base_rendering_selection(self):
        self.template_basic.write(
            {
                "body": "Base model is here ({{1}}) and selection through m2o is "
                "here ({{2}})",
                "variable_ids": [
                    (5, 0, 0),
                    (
                        0,
                        0,
                        {
                            "name": "{{1}}",
                            "line_type": "body",
                            "field_type": "field",
                            "demo_value": "Selection Demo Value 1",
                            "field_name": "selection_field",
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": "{{2}}",
                            "line_type": "body",
                            "field_type": "field",
                            "demo_value": "Selection Demo Value 4",
                            "field_name": "selection_id.selection_field",
                        },
                    ),
                ],
            }
        )
        test_template = self.template_basic.with_user(self.env.user)
        selection = self.env["unimsg.test.selection"].create(
            {"selection_field": "selection_key_4"}
        )
        record = self.env["unimsg.test.base"].create(
            {
                "country_id": self.env.ref("base.be").id,
                "name": "Recipient-IN",
                "phone": "+91 12345 67891",
                "selection_id": selection.id,
            }
        )
        composer = self._instanciate_unimsg_composer_from_records(test_template, record)
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        self.assertUnimsgMessageFromRecord(
            record,
            fields_values={
                "body": "<p>Base model is here (Selection Value 1) and selection "
                "through m2o is here (Selection Value 4)</p>",
            },
        )

    @users("employee")
    def test_composer_tpl_header_attachments(self):
        doc_clone = self.document_attachment.copy({"name": "pdf_clone.pdf"})
        self.template_dynamic.write(
            {
                "header_attachment_ids": [(6, 0, self.document_attachment.ids)],
                "header_type": "document",
            }
        )
        test_record = self.test_base_records[0].with_env(self.env)
        composer = self._instanciate_unimsg_composer_from_records(
            self.template_dynamic, test_record
        )
        composer.attachment_id = doc_clone
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        self.assertUnimsgMessageFromRecord(
            test_record,
            attachment_values={"name": "pdf_clone.pdf"},
            fields_values={"body": f"<p>Hello {test_record.name}</p>"},
        )

    @users("employee")
    def test_composer_tpl_header_report_resend(self):
        """A report header is generated again on resend."""
        self.template_basic.write(
            {"header_type": "document", "report_id": self.test_report.id}
        )
        test_template = self.template_basic.with_user(self.env.user)
        test_record = self.test_base_records[0].with_env(self.env)
        composer = self._instanciate_unimsg_composer_from_records(
            test_template, test_record
        )
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        report_name = f"TestReport for {test_record.name}.html"
        message = self.assertUnimsgMessageFromRecord(
            test_record,
            attachment_values={"name": report_name},
            fields_values={"body": "<p>Hello World</p>"},
        )
        old_attachments = message.mail_message_id.attachment_ids

        self._receive_unimsg_status(
            self.account,
            message.msg_uid,
            "failed",
            errors=[{"code": 131000, "title": "Something went wrong"}],
        )
        self.assertEqual(message.sudo().state, "error")

        with self.mockUnimsgGateway():
            message.button_resend()
            self.env.ref("unimsg.ir_cron_send_unimsg_queue").sudo().with_user(
                self.env.ref("base.user_root")
            ).method_direct_trigger()
        self.assertEqual(len(self._sent), 1)
        self._assertUnimsgMessage(
            message.sudo(),
            status="sent",
            attachment_values={"name": report_name},
            fields_values={"body": "<p>Hello World</p>"},
        )
        self.assertFalse(old_attachments.exists())
        self.assertTrue(message.mail_message_id.attachment_ids)

    @users("employee")
    def test_composer_tpl_header_various(self):
        sample_text = "Header Free Text"
        record = self.test_base_records[0]
        base_variable_ids = [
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
            )
        ]

        def header_var(field_type):
            return [
                (5, 0),
                (
                    0,
                    0,
                    {
                        "name": "{{1}}",
                        "line_type": "header",
                        "field_type": field_type,
                        "demo_value": sample_text,
                    },
                ),
            ] + base_variable_ids

        att_common = {"res_model": record._name, "res_id": record.id}
        report_name = f"TestReport for {record.name}.html"
        report_raw = b"<div><p>External report for %s</p></div>" % record.name.encode()
        hello = f"<p>Hello {record.name}</p>"
        cases = [
            (
                "text",
                {"header_text": "Header World"},
                {},
                {"body": f"<p><b>Header World</b></p>{hello}"},
            ),
            (
                "text",
                {
                    "header_text": "Header {{1}}",
                    "variable_ids": header_var("free_text"),
                },
                {},
                {"body": f"<p><b>Header {sample_text}</b></p>{hello}"},
            ),
            (
                "text",
                {
                    "header_text": "Header {{1}}",
                    "variable_ids": header_var("user_name"),
                },
                {},
                {"body": f"<p><b>Header {self.env.user.name}</b></p>{hello}"},
            ),
            (
                "text",
                {
                    "header_text": "Header {{1}}",
                    "variable_ids": header_var("user_mobile"),
                },
                {},
                {"body": f"<p><b>Header {self.env.user.mobile}</b></p>{hello}"},
            ),
            (
                "image",
                {"header_attachment_ids": [(6, 0, self.image_attachment.ids)]},
                {
                    "name": self.image_attachment.name,
                    "datas": self.image_attachment.datas,
                    **att_common,
                },
                {},
            ),
            (
                "video",
                {"header_attachment_ids": [(6, 0, self.video_attachment.ids)]},
                {
                    "name": self.video_attachment.name,
                    "datas": self.video_attachment.datas,
                    **att_common,
                },
                {},
            ),
            (
                "document",
                {"header_attachment_ids": [(6, 0, self.document_attachment.ids)]},
                {
                    "name": self.document_attachment.name,
                    "datas": self.document_attachment.datas,
                    **att_common,
                },
                {},
            ),
            (
                "document",
                {"report_id": self.test_report.id},
                {"name": report_name, "raw": report_raw, **att_common},
                {},
            ),
            (
                "document",
                {
                    "header_attachment_ids": [(6, 0, self.document_attachment.ids)],
                    "report_id": self.test_report.id,
                },
                {"name": report_name, "raw": report_raw, **att_common},
                {},
            ),
            (
                "location",
                {
                    "variable_ids": [
                        (
                            0,
                            0,
                            {
                                "name": "name",
                                "line_type": "location",
                                "demo_value": "LocName",
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": "address",
                                "line_type": "location",
                                "demo_value": "Gandhinagar, Gujarat",
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": "latitude",
                                "line_type": "location",
                                "demo_value": "23.192985",
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": "longitude",
                                "line_type": "location",
                                "demo_value": "72.6366633",
                            },
                        ),
                    ]
                },
                {},
                {},
            ),
        ]
        for header_type, template_vals, exp_att, exp_fields in cases:
            with self.subTest(header_type=header_type, vals=list(template_vals)):
                self.template_dynamic.write(
                    {
                        "header_attachment_ids": [(5, 0, 0)],
                        "header_type": header_type,
                        "report_id": False,
                        **template_vals,
                    }
                )
                template = self.template_dynamic.with_user(self.env.user)
                composer = self._instanciate_unimsg_composer_from_records(
                    template, record
                )
                with self.mockUnimsgGateway():
                    composer.action_send_unimsg_template()
                self.assertUnimsgMessageFromRecord(
                    record,
                    attachment_values=exp_att,
                    fields_values={"body": hello, **exp_fields},
                )


@tagged("unimsg", "unimsg_composer", "post_install", "-at_install")
class UnimsgComposerSending(UnimsgComposerCase):
    def test_composer_send_duplicates(self):
        """Duplicates (same recipient, template and parameters) are cancelled."""
        self.template_dynamic.write(
            {
                "header_attachment_ids": [(6, 0, self.document_attachment.ids)],
                "header_type": "document",
            }
        )
        composer = self.env["unimsg.composer"].create(
            {
                "batch_mode": True,
                "res_ids": str(self.test_base_records.ids),
                "res_model": self.test_base_records._name,
                "template_id": self.template_basic.id,
            }
        )

        def setup_and_send(state):
            for idx, rec in enumerate(self.test_base_records):
                rec.phone = state["phones"][idx]
                rec.name = state["names"][idx]
            with self.mockUnimsgGateway():
                for template in state["templates"]:
                    composer.template_id = template
                    composer.action_send_unimsg_template()
                self._new_um_msg._send_message()

        static_template = self.template_basic
        dynamic_template = self.template_dynamic
        dynamic_template_copy = self.template_dynamic.copy(
            default={"status": "approved"}
        )
        report_template = self.template_dynamic.copy(
            default={
                "header_type": "document",
                "template_name": "test_report_template",
                "report_id": self.test_report.id,
                "status": "approved",
            }
        )
        diff_phone = ["+32499123456", "0485221100"]
        same_phone = ["+91 12345 67891", "911234567891"]
        diff_name = ["Some Name", "Some (Other) Name"]
        same_name = ["Same Name", "Same Name"]
        scenarios = [
            (
                {
                    "phones": diff_phone,
                    "names": diff_name,
                    "templates": [static_template],
                },
                ["sent", "sent"],
            ),
            (
                {
                    "phones": same_phone,
                    "names": diff_name,
                    "templates": [static_template],
                },
                ["sent", "cancel"],
            ),
            (
                {
                    "phones": same_phone,
                    "names": diff_name,
                    "templates": [dynamic_template],
                },
                ["sent", "sent"],
            ),
            (
                {
                    "phones": same_phone,
                    "names": same_name,
                    "templates": [dynamic_template],
                },
                ["sent", "cancel"],
            ),
        ]
        for state, statuses in scenarios:
            with self.subTest(state=state["phones"], names=state["names"]):
                setup_and_send(state)
                for rec, status in zip(self.test_base_records, statuses):
                    self.assertUnimsgMessageFromRecord(rec, status=status)

        # different templates are always considered different
        setup_and_send(
            {
                "phones": same_phone,
                "names": same_name,
                "templates": [dynamic_template, dynamic_template_copy],
            }
        )
        state_by_res_id = {
            res_id: messages.mapped("state")
            for res_id, messages in self._new_um_msg.grouped(
                lambda um: um.mail_message_id.res_id
            ).items()
        }
        self.assertListEqual(
            state_by_res_id[self.test_base_records[0].id], ["sent"] * 2
        )
        self.assertListEqual(
            state_by_res_id[self.test_base_records[1].id], ["cancel"] * 2
        )

        # same recipient and body but a report: never a duplicate
        composer.template_id = self.template_dynamic
        setup_and_send(
            {"phones": same_phone, "names": same_name, "templates": [report_template]}
        )
        self.assertUnimsgMessageFromRecord(self.test_base_records[0])
        self.assertUnimsgMessageFromRecord(self.test_base_records[1])
        mail_messages = self._new_um_msg.mail_message_id
        self.assertEqual(
            mail_messages[0].attachment_ids.checksum,
            mail_messages[1].attachment_ids.checksum,
        )
