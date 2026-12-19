from urllib.parse import urlsplit

from odoo.tests import HttpCase, tagged

from .common import MockIncomingUnimsg, UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestWebhookUrl(UnimsgCommon, MockIncomingUnimsg, HttpCase):
    """Every account has its own callback URL."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # two accounts of the same business account: only the URL
        # (and the secret) tell them apart
        cls.twin = cls.env["unimsg.account"].create(
            {
                "name": "Twin",
                "platform": "whatsapp",
                "app_uid": "1009",
                "app_secret": "twin-secret" * 3,
                "account_uid": cls.account.account_uid,
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": "3009",
                "token": "tok_twin",
                "notify_user_ids": [(6, 0, cls.user_admin_unimsg.ids)],
            }
        )

    def _path(self, account):
        return urlsplit(account.callback_url).path

    def _post(self, account, secret=None, path=None):
        value = self._text_value("32456000009", "hello", "wamid.url1")
        return self._post_webhook(
            account, "messages", value, secret=secret, path=path or self._path(account)
        )

    def test_each_account_has_its_own_url(self):
        urls = {
            a.callback_url for a in self.account + self.account_telegram + self.twin
        }
        self.assertEqual(len(urls), 3)
        for account in self.account + self.twin:
            self.assertTrue(
                account.callback_url.endswith(
                    f"/unimsg/webhook/{account._webhook_key()}"
                )
            )

    def test_key_is_not_guessable(self):
        key = self.account._webhook_key()
        self.assertRegex(key, rf"^{self.account.id}-[0-9a-f]{{16}}$")
        self.assertFalse(
            self.env["unimsg.account"]._find_by_webhook_key(f"{self.account.id}-0000")
        )
        self.assertFalse(self.env["unimsg.account"]._find_by_webhook_key("abc"))
        self.assertEqual(
            self.env["unimsg.account"]._find_by_webhook_key(key), self.account
        )

    def test_event_goes_to_the_url_account(self):
        res = self._post(self.twin, secret=self.twin.app_secret)
        self.assertEqual(res.status_code, 200)
        event = self.env["unimsg.webhook.event"].search([], order="id desc", limit=1)
        self.assertEqual(event.account_id, self.twin)

    def test_other_accounts_secret_is_refused_on_this_url(self):
        # same WABA/phone, but the signature of the *other* account
        res = self._post(self.twin, secret=self.account.app_secret)
        self.assertEqual(res.status_code, 403)

    def test_wrong_key_forbidden(self):
        res = self._post(self.account, path="/unimsg/webhook/1-deadbeefdeadbeef")
        self.assertEqual(res.status_code, 403)

    def test_shared_url_still_works(self):
        res = self._post(self.account, path="/unimsg/webhook")
        self.assertEqual(res.status_code, 200)

    def test_handshake_is_per_account(self):
        base = self._path(self.account)
        ok = f"{base}?hub.mode=subscribe&hub.challenge=xyz&hub.verify_token="
        self.assertEqual(
            self.url_open(ok + self.account.webhook_verify_token).text, "xyz"
        )
        # the token of another account does not open this account's URL
        res = self.url_open(ok + self.twin.webhook_verify_token)
        self.assertEqual(res.status_code, 403)

    def test_registration_sends_the_account_url(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "web.base.url", "https://odoo.example.com"
        )
        sent = {}

        def _register(api, callback_url, verify_token, fields):
            sent["url"] = callback_url
            return {"success": True}

        from unittest.mock import patch

        from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi

        with patch.object(UnimsgApi, "register_webhook", _register):
            self.twin.button_register_webhook()
        self.assertEqual(sent["url"], self.twin.callback_url)
        self.assertIn(self.twin._webhook_key(), sent["url"])

    def test_register_refuses_a_non_https_callback(self):
        from odoo.exceptions import UserError

        self.env["ir.config_parameter"].sudo().set_param(
            "web.base.url", "http://localhost:8069"
        )
        with self.assertRaisesRegex(UserError, "HTTPS"):
            self.twin.button_register_webhook()
