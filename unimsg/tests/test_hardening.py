import json

from odoo.addons.mail.tools.discuss import Store
from odoo.addons.unimsg.tools.error_codes import classify
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from .common import MockIncomingUnimsg, UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestHardening(UnimsgCommon, MockIncomingUnimsg):
    def test_graph_url_has_no_default(self):
        """A new account makes the admin type the Graph host of its App."""
        defaults = self.env["unimsg.account"].default_get(["graph_base_url"])
        self.assertFalse(defaults.get("graph_base_url"))

    def test_unimsg_admin_can_retry_webhook_events(self):
        """M1: the Retry button writes the event, the ACL must allow it."""
        event = self.env["unimsg.webhook.event"].create(
            {
                "account_id": self.account.id,
                "body_hash": "retry-acl",
                "field": "messages",
                "payload": {},
                "state": "error",
            }
        )
        event.with_user(self.user_admin_unimsg).action_retry()
        self.assertEqual(event.state, "new")

    def test_employee_cannot_retry_webhook_events(self):
        event = self.env["unimsg.webhook.event"].create(
            {
                "account_id": self.account.id,
                "body_hash": "retry-acl2",
                "field": "messages",
                "payload": {},
                "state": "error",
            }
        )
        with self.assertRaises(AccessError):
            event.with_user(self.user_employee_unimsg).action_retry()

    # ------------------------------------------------------------
    # TEMPLATE STATES UNIMSG OR META MAY SEND
    # ------------------------------------------------------------

    def test_unknown_template_status_is_ignored(self):
        """M7: a state this module does not model must not break the webhook."""
        template = self._make_template(status="pending")
        Template = self.env["unimsg.template"]
        for event in ("EXPLODED", "", None):
            self.assertFalse(
                Template._process_webhook(
                    "message_template_status_update",
                    {"message_template_id": "tpl_1", "event": event},
                )
            )
            self.assertEqual(template.status, "pending")

    def test_meta_flagged_and_reinstated_keep_the_template_usable(self):
        template = self._make_template(status="pending")
        for event in ("FLAGGED", "REINSTATED"):
            template.status = "pending"
            self.env["unimsg.template"]._process_webhook(
                "message_template_status_update",
                {"message_template_id": "tpl_1", "event": event},
            )
            self.assertEqual(template.status, "approved")

    def test_unknown_category_and_quality_are_ignored(self):
        template = self._make_template(template_type="utility")
        Template = self.env["unimsg.template"]
        Template._process_webhook(
            "template_category_update",
            {"message_template_id": "tpl_1", "new_category": "MYSTERY"},
        )
        self.assertEqual(template.template_type, "utility")
        Template._process_webhook(
            "message_template_quality_update",
            {"message_template_id": "tpl_1", "new_quality_score": "PURPLE"},
        )
        self.assertEqual(template.quality, "none")

    def test_poll_applies_a_known_status_and_skips_an_unknown_one(self):
        template = self._make_template(status="pending")
        template._apply_remote_status({"status": "WHATEVER"})
        self.assertEqual(template.status, "pending")
        template._apply_remote_status({"status": "APPROVED", "category": "UTILITY"})
        self.assertEqual(
            (template.status, template.template_type), ("approved", "utility")
        )

    def test_remote_template_with_unknown_values_can_be_imported(self):
        vals = self.env["unimsg.template"]._get_template_vals_from_response(
            {
                "id": "x1",
                "name": "imported",
                "language": "en",
                "status": "NEW_STATE",
                "category": "NEW_CATEGORY",
                "quality_score": {"score": "PURPLE"},
                "components": [],
            },
            self.account,
        )
        self.assertEqual(vals["status"], "pending")
        self.assertEqual(vals["template_type"], "marketing")
        self.assertEqual(vals["quality"], "none")

    # ------------------------------------------------------------
    # OPT-OUT LEARNED FROM UNIMSG
    # ------------------------------------------------------------

    def test_131050_is_a_blacklist_event(self):
        outcome = classify(131050)
        self.assertEqual(outcome.failure_type, "blacklisted")
        self.assertEqual(outcome.state, "error")

    # ------------------------------------------------------------
    # HEADER WARNING
    # ------------------------------------------------------------

    def test_header_warning_when_the_channel_cannot_carry_media(self):
        attachment = self.env["ir.attachment"].create(
            {"name": "h.png", "raw": b"\x89PNG", "mimetype": "image/png"}
        )
        template = self._make_template(
            header_type="image", header_attachment_id=attachment.id
        )
        self.assertFalse(template.header_warning)
        template.account_id.platform_id.template_media_header = False
        template.invalidate_recordset(["header_warning"])
        self.assertIn("separate message", template.header_warning)

    def test_header_warning_when_the_file_is_too_big_for_the_channel(self):
        attachment = self.env["ir.attachment"].create(
            {"name": "h.png", "raw": b"x" * (2 * 1024 * 1024), "mimetype": "image/png"}
        )
        template = self._make_template(
            header_type="image", header_attachment_id=attachment.id
        )
        platform = template.account_id.platform_id
        self.assertFalse(template.header_warning)
        platform.max_file_mb = 1
        template.invalidate_recordset(["header_warning"])
        self.assertIn("larger than", template.header_warning)

    # ------------------------------------------------------------
    # USER SETTING
    # ------------------------------------------------------------

    def test_auto_open_chat_window_setting(self):
        user = self.user_employee_unimsg
        self.assertTrue(user.with_user(user).unimsg_auto_open_chat_window)
        user.with_user(user).write({"unimsg_auto_open_chat_window": False})
        settings = self.env["res.users.settings"]._find_or_create_for_user(user)
        self.assertFalse(settings.unimsg_auto_open_chat_window)
        self.assertFalse(
            Store()
            .add(settings, "_store_settings_fields")
            ._build_result()["res.users.settings"][0]["unimsg_auto_open_chat_window"]
        )
        user.invalidate_recordset()
        self.assertFalse(user.with_user(user).unimsg_auto_open_chat_window)


@tagged("unimsg", "post_install", "-at_install")
class TestWebhookEntries(UnimsgCommon, MockIncomingUnimsg, HttpCase):
    def test_every_entry_of_a_body_is_stored(self):
        """M3: the change index restarts in each entry, the hash must not."""
        values = [
            self._text_value("32456998877", "first", "wamid.entry1"),
            self._text_value("32456998877", "second", "wamid.entry2"),
        ]
        body = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": self.account.account_uid,
                    "changes": [
                        {
                            "field": "messages",
                            "value": dict(
                                value,
                                metadata={
                                    "phone_number_id": self.account.phone_uid,
                                    "display_phone_number": "1",
                                },
                            ),
                        }
                    ],
                }
                for value in values
            ],
        }
        raw = json.dumps(body).encode()
        res = self.url_open(
            "/unimsg/webhook",
            data=raw,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": self._sign(self.account.sudo().app_secret, raw),
            },
        )
        self.assertEqual(res.status_code, 200)
        events = self.env["unimsg.webhook.event"].search(
            [("account_id", "=", self.account.id)]
        )
        self.assertEqual(len(events), 2)
        # a retry of the same body is still recognised as a duplicate
        self.url_open(
            "/unimsg/webhook",
            data=raw,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": self._sign(self.account.sudo().app_secret, raw),
            },
        )
        self.assertEqual(
            self.env["unimsg.webhook.event"].search_count(
                [("account_id", "=", self.account.id)]
            ),
            2,
        )
