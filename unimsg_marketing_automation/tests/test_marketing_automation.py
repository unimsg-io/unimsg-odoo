from datetime import timedelta
from unittest.mock import patch

from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi
from odoo.addons.unimsg.tools.unimsg_exception import UnimsgError
from odoo.exceptions import ValidationError
from odoo.fields import Datetime
from odoo.tests import HttpCase, tagged

from .common import UnimsgMaCommon


class UnimsgMaCampaignCase(UnimsgMaCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.phone_id = "32499123456"
        cls.campaign = cls.env["marketing.campaign"].create(
            {
                "name": "Unimsg Campaign",
                "model_id": cls.env["ir.model"]._get_id("res.partner"),
                "enroll_domain": [("id", "in", cls.ma_partner.ids)],
            }
        )
        cls.template = cls._make_ma_template()
        cls.activity = cls._create_activity(cls.campaign, wa_template=None)
        cls.link_base_url = cls.env["link.tracker"].get_base_url()

    @classmethod
    def _create_activity(cls, campaign, wa_template=None, **values):
        vals = {
            "name": "Unimsg activity",
            "campaign_id": campaign.id,
            "activity_type": "unimsg",
            "unimsg_template_id": (
                (wa_template or cls.template).id
                if (wa_template or hasattr(cls, "template"))
                else False
            ),
            "trigger_type": "begin",
        }
        vals.update(values)
        return cls.env["marketing.activity"].create(vals)

    def _run_campaign(self):
        self.campaign._synchronize_participants()
        with self.mockUnimsgGateway():
            self.campaign._execute_activities()
        return self.env["marketing.trace"].search(
            [("activity_id", "=", self.activity.id)]
        )

    def _reply(self, uid, context_id=None, sender=None):
        value = self._text_value(sender or self.phone_id, "my reply", uid)
        if context_id:
            value["messages"][0]["context"] = {"id": context_id}
        self.account._process_webhook_event("messages", value)


@tagged("unimsg", "unimsg_marketing_automation", "post_install", "-at_install")
class TestUnimsgMarketing(UnimsgMaCampaignCase):
    def test_smoke(self):
        """The bridge installs and wires the group, trigger category and counts."""
        group = self.env.ref("marketing_automation.group_marketing_automation_user")
        self.assertIn(self.group_admin, group.implied_ids)
        child = self._create_activity(
            self.campaign,
            trigger_type="unimsg_reply",
            parent_id=self.activity.id,
            name="Child",
        )
        self.assertEqual(child.trigger_category, "unimsg")
        self.assertFalse(self.activity.mass_mailing_id)
        self.assertEqual(self.campaign.unimsg_template_count, 1)
        action = self.campaign.action_view_unimsg_templates()
        self.assertEqual(action["domain"], [("id", "in", self.template.ids)])

    def test_detect_responses_by_context(self):
        traces = self._run_campaign()
        message = traces.unimsg_message_id
        self.assertEqual(message.state, "sent")
        self._reply("um.in.1", context_id=message.msg_uid)
        self.assertEqual(message.state, "replied")

    def test_detect_responses_by_identity(self):
        """No reply context: the latest campaign message to that contact."""
        traces = self._run_campaign()
        self._reply("um.in.2")
        self.assertEqual(traces.unimsg_message_id.state, "replied")

    def test_reply_of_other_contact_is_ignored(self):
        traces = self._run_campaign()
        self._reply("um.in.3", sender="32499000000")
        self.assertEqual(traces.unimsg_message_id.state, "sent")

    def test_reply_cancels_not_replied_child(self):
        child = self._create_activity(
            self.campaign,
            trigger_type="unimsg_not_reply",
            parent_id=self.activity.id,
            name="Not replied",
            interval_number=1,
            interval_type="days",
        )
        traces = self._run_campaign()
        child_trace = self.env["marketing.trace"].search(
            [("activity_id", "=", child.id)]
        )
        self.assertEqual(child_trace.state, "scheduled")
        self._reply("um.in.4")
        self.assertEqual(child_trace.state, "canceled")
        self.assertEqual(traces.unimsg_message_id.state, "replied")

    def test_tracked_button(self):
        traces = self._run_campaign()
        self.assertEqual(traces.state, "processed")
        payload = self._sent[0]["vals"]
        buttons = {
            c["index"]: c for c in payload["components"] if c["type"] == "button"
        }
        body = next(c for c in payload["components"] if c["type"] == "body")
        btn_tracker = self.env["link.tracker"].search(
            [("url", "=", self.tracked_btn_url)]
        )
        body_tracker = self.env["link.tracker"].search(
            [("url", "=", self.tracked_body_url)]
        )
        self.assertEqual(len(btn_tracker), 1)
        self.assertEqual(len(body_tracker), 1)
        message_id = traces.unimsg_message_id.id
        self.assertEqual(
            buttons[0]["parameters"][0]["text"],
            f"r/{btn_tracker.code}/um/{message_id}",
        )
        self.assertEqual(
            body["parameters"][0]["text"],
            f"{self.link_base_url}/r/{body_tracker.code}/um/{message_id}",
        )
        self.assertEqual(buttons[1]["parameters"][0]["text"], "???")

    def test_click_marks_trace_and_cancels_not_click(self):
        child = self._create_activity(
            self.campaign,
            trigger_type="unimsg_not_click",
            parent_id=self.activity.id,
            name="Not clicked",
            interval_number=1,
            interval_type="days",
        )
        traces = self._run_campaign()
        tracker = self.env["link.tracker"].search([("url", "=", self.tracked_btn_url)])
        click = self.env["link.tracker.click"].add_click(
            tracker.code, ip="127.0.0.1", unimsg_message_id=traces.unimsg_message_id.id
        )
        self.assertEqual(click.campaign_id, self.campaign.utm_campaign_id)
        self.assertTrue(traces.unimsg_message_id.links_click_datetime)
        self.assertTrue(traces.links_click_datetime)
        child_trace = self.env["marketing.trace"].search(
            [("activity_id", "=", child.id)]
        )
        self.assertEqual(child_trace.state, "canceled")

    def test_template_button_component_tracking(self):
        self.assertDictEqual(
            self.template._get_template_button_component(),
            {
                "type": "BUTTONS",
                "buttons": [
                    {
                        "type": "URL",
                        "text": "url_tracked",
                        "url": self.link_base_url + "/{{1}}",
                        "example": self.link_base_url + "/???",
                    },
                    {
                        "type": "URL",
                        "text": "url_dynamic",
                        "url": self.dynamic_btn_url + "{{1}}",
                        "example": self.dynamic_btn_url + "???",
                    },
                ],
            },
        )

    def test_tracking_warning_only_for_url_buttons(self):
        """Quick replies and call buttons are not links: no warning (defect fix)."""
        quick = self._make_ma_template(
            template_name="ma_quick",
            template_uid="tpl_quick",
            button_ids=[
                (0, 0, {"name": "Yes", "button_type": "quick_reply", "sequence": 0})
            ],
        )
        activity = self._create_activity(self.campaign, wa_template=quick, name="Q")
        self.assertFalse(activity.unimsg_error)
        self.assertTrue(self.activity.unimsg_error)  # has a dynamic url button
        static = self._make_ma_template(
            template_name="ma_static",
            template_uid="tpl_static",
            button_ids=[
                (
                    0,
                    0,
                    {
                        "name": "Site",
                        "button_type": "url",
                        "url_type": "static",
                        "website_url": "https://example.com/",
                    },
                )
            ],
        )
        activity.unimsg_template_id = static
        self.assertTrue(activity.unimsg_error)
        tracked = self._make_ma_template(
            template_name="ma_tracked",
            template_uid="tpl_tracked",
            button_ids=[
                (
                    0,
                    0,
                    {
                        "name": "Site",
                        "button_type": "url",
                        "url_type": "tracked",
                        "website_url": "https://example.com/",
                    },
                )
            ],
        )
        activity.unimsg_template_id = tracked
        self.assertFalse(activity.unimsg_error)

    def test_missing_phone_marks_trace_error(self):
        self.ma_partner.phone = False
        traces = self._run_campaign()
        self.assertEqual(traces.state, "error")
        self.assertEqual(traces.unimsg_message_id.failure_type, "phone_invalid")

    def test_campaign_run_only_queues_messages(self):
        """The scheduler never waits for unimsg: the messages stay queued."""
        self.campaign._synchronize_participants()
        traces = self.env["marketing.trace"].search(
            [("activity_id", "=", self.activity.id)]
        )

        def _forbidden(*args, **kwargs):
            raise AssertionError("unimsg was called by the campaign run")

        with patch.object(UnimsgApi, "send_message", _forbidden):
            self.campaign._execute_activities()
        self.assertEqual(traces.state, "processed")
        self.assertEqual(traces.unimsg_message_id.state, "outgoing")

    def test_failing_send_leaves_no_half_created_messages(self):
        """M9: one savepoint around the creation, the traces end in error."""
        real = type(self.env["unimsg.composer"])._create_unimsg_messages

        def _boom(composer, force_create=False):
            real(composer, force_create=force_create)  # creates the messages ...
            raise RuntimeError("boom")  # ... then fails

        self.campaign._synchronize_participants()
        with patch.object(
            type(self.env["unimsg.composer"]), "_create_unimsg_messages", _boom
        ):
            self.campaign._execute_activities()
        traces = self.env["marketing.trace"].search(
            [("activity_id", "=", self.activity.id)]
        )
        self.assertEqual(traces.state, "error")
        self.assertIn("boom", traces.state_msg)
        self.assertFalse(
            self.env["unimsg.message"].search([("template_id", "=", self.template.id)])
        )

    def test_gc_keeps_traced_messages(self):
        """D16: only messages without traces are garbage collected."""
        traces = self._run_campaign()
        traced = traces.unimsg_message_id
        plain = self.env["unimsg.message"].create(
            {
                "state": "sent",
                "recipient": "+32499000001",
                "account_id": self.account.id,
            }
        )
        old = Datetime.now() - timedelta(days=30)
        self.env.cr.execute(
            "UPDATE unimsg_message SET create_date=%s WHERE id IN %s",
            (old, (traced.id, plain.id)),
        )
        self.env["unimsg.message"].invalidate_model(["create_date"])
        self.env["unimsg.message"]._gc_unimsg_messages()
        self.assertTrue(traced.exists())
        self.assertFalse(plain.exists())

    def test_rate_limit_is_not_a_bounce(self):
        """A rate limited message is retried: traces are neither bounced nor canceled."""
        child = self._create_activity(
            self.campaign,
            trigger_type="unimsg_bounce",
            parent_id=self.activity.id,
            name="Bounce",
        )
        other = self._create_activity(
            self.campaign,
            trigger_type="unimsg_reply",
            parent_id=self.activity.id,
            name="Reply",
        )
        self.campaign._synchronize_participants()
        with self.mockUnimsgGateway(responses=[UnimsgError("(#130429) rate", 130429)]):
            self.campaign._execute_activities()
        trace = self.env["marketing.trace"].search(
            [("activity_id", "=", self.activity.id)]
        )
        message = trace.unimsg_message_id
        self.assertEqual(message.state, "outgoing")
        self.assertEqual(message.failure_type, "rate_limited")
        self.assertEqual(trace.state, "processed")
        for activity in (child, other):
            self.assertEqual(
                self.env["marketing.trace"]
                .search([("activity_id", "=", activity.id)])
                .state,
                "scheduled",
            )

    def test_read_trigger_event(self):
        child = self._create_activity(
            self.campaign,
            trigger_type="unimsg_not_open",
            parent_id=self.activity.id,
            name="Not read",
            interval_number=1,
            interval_type="days",
        )
        traces = self._run_campaign()
        child_trace = self.env["marketing.trace"].search(
            [("activity_id", "=", child.id)]
        )
        self.assertEqual(child_trace.state, "scheduled")
        for status in ("sent", "delivered"):  # no trigger: nothing happens
            self.env["unimsg.message"]._process_statuses(
                {
                    "statuses": [
                        {"id": traces.unimsg_message_id.msg_uid, "status": status}
                    ]
                },
                traces.unimsg_message_id.account_id,
            )
        self.assertEqual(child_trace.state, "scheduled")
        self.env["unimsg.message"]._process_statuses(
            {"statuses": [{"id": traces.unimsg_message_id.msg_uid, "status": "read"}]},
            traces.unimsg_message_id.account_id,
        )
        self.assertEqual(child_trace.state, "canceled")

    def test_read_trigger_hidden_on_unsupported_platform(self):
        """Read triggers are refused (and not offered) where receipts do not exist."""
        instagram = self.env["unimsg.account"].create(
            {
                "name": "Test IG",
                "platform": "instagram",
                "app_uid": "1003",
                "app_secret": "igsecret" * 4,
                "account_uid": "2003",
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": "3003",
                "token": "tok_ig",
                "notify_user_ids": [(6, 0, self.user_admin_unimsg.ids)],
            }
        )
        ig_template = self._make_ma_template(
            template_name="ma_ig",
            template_uid="tpl_ig",
            account_id=instagram.id,
            button_ids=[],
        )
        ig_activity = self._create_activity(
            self.campaign, wa_template=ig_template, name="IG"
        )
        self.assertFalse(ig_activity.unimsg_read_receipts)
        self.assertTrue(self.activity.unimsg_read_receipts)
        with self.assertRaises(ValidationError):
            self._create_activity(
                self.campaign,
                trigger_type="unimsg_open",
                parent_id=ig_activity.id,
                name="IG read",
            )
        ok = self._create_activity(
            self.campaign,
            trigger_type="unimsg_open",
            parent_id=self.activity.id,
            name="WA read",
        )
        self.assertEqual(ok.trigger_category, "unimsg")

    def test_state_ladder_actions(self):
        traces = self._run_campaign()
        message = traces.unimsg_message_id
        participant = traces.participant_id
        for method, state, expected in [
            ("action_view_sent_unimsg", "replied", True),
            ("action_view_delivered_unimsg", "sent", False),
            ("action_view_delivered_unimsg", "read", True),
            ("action_view_read_unimsg", "delivered", False),
            ("action_view_replied_unimsg", "read", False),
            ("action_view_replied_unimsg", "replied", True),
        ]:
            message.state = state
            domain = getattr(self.activity, method)()["domain"]
            self.assertEqual(participant.id in domain[0][2], expected, (method, state))


@tagged("unimsg", "unimsg_marketing_automation", "post_install", "-at_install")
class TestUnimsgMarketingRoute(UnimsgMaCampaignCase, HttpCase):
    def test_short_link_route(self):
        traces = self._run_campaign()
        message = traces.unimsg_message_id
        tracker = self.env["link.tracker"].search([("url", "=", self.tracked_btn_url)])
        self.env.flush_all()
        response = self.url_open(
            f"/r/{tracker.code}/um/{message.id}", allow_redirects=False
        )
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response.headers["Location"].startswith(self.tracked_btn_url))
        message.invalidate_recordset()
        self.assertTrue(message.links_click_datetime)
        missing = self.url_open(
            "/r/doesnotexist/um/%s" % message.id, allow_redirects=False
        )
        self.assertEqual(missing.status_code, 404)
