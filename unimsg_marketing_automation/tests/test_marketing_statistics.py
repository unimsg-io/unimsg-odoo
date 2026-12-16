from datetime import timedelta

from odoo.fields import Datetime
from odoo.tests import tagged

from .common import UnimsgMaCommon


@tagged("unimsg", "unimsg_marketing_automation", "post_install", "-at_install")
class TestUnimsgStatistics(UnimsgMaCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.date_reference = Datetime.from_string("2024-11-08 09:00:00")
        cls.participants = cls.env["marketing.participant"].create(
            [
                {"campaign_id": cls.campaign.id, "res_id": rec.id, "state": "running"}
                for rec in cls.test_contacts[:8]
            ]
        )
        cls.activity_email = cls._create_activity_mail(
            cls.campaign, user=cls.user_marketing_automation
        )
        cls.template = cls._make_ma_template(
            button_ids=[], body="Hello World!", variable_ids=[]
        )
        cls.activity = cls.env["marketing.activity"].create(
            {
                "name": "Unimsg Activity",
                "activity_type": "unimsg",
                "unimsg_template_id": cls.template.id,
                "campaign_id": cls.campaign.id,
                "model_id": cls.env["ir.model"]._get_id("res.partner"),
                "parent_id": cls.activity_email.id,
                "trigger_type": "activity",
                "interval_number": 1,
                "interval_type": "hours",
            }
        )

    def _setup_traces(self, configs, participants):
        messages = self.env["unimsg.message"].create(
            [
                {
                    "state": state,
                    "account_id": self.account.id,
                    "links_click_datetime": (
                        self.date_reference + timedelta(hours=1) if clicked else False
                    ),
                }
                for _trace_state, state, clicked in configs
            ]
        )
        return self.env["marketing.trace"].create(
            [
                {
                    "activity_id": self.activity.id,
                    "participant_id": participant.id,
                    "state": trace_state,
                    "unimsg_message_id": message.id,
                }
                for (trace_state, _s, _c), message, participant in zip(
                    configs, messages, participants
                )
            ]
        )

    def test_statistics_aggregation(self):
        self._setup_traces(
            [
                ("processed", "sent", False),
                ("processed", "delivered", False),
                ("processed", "read", True),
                ("processed", "replied", True),
                ("processed", "error", False),
                ("rejected", "error", False),
            ],
            self.participants,
        )
        self.assertRecordValues(
            self.activity,
            [
                {
                    "processed": 5,
                    "rejected": 1,
                    "total_click": 2,
                    "total_open": 2,
                    "total_reply": 1,
                    "total_sent": 4,
                }
            ],
        )

    def test_process_status_with_multiple_traces(self):
        """One message shared by several traces: the status is applied once."""
        message = self.env["unimsg.message"].create(
            {"state": "sent", "msg_uid": "um.shared.1", "account_id": self.account.id}
        )
        traces = self.env["marketing.trace"].create(
            [
                {
                    "activity_id": self.activity.id,
                    "participant_id": p.id,
                    "state": "scheduled",
                    "unimsg_message_id": message.id,
                }
                for p in self.participants[:3]
            ]
        )
        self.env["unimsg.message"]._process_statuses(
            {"statuses": [{"id": "um.shared.1", "status": "delivered"}]}, self.account
        )
        self.assertEqual(message.state, "delivered")
        self.assertEqual(traces.mapped("state"), ["scheduled"] * 3)

    def test_bounce_status_with_multiple_traces(self):
        message = self.env["unimsg.message"].create(
            {"state": "sent", "msg_uid": "um.shared.2", "account_id": self.account.id}
        )
        traces = self.env["marketing.trace"].create(
            [
                {
                    "activity_id": self.activity.id,
                    "participant_id": p.id,
                    "state": "scheduled",
                    "unimsg_message_id": message.id,
                }
                for p in self.participants[:3]
            ]
        )
        self.env["unimsg.message"]._process_statuses(
            {
                "statuses": [
                    {
                        "id": "um.shared.2",
                        "status": "failed",
                        "errors": [
                            {
                                "code": 131026,
                                "title": "undeliverable",
                                "error_data": {"details": "recipient_unreachable"},
                            }
                        ],
                    }
                ]
            },
            self.account,
        )
        self.assertEqual(message.state, "bounced")
        for trace in traces:
            self.assertEqual(trace.state, "canceled")
            self.assertEqual(trace.state_msg, "Message canceled")
