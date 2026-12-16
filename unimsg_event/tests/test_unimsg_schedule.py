from contextlib import contextmanager
from datetime import datetime, timedelta
from itertools import zip_longest
from unittest.mock import patch

from freezegun import freeze_time

from odoo import exceptions
from odoo.addons.event.tests.common import EventCase
from odoo.addons.unimsg.tests.common import UnimsgCommon
from odoo.tests import tagged, users
from odoo.tools import mute_logger


@tagged("unimsg", "unimsg_event", "event_mail", "post_install", "-at_install")
class TestUnimsgSchedule(EventCase, UnimsgCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tpl_sub = cls._event_template(
            cls, name="Test subscription", template_name="test_sub", uid="e_sub"
        )
        cls.tpl_rem = cls._event_template(
            cls, name="Test reminder", template_name="test_rem", uid="e_rem"
        )
        cls.reference_now = datetime(2023, 3, 10, 14, 30, 15, 0)
        cls.test_event = cls.env["event.event"].create(
            {
                "date_begin": cls.reference_now + timedelta(days=5),
                "date_end": cls.reference_now + timedelta(days=10),
                "date_tz": "Europe/Brussels",
                "event_mail_ids": [
                    (5, 0),
                    (
                        0,
                        0,
                        {
                            "interval_unit": "now",
                            "interval_type": "after_sub",
                            "template_ref": f"unimsg.template,{cls.tpl_sub.id}",
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "interval_nbr": 3,
                            "interval_unit": "days",
                            "interval_type": "before_event",
                            "template_ref": f"unimsg.template,{cls.tpl_rem.id}",
                        },
                    ),
                ],
                "name": "Test Event",
            }
        )
        with cls.mock_datetime_and_now(cls, cls.reference_now):
            cls.test_attendees = cls.env["event.registration"].create(
                [
                    {
                        "event_id": cls.test_event.id,
                        "name": f"UM attendee {idx}",
                        "email": f"_test_reg_{idx}@example.com",
                        "phone": f"+324560000{idx}{idx}",
                    }
                    for idx in range(2)
                ]
            )

    def _event_template(self, name, template_name, uid, **kw):
        tpl = UnimsgCommon._make_template(
            self,
            name=name,
            template_name=template_name,
            template_uid=uid,
            model_id=self.env["ir.model"]._get_id("event.registration"),
            phone_field="phone",
            body="{{1}} message.",
            **kw,
        )
        tpl.variable_ids.write({"field_type": "field", "field_name": "event_id"})
        return tpl

    def _draft_template(self, template_name, uid):
        return (
            self.env["unimsg.template"]
            .sudo()
            .create(
                {
                    "name": "Draft Fail",
                    "template_name": template_name,
                    "template_uid": uid,
                    "account_id": self.account.id,
                    "model_id": self.env["ir.model"]._get_id("event.registration"),
                    "phone_field": "phone",
                    "body": "Test reminder",
                    "status": "draft",
                }
            )
        )

    @contextmanager
    def mock_datetime_and_now(self, mock_dt):
        with freeze_time(mock_dt), patch.object(self.env.cr, "now", lambda: mock_dt):
            yield

    def _unimsg_messages(self, records):
        return (
            self.env["unimsg.message"]
            .sudo()
            .search(
                [
                    ("mail_message_id.model", "=", records._name),
                    ("mail_message_id.res_id", "in", records.ids),
                ]
            )
        )

    def assertUnimsgMessageFromRecord(self, record, status="outgoing"):
        messages = self._unimsg_messages(record)
        self.assertEqual(len(messages), 1, f"one message expected for {record.name}")
        self.assertEqual(messages.state, status)
        return messages

    def test_smoke_installs(self):
        """Safe-field hook, selection and demo templates are in place."""
        reg = self.test_attendees[0]
        self.assertIn("event_id.address_id.city", reg._get_unimsg_safe_fields())
        self.assertIn(
            ("unimsg", "Unimsg"),
            self.env["event.mail"]._fields["notification_type"].selection,
        )
        for xmlid in ("unimsg_template_event_ticket", "unimsg_template_event_reminder"):
            tpl = self.env.ref(f"unimsg_event.{xmlid}")
            self.assertEqual(tpl.status, "draft")
            self.assertEqual(tpl.model, "event.registration")
        reminder = self.env.ref("unimsg_event.unimsg_template_event_reminder")
        self.assertEqual(reminder.header_type, "location")
        self.assertEqual(
            len(reminder.variable_ids.filtered(lambda v: v.line_type == "location")),
            4,
        )

    def test_scheduler_template_needs_recipient(self):
        """A template with neither default recipient nor phone field is refused."""
        bad = self._event_template("Bad", "bad_rcpt", "um_bad_rcpt")
        bad.write({"phone_field": False, "use_default_recipient": False})
        with self.assertRaisesRegex(exceptions.ValidationError, "default recipients"):
            self.env["event.mail"].create(
                {
                    "event_id": self.test_event.id,
                    "interval_unit": "now",
                    "interval_type": "after_sub",
                    "template_ref": f"unimsg.template,{bad.id}",
                }
            )
        bad.write({"use_default_recipient": True})
        self.env["event.mail"].create(
            {
                "event_id": self.test_event.id,
                "interval_unit": "now",
                "interval_type": "after_sub",
                "template_ref": f"unimsg.template,{bad.id}",
            }
        )

    def test_portal_url(self):
        """Event page when the website_event field exists, else core fallback."""
        reg = self.test_attendees[0]
        event = reg.event_id
        if "website_url" in event._fields:
            self.assertEqual(reg._unimsg_get_portal_url(), event.website_url)
        else:
            reg._unimsg_get_portal_url()

    @users("user_eventmanager")
    def test_assert_initial_values(self):
        sub_scheduler = self.test_event.event_mail_ids.filtered(
            lambda s: s.interval_type == "after_sub"
        )
        self.assertEqual(len(sub_scheduler), 1)
        self.assertEqual(sub_scheduler.mail_count_done, 2)
        self.assertEqual(
            sub_scheduler.scheduled_date,
            self.test_event.create_date.replace(microsecond=0),
        )
        before = self.test_event.event_mail_ids.filtered(
            lambda s: s.interval_type == "before_event"
        )
        self.assertEqual(len(before), 1)
        self.assertEqual(before.mail_count_done, 0)
        self.assertFalse(before.mail_done)
        self.assertEqual(
            before.scheduled_date, self.test_event.date_begin + timedelta(days=-3)
        )

    @users("user_eventmanager")
    def test_event_type(self):
        event_type = self.env["event.type"].create(
            {
                "name": "Test with UM scheduler",
                "event_type_mail_ids": [
                    (0, 0, {"template_ref": f"unimsg.template,{self.tpl_rem.id}"})
                ],
            }
        )
        self.assertEqual(event_type.event_type_mail_ids.notification_type, "unimsg")
        event = self.env["event.event"].create(
            {
                "date_begin": self.reference_now + timedelta(days=5),
                "date_end": self.reference_now + timedelta(days=10),
                "event_type_id": event_type.id,
                "name": "Test",
            }
        )
        self.assertEqual(event.event_mail_ids.notification_type, "unimsg")
        self.assertEqual(event.event_mail_ids.template_ref, self.tpl_rem)

    @users("user_eventmanager")
    def test_unimsg_schedule(self):
        test_event = self.env["event.event"].browse(self.test_event.ids)
        with self.mockUnimsgGateway(flush=False):
            new_regs = self._create_registrations(test_event, 3)

        sub_scheduler = self.env["event.mail"].search(
            [("event_id", "=", test_event.id), ("interval_type", "=", "after_sub")]
        )
        self.assertEqual(len(sub_scheduler.mail_registration_ids), 5)
        self.assertTrue(
            all(m.mail_sent is True for m in sub_scheduler.mail_registration_ids)
        )
        self.assertEqual(
            sub_scheduler.mapped("mail_registration_ids.registration_id"),
            test_event.registration_ids,
        )
        self.assertEqual(sub_scheduler.mail_count_done, 5)
        for registration in new_regs:
            self.assertUnimsgMessageFromRecord(registration)

        before = self.env["event.mail"].search(
            [("event_id", "=", test_event.id), ("interval_type", "=", "before_event")]
        )
        with self.mock_datetime_and_now(
            test_event.date_begin + timedelta(days=-3, hours=1)
        ), self.mockUnimsgGateway(flush=False):
            before.execute()
        self.assertTrue(before.mail_done)
        self.assertEqual(before.mail_count_done, 5)

        test_event.date_begin = self.reference_now + timedelta(hours=1)
        for registration, state in zip_longest(
            test_event.registration_ids,
            ["draft", "open", "open", "done"],
            fillvalue="cancel",
        ):
            registration.state = state
        before.last_registration_id = False
        before.mail_count_done = 0
        before.mail_done = False
        existing = self._unimsg_messages(test_event.registration_ids)
        with self.mock_datetime_and_now(self.reference_now), self.mockUnimsgGateway(
            flush=False
        ):
            before.execute()
        new = self._unimsg_messages(test_event.registration_ids) - existing
        self.assertEqual(len(new), 3, "no message for draft and cancelled regs")
        self.assertEqual(before.mail_count_done, 3)

    @mute_logger("odoo.addons.event.models.event_mail")
    @users("user_eventmanager")
    def test_unimsg_schedule_fail_global_composer(self):
        cron = self.env.ref("event.event_mail_scheduler").sudo()
        before = self.test_event.event_mail_ids.filtered(
            lambda s: s.interval_type == "before_event"
        )

        def _patched(self, *args, **kwargs):
            raise exceptions.ValidationError("Some error")

        with patch.object(
            type(self.env["unimsg.composer"]), "_send_unimsg_template", _patched
        ):
            with self.mock_datetime_and_now(
                self.reference_now + timedelta(days=3)
            ), self.mockUnimsgGateway(flush=False):
                cron.method_direct_trigger()
        self.assertFalse(before.mail_done)

    @users("user_eventmanager")
    def test_unimsg_schedule_fail_global_no_registrations(self):
        cron = self.env.ref("event.event_mail_scheduler").sudo()
        self.test_event.registration_ids.unlink()
        with self.mock_datetime_and_now(
            self.reference_now + timedelta(days=3)
        ), self.mockUnimsgGateway(flush=False):
            cron.method_direct_trigger()

    @mute_logger("odoo.addons.unimsg_event.models.event_mail")
    @users("user_eventmanager")
    def test_unimsg_schedule_fail_global_template_draft(self):
        cron = self.env.ref("event.event_mail_scheduler").sudo()
        before = self.test_event.event_mail_ids.filtered(
            lambda s: s.interval_type == "before_event"
        )
        draft = self._draft_template("draft_fail", "e_draft")
        before.template_ref = draft
        self.env["unimsg.template"].sudo().search(
            [("model", "=", "event.registration"), ("id", "!=", draft.id)]
        ).unlink()
        with self.mock_datetime_and_now(
            self.reference_now + timedelta(days=3)
        ), self.mockUnimsgGateway(flush=False):
            cron.method_direct_trigger()
        self.assertFalse(before.mail_done)

    @users("user_eventmanager")
    def test_unimsg_schedule_fail_global_template_removed(self):
        self.tpl_rem.sudo().unlink()
        before = self.test_event.event_mail_ids.filtered(
            lambda s: s.interval_type == "before_event"
        )
        self.assertFalse(before)

    @mute_logger("odoo.addons.event.models.event_registration")
    @users("user_eventmanager")
    def test_unimsg_schedule_fail_registration_composer(self):
        onsub = self.test_event.event_mail_ids.filtered(
            lambda s: s.interval_type == "after_sub"
        )

        def _patched(self, *args, **kwargs):
            raise exceptions.ValidationError("Some error")

        with patch.object(
            type(self.env["unimsg.composer"]), "_send_unimsg_template", _patched
        ), self.mockUnimsgGateway(flush=False):
            registration = self.env["event.registration"].create(
                {
                    "email": "test@email.com",
                    "event_id": self.test_event.id,
                    "name": "Mitchell Admin",
                    "phone": "(255)-595-8393",
                }
            )
        self.assertTrue(registration.exists())
        self.assertEqual(len(self.test_event.registration_ids), 3)
        self.assertEqual(onsub.mail_count_done, 2)

    @mute_logger("odoo.addons.unimsg_event.models.event_mail")
    @users("user_eventmanager")
    def test_unimsg_schedule_fail_registration_template_draft(self):
        self.env["unimsg.template"].sudo().search(
            [("model", "=", "event.registration")]
        ).unlink()
        draft = self._draft_template("draft_fail2", "e_draft2")
        self.test_event.write(
            {
                "event_mail_ids": [
                    (5, 0),
                    (
                        0,
                        0,
                        {
                            "interval_unit": "now",
                            "interval_type": "after_sub",
                            "notification_type": "unimsg",
                            "template_ref": f"unimsg.template,{draft.id}",
                        },
                    ),
                ]
            }
        )
        with self.mockUnimsgGateway(flush=False):
            registration = self.env["event.registration"].create(
                {
                    "email": "test@email.com",
                    "event_id": self.test_event.id,
                    "name": "Mitchell Admin",
                    "phone": "(255)-595-8393",
                }
            )
        self.assertTrue(registration.exists())
        sub = self.test_event.event_mail_ids.filtered(
            lambda s: s.interval_type == "after_sub"
        )
        self.assertEqual(sub.mail_count_done, 0)

    @mute_logger("odoo.addons.event.models.event_mail")
    @users("user_eventmanager")
    def test_unimsg_schedule_fail_registration_template_removed(self):
        self.tpl_sub.sudo().unlink()
        with self.mockUnimsgGateway(flush=False):
            registration = self.env["event.registration"].create(
                {
                    "email": "test@email.com",
                    "event_id": self.test_event.id,
                    "name": "Mitchell Admin",
                    "phone": "(255)-595-8393",
                }
            )
        self.assertTrue(registration.exists())
        sub = self.test_event.event_mail_ids.filtered(
            lambda s: s.interval_type == "after_sub"
        )
        self.assertEqual(sub.mail_count_done, 0)

    @users("user_eventuser")
    def test_event_employe_no_access_error_unapproved_unimsg_template(self):
        """An employee can read the schedulers of a no-longer-approved template."""
        self.tpl_rem.sudo().button_reset_to_draft()
        self.env.cr.flush()
        spec = {
            "event_mail_ids": {
                "fields": {
                    "template_ref": {
                        "context": {
                            "default_model": "event.registration",
                            "filter_template_on_event": True,
                        },
                        "fields": {"display_name": {}},
                    }
                },
            }
        }
        self.env.transaction.clear()
        self.test_event.with_user(self.env.user).web_read(spec)
