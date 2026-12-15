import json

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from .common import MockIncomingUnimsg, UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestSecurity(UnimsgCommon):
    def test_secrets_not_readable_by_employee(self):
        account = self.account.with_user(self.user_employee_unimsg)
        self.assertEqual(account.name, "Test WA")
        for fname in ("token", "app_secret"):
            with self.subTest(fname=fname), self.assertRaises(AccessError):
                account.read([fname])

    def test_employee_cannot_write_account(self):
        with self.assertRaises(AccessError):
            self.account.with_user(self.user_employee_unimsg).name = "nope"

    def test_admin_can_manage_templates(self):
        template = self._make_template().with_user(self.user_admin_unimsg)
        template.name = "Renamed"
        self.assertEqual(template.name, "Renamed")

    def test_employee_cannot_create_template(self):
        with self.assertRaises(AccessError):
            self.env["unimsg.template"].with_user(self.user_employee_unimsg).create(
                {
                    "name": "x",
                    "model_id": self.env["ir.model"]._get_id("res.partner"),
                    "body": "x",
                }
            )

    def test_template_allowed_users(self):
        template = self._make_template(
            allowed_user_ids=[(6, 0, self.user_admin_unimsg.ids)]
        )
        visible = self.env["unimsg.template"].with_user(self.user_employee_unimsg)
        self.assertNotIn(template, visible.search([]))
        template.allowed_user_ids = False
        self.assertIn(template, visible.search([]))


@tagged("unimsg", "post_install", "-at_install")
class TestWebhookSignature(UnimsgCommon, MockIncomingUnimsg, HttpCase):
    def _post(self, **kwargs):
        value = self._text_value("32456000001", "hi", "wamid.sig1")
        return self._post_webhook(self.account, "messages", value, **kwargs)

    def test_valid_signature_is_stored_not_processed(self):
        self.authenticate(None, None)
        before = self.env["unimsg.webhook.event"].search_count([])
        res = self._post()
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.env["unimsg.webhook.event"].search_count([]), before + 1)
        self.assertFalse(
            self.env["unimsg.message"].search([("msg_uid", "=", "wamid.sig1")])
        )

    def test_wrong_secret_forbidden(self):
        res = self._post(secret="wrong" * 6)
        self.assertEqual(res.status_code, 403)

    def test_truncated_signature_forbidden(self):
        res = self._post(signature="sha256=abc")
        self.assertEqual(res.status_code, 403)

    def test_missing_signature_forbidden(self):
        res = self.url_open(
            "/unimsg/webhook",
            data=json.dumps({"entry": []}).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertIn(res.status_code, (200, 403))
        value = self._text_value("1", "x", "wamid.sig2")
        raw = json.dumps(self._envelope(self.account, "messages", value)).encode()
        res = self.url_open(
            "/unimsg/webhook",
            data=raw,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(res.status_code, 403)

    def test_previous_secret_accepted(self):
        old = self.account.app_secret
        self.account.write(
            {
                "app_secret": "newsecret" * 4,
                "app_secret_previous": old,
                "app_secret_previous_at": self.env.cr.now(),
            }
        )
        self.assertEqual(self._post(secret=old).status_code, 200)
        self.assertEqual(self._post(secret="neither" * 5).status_code, 403)

    def test_invalid_json(self):
        res = self.url_open(
            "/unimsg/webhook",
            data=b"not json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(res.status_code, 400)

    def test_unknown_account_forbidden(self):
        value = self._text_value("1", "x", "wamid.sig3")
        envelope = self._envelope(self.account, "messages", value)
        envelope["entry"][0]["id"] = "999999"
        raw = json.dumps(envelope).encode()
        res = self.url_open(
            "/unimsg/webhook",
            data=raw,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": self._sign(self.account.app_secret, raw),
            },
        )
        self.assertEqual(res.status_code, 403)

    def test_verify_handshake(self):
        url = (
            "/unimsg/webhook?hub.mode=subscribe&hub.challenge=abc"
            f"&hub.verify_token={self.account.webhook_verify_token}"
        )
        res = self.url_open(url)
        self.assertEqual((res.status_code, res.text), (200, "abc"))
        res = self.url_open(
            "/unimsg/webhook?hub.mode=subscribe&hub.challenge=abc&hub.verify_token=no"
        )
        self.assertEqual(res.status_code, 403)

    def test_duplicate_body_single_event(self):
        before = self.env["unimsg.webhook.event"].search_count([])
        self._post()
        self._post()
        self.assertEqual(self.env["unimsg.webhook.event"].search_count([]), before + 1)
