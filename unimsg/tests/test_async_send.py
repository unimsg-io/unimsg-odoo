from unittest.mock import patch

from odoo.addons.mail.tools.discuss import Store
from odoo.addons.unimsg.models import unimsg_message
from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi
from odoo.tests import tagged

from .common import MockIncomingUnimsg, UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestAsyncSend(UnimsgCommon, MockIncomingUnimsg):
    """Whatever queues a message returns at once: unimsg is called by the cron."""

    def _composer(self, template, partner=None):
        partner = partner or self.test_partner
        return (
            self.env["unimsg.composer"]
            .with_context(active_model="res.partner", active_ids=partner.ids)
            .create(
                {
                    "res_model": "res.partner",
                    "res_ids": f"[{partner.id}]",
                    "template_id": template.id,
                }
            )
        )

    def _trigger_count(self):
        cron = self.env.ref("unimsg.ir_cron_send_unimsg_queue")
        return self.env["ir.cron.trigger"].search_count([("cron_id", "=", cron.id)])

    def _no_network(self):
        def _forbidden(*args, **kwargs):
            raise AssertionError("unimsg was called while queueing")

        return patch.object(UnimsgApi, "send_message", _forbidden)

    def test_composer_only_queues(self):
        template = self._make_template()
        before = self._trigger_count()
        with self._no_network():
            self._composer(template).action_send_unimsg_template()
        message = self.env["unimsg.message"].search([("template_id", "=", template.id)])
        self.assertEqual(message.state, "outgoing")
        self.assertGreater(self._trigger_count(), before, "the cron must be woken")

    def test_agent_reply_only_queues(self):
        self.account._process_webhook_event(
            "messages", self._text_value("32456998877", "hi", "wamid.async1")
        )
        channel = self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", self.account.id)]
        )
        with self._no_network():
            channel.with_user(self.user_admin_unimsg).message_post(
                body="we reply", message_type="unimsg_message"
            )
        outbound = self.env["unimsg.message"].search(
            [("account_id", "=", self.account.id), ("message_type", "=", "outbound")]
        )
        self.assertEqual(outbound.state, "outgoing")
        with self.mockUnimsgGateway():
            pass  # leaving the block runs the cron
        self.assertEqual(outbound.state, "sent")

    def test_automation_action_only_queues(self):
        template = self._make_template(template_type="utility")
        action = self.env["ir.actions.server"].create(
            {
                "name": "send",
                "model_id": template.model_id.id,
                "state": "unimsg",
                "unimsg_template_id": template.id,
            }
        )
        with self._no_network():
            action.with_context(
                active_model="res.partner", active_ids=self.test_partner.ids
            ).run()
        message = self.env["unimsg.message"].search([("template_id", "=", template.id)])
        self.assertEqual(message.state, "outgoing")

    def test_one_failing_message_does_not_block_the_queue(self):
        template = self._make_template()
        other = self.env["res.partner"].create(
            {
                "name": "Other",
                "phone": "+32 456 11 22 33",
                "country_id": self.env.ref("base.be").id,
            }
        )
        self._composer(template, self.test_partner).action_send_unimsg_template()
        self._composer(template, other).action_send_unimsg_template()
        broken, healthy = self.env["unimsg.message"].search(
            [("template_id", "=", template.id)], order="id"
        )
        real = type(broken)._build_payload

        def _build_payload(message, sent_keys):
            if message == broken:
                raise KeyError("not a unimsg error")
            return real(message, sent_keys)

        with patch.object(type(broken), "_build_payload", _build_payload):
            with self.mockUnimsgGateway():
                pass
        self.assertEqual(broken.state, "error")
        self.assertEqual(broken.failure_type, "unknown")
        self.assertIn("not a unimsg error", broken.failure_reason)
        self.assertEqual(healthy.state, "sent")

    def test_cron_stops_after_its_time_budget(self):
        template = self._make_template()
        self._composer(template).action_send_unimsg_template()
        before = self._trigger_count()
        with self.mockUnimsgGateway(), patch.object(
            unimsg_message, "SEND_BUDGET_SECONDS", -1
        ):
            self.env["unimsg.message"]._send_cron()
            message = self.env["unimsg.message"].search(
                [("template_id", "=", template.id)]
            )
            self.assertEqual(message.state, "outgoing", "no time left: nothing sent")
            self.assertGreater(self._trigger_count(), before, "and it re-triggers")

    def test_state_change_is_pushed_to_the_thread(self):
        self.account._process_webhook_event(
            "messages", self._text_value("32456998877", "hi", "wamid.async2")
        )
        channel = self.env["discuss.channel"].search(
            [("unimsg_account_id", "=", self.account.id)]
        )
        channel.with_user(self.user_admin_unimsg).message_post(
            body="answer", message_type="unimsg_message"
        )
        pushed = []
        real = type(channel)._bus_send

        def _record(thread, notification_type, message, /, **kwargs):
            if isinstance(message, Store):
                pushed.append(message)
            return real(thread, notification_type, message, **kwargs)

        with patch.object(type(channel), "_bus_send", _record):
            with self.mockUnimsgGateway():
                pass
        statuses = [
            record.get("unimsgStatus")
            for store in pushed
            for record in store._build_result().get("mail.message", [])
        ]
        self.assertIn("sent", statuses)

    def test_new_idempotency_key_after_async_failure(self):
        """A failed status must not make the retry replay the accepted send."""
        template = self._make_template()
        self._composer(template).action_send_unimsg_template()
        message = self.env["unimsg.message"].search([("template_id", "=", template.id)])
        first_key = message.idempotency_key
        with self.mockUnimsgGateway():
            pass
        self.assertEqual(message.state, "sent")
        self.account._process_webhook_event(
            "messages",
            {
                "statuses": [
                    {
                        "id": message.msg_uid,
                        "status": "failed",
                        "errors": [
                            {
                                "code": 131026,
                                "title": "undeliverable",
                                "error_data": {"details": "cold_cap_reached"},
                            }
                        ],
                    }
                ]
            },
        )
        self.assertEqual(message.state, "outgoing")
        self.assertNotEqual(message.idempotency_key, first_key)

    def test_network_error_keeps_the_key(self):
        """After a timeout the first request may have been accepted: same key."""
        template = self._make_template()
        self._composer(template).action_send_unimsg_template()
        message = self.env["unimsg.message"].search([("template_id", "=", template.id)])
        key = message.idempotency_key
        message._handle_error(failure_type="network")
        self.assertEqual(message.state, "outgoing")
        self.assertEqual(message.idempotency_key, key)

    def test_resend_uses_a_new_key(self):
        template = self._make_template()
        self._composer(template).action_send_unimsg_template()
        message = self.env["unimsg.message"].search([("template_id", "=", template.id)])
        key = message.idempotency_key
        message.write({"state": "error", "failure_type": "unknown"})
        message.button_resend()
        self.assertEqual(message.state, "outgoing")
        self.assertNotEqual(message.idempotency_key, key)
