import hashlib
import hmac
import json
from contextlib import contextmanager
from unittest.mock import patch

from odoo.addons.mail.tests.common import MailCommon
from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi


class MockUnimsgGateway:
    """Patch the transport (``UnimsgApi``) so nothing leaves the process."""

    @contextmanager
    def mockUnimsgGateway(self, responses=None, flush=True):
        """Fake ``send_message`` and run the send cron when the block ends.

        Sending is asynchronous (``unimsg.message._send`` only queues), so what
        the block queued is delivered, through the fake, when it exits, unless
        ``flush`` is False (to assert that something stays queued).

        Args:
            flush: run the send cron when the block ends.
            responses: optional list consumed one per call; an
                ``UnimsgError`` instance is raised, a dict is returned.
        """
        queue = list(responses or [])
        self._sent = []

        def _send_message(api, to, message_type, send_vals, **kwargs):
            self._sent.append(
                {
                    "account": api.account,
                    "to": to,
                    "type": message_type,
                    "vals": send_vals,
                    **kwargs,
                }
            )
            if queue:
                item = queue.pop(0)
                if isinstance(item, Exception):
                    raise item
                return item
            uid = f"test_um_{len(self._sent)}"
            while self.env["unimsg.message"].search_count([("msg_uid", "=", uid)]):
                uid += "x"  # blocks of one test share the database
            return {
                "msg_uid": uid,
                "wa_id": to,
                "degraded": False,
                "degraded_note": "",
            }

        with patch.object(UnimsgApi, "send_message", _send_message), patch.object(
            UnimsgApi, "mark_read", lambda *a, **k: True
        ):
            yield
            # messages are only queued by what the test did: the cron sends them
            if flush:
                self.env["unimsg.message"].sudo()._send_cron()


class MockIncomingUnimsg:
    """Build and sign callback envelopes."""

    @staticmethod
    def _sign(secret, raw):
        digest = hmac.new(secret.encode(), msg=raw, digestmod=hashlib.sha256)
        return "sha256=" + digest.hexdigest()

    @staticmethod
    def _envelope(account, field, value):
        value = dict(value)
        value.setdefault(
            "metadata",
            {"phone_number_id": account.phone_uid, "display_phone_number": "1"},
        )
        return {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": account.account_uid,
                    "changes": [{"field": field, "value": value}],
                }
            ],
        }

    def _text_value(self, sender, body, msg_uid, name="Sender"):
        return {
            "contacts": [{"profile": {"name": name}, "wa_id": sender}],
            "messages": [
                {
                    "from": sender,
                    "id": msg_uid,
                    "timestamp": "1700000000",
                    "type": "text",
                    "text": {"body": body},
                }
            ],
        }

    def _echo_value(self, recipient, body, msg_uid, **extra):
        """An ``smb_message_echoes`` value: the business wrote to ``recipient``."""
        return {
            "message_echoes": [
                {
                    "from": "1",
                    "to": recipient,
                    "id": msg_uid,
                    "timestamp": "1700000000",
                    "type": "text",
                    "text": {"body": body},
                    **extra,
                }
            ],
        }

    def _post_webhook(
        self, account, field, value, secret=None, signature=None, path=None
    ):
        raw = json.dumps(self._envelope(account, field, value)).encode()
        sig = signature or self._sign(secret or account.sudo().app_secret, raw)
        return self.url_open(
            path or "/unimsg/webhook",
            data=raw,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )


class UnimsgCommon(MailCommon, MockUnimsgGateway):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_admin = cls.env.ref("unimsg.group_unimsg_admin")
        cls.user_unimsg_admin = cls._create_new_user_with_groups = None
        cls.user_admin_unimsg = cls.env["res.users"].create(
            {
                "name": "Unimsg Admin",
                "login": "unimsg_admin",
                "email": "unimsg.admin@test.example.com",
                "group_ids": [
                    (6, 0, [cls.env.ref("base.group_user").id, cls.group_admin.id])
                ],
            }
        )
        cls.user_employee_unimsg = cls.env["res.users"].create(
            {
                "name": "Unimsg Employee",
                "login": "unimsg_employee",
                "email": "unimsg.employee@test.example.com",
                "group_ids": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )
        cls.account = cls.env["unimsg.account"].create(
            {
                "name": "Test WA",
                "platform": "whatsapp",
                "app_uid": "1001",
                "app_secret": "s3cr3t" * 5,
                "account_uid": "2001",
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": "3001",
                "token": "tok_test",
                "notify_user_ids": [(6, 0, cls.user_admin_unimsg.ids)],
            }
        )
        cls.account_telegram = cls.env["unimsg.account"].create(
            {
                "name": "Test TG",
                "platform": "telegram",
                "app_uid": "1002",
                "app_secret": "tgsecret" * 4,
                "account_uid": "2002",
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": "3002",
                "token": "tok_tg",
                "notify_user_ids": [(6, 0, cls.user_admin_unimsg.ids)],
            }
        )
        cls.test_partner = cls.env["res.partner"].create(
            {
                "name": "Test Customer",
                "phone": "+32 456 99 88 77",
                "country_id": cls.env.ref("base.be").id,
            }
        )

    def _make_template(self, **kwargs):
        vals = {
            "name": "Test Template",
            "template_name": "test_template",
            "account_id": self.account.id,
            "model_id": self.env["ir.model"]._get_id("res.partner"),
            "use_default_recipient": False,
            "phone_field": "phone",
            "body": "Hello World",
            "status": "approved",
            "template_uid": "tpl_1",
        }
        vals.update(kwargs)
        return self.env["unimsg.template"].create(vals)
