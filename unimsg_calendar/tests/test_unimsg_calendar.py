from dateutil.relativedelta import relativedelta
from freezegun import freeze_time

from odoo import Command, fields
from odoo.addons.base.tests.test_ir_cron import CronMixinCase
from odoo.tests import tagged

from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_calendar", "post_install", "-at_install")
class TestUnimsgCalendar(UnimsgCommon, CronMixinCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partners = cls.env["res.partner"].create(
            [
                {
                    "name": "Test Partner 1",
                    "phone": "+91 12345 67891",
                    "country_id": cls.env.ref("base.in").id,
                },
                {
                    "name": "Test Partner 2",
                    "phone": "+32455001122",
                    "country_id": cls.env.ref("base.be").id,
                },
            ]
        )
        cls.template = cls._make_template(
            cls,
            name="Test Unimsg Calendar Template",
            template_name="test_calendar",
            model_id=cls.env["ir.model"]._get_id("calendar.attendee"),
            body="This is body",
            template_uid="tpl_cal",
        )
        cls.alarm_wo_responsible = cls.env["calendar.alarm"].create(
            {
                "name": "Unimsg Alarm",
                "alarm_type": "unimsg",
                "unimsg_template_id": cls.template.id,
                "interval": "minutes",
                "duration": 10,
            }
        )
        cls.alarm_w_responsible = cls.alarm_wo_responsible.copy(
            {"notify_responsible": True}
        )

    def test_alarm_template_cleared_on_type_change(self):
        alarm = self.alarm_wo_responsible
        self.assertEqual(alarm.unimsg_template_id, self.template)
        alarm.alarm_type = "notification"
        self.assertFalse(alarm.unimsg_template_id)
        self.assertIn("unimsg", self.env["calendar.event"]._get_trigger_alarm_types())

    def test_attendee_responsible(self):
        event = self.env["calendar.event"].create(
            {
                "name": "Responsible",
                "start": fields.Datetime.now() + relativedelta(days=1),
                "stop": fields.Datetime.now() + relativedelta(days=1, hours=1),
                "partner_ids": [Command.link(self.partners[0].id)],
                "user_id": self.user_employee_unimsg.id,
            }
        )
        attendee = event.attendee_ids.filtered(
            lambda a: a.partner_id == self.partners[0]
        )
        self.assertEqual(attendee._unimsg_get_responsible(), self.user_employee_unimsg)

    @freeze_time("2023-12-19 10:00:00")
    def test_unimsg_alarm(self):
        """The alarm queues one unimsg message per suitable attendee."""
        now = fields.Datetime.now()
        admin_partner = self.env.ref("base.partner_admin")
        admin_partner.write(
            {"phone": "+1 650-253-0000", "country_id": self.env.ref("base.us").id}
        )
        partner_ids = [Command.link(p) for p in self.partners.ids + admin_partner.ids]
        for values, last_call_minutes, expected in [
            (
                {
                    "name": "Event 1",
                    "start": now + relativedelta(minutes=3),
                    "stop": now + relativedelta(minutes=10),
                    "partner_ids": partner_ids,
                    "alarm_ids": [Command.link(self.alarm_w_responsible.id)],
                    "user_id": self.env.ref("base.user_admin").id,
                },
                7,
                self.partners.mapped("phone") + [admin_partner.phone],
            ),
            (
                {
                    "name": "Event 2",
                    "start": now + relativedelta(minutes=6),
                    "stop": now + relativedelta(minutes=10),
                    "partner_ids": partner_ids,
                    "alarm_ids": [Command.link(self.alarm_wo_responsible.id)],
                    "user_id": self.env.ref("base.user_admin").id,
                },
                4,
                self.partners.mapped("phone"),
            ),
            (
                {
                    "name": "Event 3",
                    "start": now + relativedelta(minutes=9),
                    "stop": now + relativedelta(minutes=10),
                    "partner_ids": [Command.link(p) for p in self.partners.ids],
                    "alarm_ids": [Command.link(self.alarm_w_responsible.id)],
                    "user_id": False,
                },
                1,
                self.partners.mapped("phone"),
            ),
        ]:
            with self.capture_triggers("calendar.ir_cron_scheduler_alarm") as capt:
                self.env["calendar.event"].create(values)
                self.env.cr.flush()
            self.assertEqual(len(capt.records), 1)
            self.assertLessEqual(capt.records.call_at, now)

            known = self.env["unimsg.message"].search([])
            with self.mockUnimsgGateway():
                self.env["calendar.alarm_manager"].with_context(
                    lastcall=now - relativedelta(minutes=last_call_minutes)
                )._send_reminder()
            messages = self.env["unimsg.message"].search([]) - known
            self.assertCountEqual(messages.mapped("recipient"), expected)
            # the messages were really sent through the (faked) gateway
            self.assertEqual(len(self._sent), len(expected))
            self.assertTrue(all(m.state != "error" for m in messages))
