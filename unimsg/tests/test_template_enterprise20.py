import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi

from .common import UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestTemplateEnterprise20(UnimsgCommon):
    def _template(self, **kwargs):
        kwargs.setdefault("use_default_recipient", True)
        kwargs.setdefault("phone_field", False)
        return self._make_template(**kwargs)

    def _attachment(self, **kwargs):
        vals = {"name": "h.png", "raw": b"\x89PNG", "mimetype": "image/png"}
        vals.update(kwargs)
        return self.env["ir.attachment"].create(vals)

    # ------------------------------------------------------------
    # RECIPIENT
    # ------------------------------------------------------------

    def test_default_recipient_has_no_phone_field(self):
        template = self._template()
        self.assertTrue(template.use_default_recipient)
        template.use_default_recipient = False
        template.use_default_recipient = True
        self.assertFalse(template.phone_field)

    def test_explicit_recipient_defaults_to_phone_only(self):
        template = self._template()
        template.use_default_recipient = False
        self.assertEqual(template.phone_field, "phone")
        template.use_default_recipient = True
        self.assertFalse(template.phone_field)
        template.use_default_recipient = False
        self.assertEqual(template.phone_field, "phone")

    def test_phone_field_not_checked_for_default_recipient(self):
        template = self._template()
        # not a safe field, but the recipient is the default one: no check
        template.with_user(self.user_admin_unimsg).write(
            {"phone_field": "email", "use_default_recipient": True}
        )
        with self.assertRaises((AccessError, ValidationError)):
            self.env["unimsg.template"].with_user(self.user_employee_unimsg).create(
                {
                    "name": "x",
                    "template_name": "x",
                    "account_id": self.account.id,
                    "body": "x",
                    "use_default_recipient": False,
                    "phone_field": "email",
                }
            )

    def test_safe_phone_fields(self):
        self.assertIn(
            "phone_sanitized.phone",
            self.env["res.partner"]._unimsg_get_safe_phone_fields(),
        )

    def _composer(self, template, partners, **ctx):
        return (
            self.env["unimsg.composer"]
            .with_context(
                active_model="res.partner",
                active_ids=partners.ids,
                active_id=partners[0].id,
                **ctx,
            )
            .create({"template_id": template.id})
        )

    def test_composer_default_recipient_batch(self):
        template = self._template()
        bad = self.env["res.partner"].create({"name": "No phone"})
        partners = self.test_partner | bad
        composer = self._composer(template, partners)
        self.assertTrue(composer.batch_mode)
        self.assertIn("32456998877", composer.phone)
        self.assertEqual(composer.invalid_phone_number_count, 1)
        messages = composer._create_unimsg_messages()
        self.assertEqual(len(messages), 2)
        good = messages.filtered(lambda m: m.state != "error")
        self.assertEqual(good.recipient, "+32 456 99 88 77")
        self.assertEqual(good.recipient_formatted, "32456998877")
        self.assertEqual(messages.filtered(lambda m: m.state == "error").failure_type,
                         "phone_invalid")

    def test_composer_default_recipient_single(self):
        template = self._template()
        composer = self._composer(template, self.test_partner)
        self.assertEqual(composer.phone, "+32 456 99 88 77")
        self.assertEqual(composer.invalid_phone_number_count, 0)

    def test_user_phone_variable(self):
        template = self._template(
            body="Hi {{1}}",
        )
        template.variable_ids.write({"field_type": "user_phone"})
        self.assertEqual(template.variable_ids.field_type, "user_phone")
        values = template.variable_ids._get_variables_value(self.test_partner)
        self.assertEqual(values["body-{{1}}"], self.env.user.phone or "")
        self.env.user.phone = False
        composer = self._composer(template, self.test_partner)
        with self.assertRaises(ValidationError):
            composer._create_unimsg_messages()

    def test_migration_is_idempotent_and_renames_user_mobile(self):
        path = Path(__file__).parent.parent / "migrations/20.0.1.3.0/pre-migration.py"
        spec = importlib.util.spec_from_file_location("unimsg_pre_130", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        template = self._template(body="Hi {{1}}")
        variable = template.variable_ids
        self.env.cr.execute(
            "UPDATE unimsg_template_variable SET field_type = 'user_mobile' "
            "WHERE id = %s",
            (variable.id,),
        )
        module.migrate(self.env.cr, "20.0.1.2.0")
        module.migrate(self.env.cr, "20.0.1.2.0")
        self.env.cr.execute(
            "SELECT field_type FROM unimsg_template_variable WHERE id = %s",
            (variable.id,),
        )
        self.assertEqual(self.env.cr.fetchone()[0], "user_phone")

    # ------------------------------------------------------------
    # HEADER ATTACHMENT
    # ------------------------------------------------------------

    def test_header_attachment_is_owned_by_the_template(self):
        attachment = self._attachment()
        template = self._template(header_type="image", header_attachment_id=attachment.id)
        self.assertEqual(template.header_attachment_id, attachment)
        self.assertEqual(attachment.res_model, "unimsg.template")
        self.assertEqual(attachment.res_id, template.id)

    def test_header_attachment_owned_elsewhere_is_copied(self):
        attachment = self._attachment(res_model="res.partner", res_id=self.test_partner.id)
        template = self._template(header_type="image", header_attachment_id=attachment.id)
        self.assertNotEqual(template.header_attachment_id, attachment)
        self.assertEqual(template.header_attachment_id.res_id, template.id)

    def test_copy_copies_the_attachment(self):
        attachment = self._attachment()
        template = self._template(header_type="image", header_attachment_id=attachment.id)
        copy = template.copy()
        self.assertTrue(copy.header_attachment_id)
        self.assertNotEqual(copy.header_attachment_id, attachment)
        self.assertEqual(copy.header_attachment_id.res_id, copy.id)

    def test_header_attachment_constraints(self):
        with self.assertRaises(ValidationError):
            self._template(header_type="image")
        with self.assertRaises(ValidationError):
            self._template(header_type="document")
        pdf = self._attachment(name="a.pdf", mimetype="application/pdf")
        with self.assertRaises(ValidationError):
            self._template(header_type="image", header_attachment_id=pdf.id)

    def test_header_attachment_reset_with_header_type(self):
        template = self._template(
            header_type="image", header_attachment_id=self._attachment().id
        )
        template.header_type = "none"
        self.assertFalse(template.header_attachment_id)

    def test_send_uses_header_attachment(self):
        template = self._template(
            header_type="image", header_attachment_id=self._attachment().id
        )
        # the channel cannot carry the header: no media upload in the test
        template.account_id.platform_id.template_media_header = False
        message = self.env["unimsg.message"].new({"free_text_json": {}})
        vals, attachment = template._get_send_template_vals(self.test_partner, message)
        self.assertEqual(attachment, template.header_attachment_id)

    def test_sync_creates_header_attachment(self):
        remote = {
            "id": "42",
            "name": "media_tpl",
            "language": "en",
            "status": "APPROVED",
            "category": "UTILITY",
            "components": [
                {"type": "HEADER", "format": "IMAGE", "example": {}},
                {"type": "BODY", "text": "Hello"},
            ],
        }
        vals = self.env["unimsg.template"]._create_template_from_response(
            remote, self.account
        )
        template = self.env["unimsg.template"].create(vals)
        self.assertEqual(template.header_type, "image")
        self.assertEqual(template.header_attachment_id.res_id, template.id)
        remote["components"][0] = {"type": "HEADER", "format": "TEXT", "text": "Hi"}
        template._update_template_from_response(remote)
        self.assertEqual(template.header_type, "text")
        self.assertFalse(template.header_attachment_id)

    # ------------------------------------------------------------
    # DISPLAY / WARNINGS / ORDER
    # ------------------------------------------------------------

    def test_display_name(self):
        template = self._template()
        self.assertEqual(template.display_name, "Test Template [Test WA]")
        template.status = "draft"
        self.assertEqual(template.display_name, "Test Template [Test WA] (Draft)")
        template.active = False
        self.assertEqual(template.display_name, "Test Template [Test WA] (Archived)")

    def test_order(self):
        self.assertEqual(
            self.env["unimsg.template"]._order, "sequence asc, write_date desc, id"
        )

    def test_report_reset_when_not_document(self):
        report = self.env["ir.actions.report"].search(
            [("model", "=", "res.partner")], limit=1
        )
        if not report:
            self.skipTest("no partner report")
        template = self._template(header_type="document", report_id=report.id)
        self.assertEqual(template.report_id, report)
        template.header_type = "text"
        self.assertFalse(template.report_id)

    def test_copy_unnamed(self):
        template = self._template()
        template.name = False
        self.assertEqual(template.copy().name, "Unnamed (copy)")

    def _url_button(self, url, **kwargs):
        vals = {"name": "Site", "button_type": "url", "website_url": url}
        vals.update(kwargs)
        return [(0, 0, vals)]

    def test_warning_message(self):
        template = self._template(button_ids=self._url_button("/shop"))
        self.assertIn("Button URL will be modified", template.warning_message)
        template.button_ids.website_url = "https://example.com/"
        self.assertFalse(template.warning_message)
        template.button_ids = [
            (0, 0, {"name": "Call", "button_type": "phone_number", "call_number": "abc"})
        ]
        self.assertIn("phone number", template.warning_message)

    def test_relative_url_is_rewritten_in_payload(self):
        template = self._template(button_ids=self._url_button("/shop"))
        data = template._get_url_button_data(template.button_ids)
        self.assertEqual(data["url"], template.get_base_url().rstrip("/") + "/shop")
        self.assertEqual(template.button_ids.website_url, "/shop")

    def test_button_name_length(self):
        with self.assertRaises(ValidationError):
            self._template(button_ids=[(0, 0, {"name": "x" * 26})])
        self._template(button_ids=[(0, 0, {"name": "x" * 25})])

    def test_button_url_onchange(self):
        Button = self.env["unimsg.template.button"]
        button = Button.new({"button_type": "url", "website_url": "example.com/a"})
        button._onchange_website_url()
        self.assertEqual(button.website_url, "https://example.com/a")
        button = Button.new({"button_type": "url", "website_url": "/a"})
        with patch.object(type(button), "get_base_url", lambda self: "https://odoo.test"):
            button._onchange_website_url()
        self.assertEqual(button.website_url, "https://odoo.test/a")
        button = Button.new({"button_type": "url", "website_url": "/a"})
        with patch.object(type(button), "get_base_url", lambda self: "http://localhost:8069"):
            button._onchange_website_url()
        self.assertEqual(button.website_url, "/a")

    def test_no_body_variable_components(self):
        template = self._template()
        self.assertIsNone(template._get_body_component(None, {}))
        self.assertEqual(template._get_button_components(None, {}), [])

    def test_demo_values(self):
        template = self._template(body="Hi {{2}} and {{1}}", header_type="text",
                                  header_text="Hello {{1}}")
        template.variable_ids.filtered(
            lambda v: v.line_type == "body" and v.name == "{{1}}"
        ).demo_value = "one"
        template.variable_ids.filtered(
            lambda v: v.line_type == "body" and v.name == "{{2}}"
        ).demo_value = "two"
        template.variable_ids.filtered(
            lambda v: v.line_type == "header"
        ).demo_value = "head"
        self.assertEqual(
            template.get_template_demo_values(),
            {"header_text_1": "head", "free_text_1": "one", "free_text_2": "two"},
        )

    def test_composer_no_template_error(self):
        composer = self.env["unimsg.composer"]
        with self.assertRaises(ValidationError):
            composer.with_user(self.user_employee_unimsg)._raise_no_template_error(
                "res.currency"
            )

    # ------------------------------------------------------------
    # NAMED VARIABLES
    # ------------------------------------------------------------

    def _named(self, **kwargs):
        vals = {
            "variable_type": "named",
            "body": "Hi {{customer}}, order {{order_ref}} for {{customer}}",
        }
        vals.update(kwargs)
        return self._template(**vals)

    def test_named_variables_created(self):
        template = self._named()
        names = sorted(template.variable_ids.mapped("name"))
        self.assertEqual(names, ["{{customer}}", "{{order_ref}}"])

    def test_named_variable_format_validation(self):
        with self.assertRaises(ValidationError):
            self._named(body="Hi {{Customer Name}}")
        with self.assertRaises(ValidationError):
            self._template(body="Hi {{customer}}")  # positional template

    def test_named_header(self):
        template = self._named(header_type="text", header_text="Dear {{user_name}}")
        header = template.variable_ids.filtered(lambda v: v.line_type == "header")
        self.assertEqual(header.name, "{{user_name}}")
        with self.assertRaises(ValidationError):
            self._named(
                header_type="text",
                header_text="Dear {{1}}",
                template_name="bad_header",
            )

    def test_named_submit_payload(self):
        template = self._named(header_type="text", header_text="Dear {{user_name}}")
        payload = template._build_submit_payload()
        self.assertEqual(payload["parameter_format"], "named")
        by_type = {c["type"]: c for c in payload["components"]}
        self.assertEqual(
            [p["param_name"] for p in by_type["BODY"]["example"]["body_text_named_params"]],
            ["customer", "order_ref"],
        )
        self.assertEqual(
            by_type["HEADER"]["example"]["header_text_named_params"][0]["param_name"],
            "user_name",
        )
        positional = self._template(body="Hi {{1}}", template_name="pos")
        self.assertNotIn("parameter_format", positional._build_submit_payload())

    def test_named_send_components(self):
        template = self._named(header_type="text", header_text="Dear {{user_name}}")
        message = self.env["unimsg.message"].new(
            {"free_text_json": {"free_text_1": "Ann", "free_text_2": "SO1"}}
        )
        vals, _att = template._get_send_template_vals(self.test_partner, message)
        components = {c["type"]: c for c in vals["components"]}
        self.assertEqual(
            components["body"]["parameters"],
            [
                {"type": "text", "text": "Ann", "parameter_name": "customer"},
                {"type": "text", "text": "SO1", "parameter_name": "order_ref"},
            ],
        )
        self.assertEqual(
            components["header"]["parameters"][0]["parameter_name"], "user_name"
        )

    def test_named_composer_free_text_order(self):
        template = self._named(body="{{b_var}} then {{a_var}}")
        composer = self._composer(template, self.test_partner)
        composer.write({"free_text_1": "FIRST", "free_text_2": "SECOND"})
        html = composer._get_html_preview_unimsg(self.test_partner)
        self.assertIn("FIRST then SECOND", html)
        self.assertEqual(
            template.get_template_demo_values().keys(), {"free_text_1", "free_text_2"}
        )

    def test_named_sync_parsing(self):
        remote = {
            "id": "7",
            "name": "named_tpl",
            "language": "en",
            "status": "APPROVED",
            "category": "UTILITY",
            "components": [
                {
                    "type": "HEADER",
                    "format": "TEXT",
                    "text": "Hi {{first}}",
                    "example": {
                        "header_text_named_params": [
                            {"param_name": "first", "example": "Ann"}
                        ]
                    },
                },
                {
                    "type": "BODY",
                    "text": "Order {{ref}}",
                    "example": {
                        "body_text_named_params": [
                            {"param_name": "ref", "example": "S01"}
                        ]
                    },
                },
            ],
        }
        vals = self.env["unimsg.template"]._create_template_from_response(
            remote, self.account
        )
        template = self.env["unimsg.template"].create(vals)
        self.assertEqual(template.variable_type, "named")
        self.assertEqual(
            sorted(template.variable_ids.mapped("name")), ["{{first}}", "{{ref}}"]
        )

    def test_named_submit_goes_through_api(self):
        template = self._named(status="draft", template_uid=False)
        sent = []

        def _create(api, payload):
            sent.append(payload)
            return {"id": "n1", "status": "PENDING"}

        with patch.object(UnimsgApi, "create_template", _create):
            template.button_submit_template()
        self.assertEqual(sent[0]["parameter_format"], "named")
        json.dumps(sent[0])
        self.assertEqual(template.status, "pending")
