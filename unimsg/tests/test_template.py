from unittest.mock import patch

from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestTemplate(UnimsgCommon):
    def test_defaults_and_platform(self):
        template = self._make_template(status="draft", template_uid=False)
        self.assertEqual(template.platform, "whatsapp")
        self.assertEqual(template.status, "draft")

    def test_submit_calls_create_template(self):
        template = self._make_template(status="draft", template_uid=False)
        calls = []

        def _create(api, payload):
            calls.append(payload)
            return {"id": "new_1", "status": "PENDING"}

        with patch.object(UnimsgApi, "create_template", _create):
            template.button_submit_template()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["name"], "test_template")
        self.assertEqual(template.status, "pending")
        self.assertEqual(template.template_uid, "new_1")

    def test_poll_pending_updates_status(self):
        template = self._make_template(status="pending")

        def _get(api, uid):
            return {
                "id": uid,
                "status": "APPROVED",
                "name": "test_template",
                "language": "en",
                "category": "UTILITY",
                "components": [{"type": "BODY", "text": "Hello World"}],
            }

        with patch.object(UnimsgApi, "get_template", _get):
            self.env["unimsg.template"]._cron_poll_pending()
        self.assertEqual(template.status, "approved")

    def test_variable_must_match_body(self):
        template = self._make_template(body="Hi {{1}} and {{2}}")
        self.assertEqual(
            len(template.variable_ids.filtered(lambda v: v.line_type == "body")), 2
        )
        with self.assertRaises(ValidationError):
            template.body = "Hi {{1}} and {{3}}"

    def test_degraded_text(self):
        template = self._make_template(body="Hello *bold* {{1}}")
        text = template._get_degraded_text()
        self.assertIn("Hello", text)
