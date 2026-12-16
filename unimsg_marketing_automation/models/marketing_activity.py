import json
import logging

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Domain
from odoo.tools import SQL

_logger = logging.getLogger(__name__)

UNIMSG_TRIGGERS = [
    ("unimsg_click", "Unimsg: clicked"),
    ("unimsg_not_click", "Unimsg: not clicked"),
    ("unimsg_open", "Unimsg: read"),
    ("unimsg_not_open", "Unimsg: not read"),
    ("unimsg_reply", "Unimsg: replied"),
    ("unimsg_not_reply", "Unimsg: not replied"),
    ("unimsg_bounce", "Unimsg: message bounced"),
]
READ_TRIGGERS = ("unimsg_open", "unimsg_not_open")
# Message states, from the earliest; each state implies the following ones.
STATE_LADDER = ["sent", "delivered", "read", "replied"]


class MarketingActivity(models.Model):
    _inherit = "marketing.activity"

    activity_type = fields.Selection(
        selection_add=[("unimsg", "Unimsg Message")], ondelete={"unimsg": "set structure"}
    )
    unimsg_template_id = fields.Many2one(
        "unimsg.template",
        string="Unimsg Template",
        compute="_compute_unimsg_template_id",
        readonly=False,
        ondelete="restrict",
        store=True,
    )
    trigger_type = fields.Selection(
        selection_add=UNIMSG_TRIGGERS,
        ondelete={
            key: lambda recs: recs._set_default_trigger_type()
            for key, _label in UNIMSG_TRIGGERS
        },
    )
    trigger_category = fields.Selection(
        selection_add=[("unimsg", "Unimsg")], compute="_compute_trigger_category"
    )
    trigger_category_ui = fields.Selection(
        selection_add=[("unimsg", "Unimsg")], compute="_compute_trigger_category_ui"
    )
    unimsg_error = fields.Boolean(compute="_compute_unimsg_error", store=True)
    unimsg_read_receipts = fields.Boolean(
        string="Platform Reports Read Receipts",
        compute="_compute_unimsg_read_receipts",
        help="Whether the platform of the template reports delivered/read states.",
    )

    def _get_allowed_triggering_activity_types(self):
        return super()._get_allowed_triggering_activity_types() + ["unimsg"]

    def _search_can_be_triggering_activity(self, operator, value):
        domain = Domain("activity_type", "=", "unimsg")
        if (operator == "=" and False in value) or (operator == "!=" and True in value):
            domain = ~domain
        return domain | super()._search_can_be_triggering_activity(operator, value)

    @api.depends("activity_type", "unimsg_template_id")
    def _compute_name(self):
        unimsg_activities = self.filtered(lambda a: a.activity_type == "unimsg")
        super(MarketingActivity, self - unimsg_activities)._compute_name()
        for activity in unimsg_activities:
            template_name = activity.unimsg_template_id.name
            activity.name = (
                _("Send Unimsg: %(template_name)s", template_name=template_name)
                if template_name
                else _("Send Unimsg")
            )

    @api.depends("triggering_activity_id.unimsg_template_id")
    def _compute_allowed_trigger_type_ui(self):
        """Do not offer read triggers when the platform has no read receipts."""
        super()._compute_allowed_trigger_type_ui()
        for activity in self:
            parent = activity.triggering_activity_id
            if parent.unimsg_template_id and not parent.unimsg_read_receipts:
                activity.allowed_trigger_type_ui = [
                    key
                    for key in activity.allowed_trigger_type_ui
                    if key not in ("open", "not_open")
                ]

    @api.depends("activity_type")
    def _compute_mass_mailing_id(self):
        unimsg_activities = self.filtered(lambda a: a.activity_type == "unimsg")
        unimsg_activities.mass_mailing_id = False
        super(MarketingActivity, self - unimsg_activities)._compute_mass_mailing_id()

    @api.depends("trigger_type")
    def _compute_trigger_category(self):
        types = [key for key, _label in UNIMSG_TRIGGERS] + ["message_cancel"]
        unimsg_activities = self.filtered(lambda a: a.trigger_type in types)
        unimsg_activities.trigger_category = "unimsg"
        super(MarketingActivity, self - unimsg_activities)._compute_trigger_category()

    @api.depends(
        "unimsg_template_id.button_ids.button_type",
        "unimsg_template_id.button_ids.url_type",
    )
    def _compute_unimsg_error(self):
        """Flag templates with a url button that is not tracked.

        Quick-reply and call buttons are not links and are ignored.
        """
        for activity in self:
            activity.unimsg_error = any(
                button.button_type == "url" and button.url_type != "tracked"
                for button in activity.unimsg_template_id.button_ids
            )

    @api.depends("unimsg_template_id.platform")
    def _compute_unimsg_read_receipts(self):
        for activity in self:
            platform = self.env["unimsg.platform"]._get_by_key(
                activity.unimsg_template_id.account_id.platform
            )
            activity.unimsg_read_receipts = bool(platform) and platform.supports(
                "read_receipts"
            )

    @api.depends("activity_type")
    def _compute_unimsg_template_id(self):
        self.filtered(lambda a: a.activity_type != "unimsg").unimsg_template_id = False

    @api.constrains("trigger_type", "parent_id", "triggering_activity_id")
    def _check_unimsg_read_trigger(self):
        """Read triggers need a platform that reports read receipts."""
        for activity in self.filtered(lambda a: a.trigger_type in READ_TRIGGERS):
            parent = activity.triggering_activity_id
            if parent.unimsg_template_id and not parent.unimsg_read_receipts:
                raise ValidationError(
                    _(
                        "The platform of the template of '%(parent)s' does not "
                        "report read receipts, so it cannot trigger '%(activity)s'.",
                        parent=parent.name,
                        activity=activity.name,
                    )
                )

    def _get_full_statistics(self):
        unimsg_activities = self.filtered(lambda a: a.activity_type == "unimsg")
        others = self - unimsg_activities
        stats = (
            super(MarketingActivity, others)._get_full_statistics() if others else []
        )
        if not unimsg_activities:
            return stats

        self.env["marketing.trace"].flush_model(
            ["activity_id", "unimsg_message_id", "participant_id", "state"]
        )
        self.env["unimsg.message"].flush_model(["state", "links_click_datetime"])
        self.env["marketing.participant"].flush_model(["is_test"])
        self.env.cr.execute(
            SQL(
                """
            SELECT
                trace.activity_id,
                COUNT(msg.state) FILTER (
                    WHERE msg.state IN ('sent', 'delivered', 'read', 'replied')
                ) AS total_sent,
                COUNT(msg.state) FILTER (
                    WHERE msg.state IN ('read', 'replied')
                ) AS total_open,
                COUNT(msg.state) FILTER (WHERE msg.state = 'replied') AS total_reply,
                COUNT(msg.state) FILTER (
                    WHERE msg.links_click_datetime IS NOT NULL
                ) AS total_click,
                COUNT(trace.state) FILTER (WHERE trace.state = 'processed') AS processed,
                COUNT(trace.state) FILTER (WHERE trace.state = 'rejected') AS rejected
            FROM marketing_trace AS trace
            LEFT JOIN unimsg_message AS msg ON (msg.id = trace.unimsg_message_id)
            JOIN marketing_participant AS part ON (trace.participant_id = part.id)
            WHERE (part.is_test = false OR part.is_test IS NULL)
              AND trace.activity_id IN %s
            GROUP BY trace.activity_id
            """,
                tuple(unimsg_activities.ids),
            )
        )
        return stats + self.env.cr.dictfetchall()

    def _get_reschedule_trigger_types(self):
        return super()._get_reschedule_trigger_types() | {
            "unimsg_not_open",
            "unimsg_not_reply",
            "unimsg_not_click",
        }

    def _get_implied_processed_events(self):
        return super()._get_implied_processed_events() | {
            "unimsg_open": {"unimsg_open"},
            "unimsg_click": {"unimsg_open", "unimsg_click"},
            "unimsg_reply": {"unimsg_open", "unimsg_click", "unimsg_reply"},
            "unimsg_bounce": {"unimsg_bounce"},
        }

    def _get_opposite_trigger_types(self):
        """(trigger fired) -> (triggers it makes pointless, reason)."""
        not_bounced = [key for key, _label in UNIMSG_TRIGGERS if key != "unimsg_bounce"]
        return super()._get_opposite_trigger_types() | {
            "unimsg_open": (["unimsg_not_open"], _("Parent message was read")),
            "unimsg_reply": (["unimsg_not_reply"], _("Parent message was replied to")),
            "unimsg_click": (["unimsg_not_click"], _("Parent message was clicked")),
            "unimsg_bounce": (
                [*not_bounced, "activity"],
                _("Parent message was bounced"),
            ),
            "unimsg_not_open": (["unimsg_open"], ""),
            "unimsg_not_reply": (["unimsg_reply"], ""),
            "unimsg_not_click": (["unimsg_click"], ""),
        }

    def _execute_unimsg(self, traces):
        """Send the template of the activity to the records of ``traces``.

        :return: the traces processed without error
        """
        self.ensure_one()
        if not self.env.is_superuser() and not self.env.user.has_group(
            "marketing_automation.group_marketing_automation_user"
        ):
            raise AccessError(
                _("Only marketing automation users can run this activity.")
            )
        res_ids = [res_id for res_id in set(traces.mapped("res_id")) if res_id]
        template = self.unimsg_template_id
        try:
            # one savepoint: a failure leaves no half-created messages behind
            with self.env.cr.savepoint():
                composer = (
                    self.env["unimsg.composer"]
                    .with_context(active_model=self.model_name)
                    .create(
                        {
                            "res_model": self.model_name,
                            "res_ids": json.dumps(res_ids),
                            "template_id": template.id,
                            "account_id": template.account_id.id,
                            "batch_mode": True,
                        }
                    )
                )
                messages = composer._create_unimsg_messages(force_create=True)
                by_res_id = {m.mail_message_id.res_id: m for m in messages}
                for trace in traces:
                    message = by_res_id.get(trace.res_id, self.env["unimsg.message"])
                    if message:
                        trace.unimsg_message_id = message.id
                        if not message.recipient_formatted and message.state != "error":
                            message.write(
                                {"state": "error", "failure_type": "phone_invalid"}
                            )
                # queued only: the send cron delivers them, in its own worker
                messages._send()
        except Exception as err:  # noqa: BLE001 - traces must end in a state
            _logger.warning(
                "Marketing Automation: activity <%s> failed to send: %s", self.id, err
            )
            traces.action_set_error(_("Exception in Unimsg Marketing: %s", err))
            return self.env["marketing.trace"]

        cancelled = traces.filtered(lambda t: t.unimsg_message_id.state == "cancel")
        failed = traces.filtered(lambda t: t.unimsg_message_id.state == "error")
        done = traces - cancelled - failed
        cancelled.action_set_canceled(_("Message canceled"))
        failed.action_set_error(_("Message failed"))
        done.action_set_processed()
        return done

    def action_view_sent_unimsg(self):
        return self._action_view_documents_filtered_unimsg("sent")

    def action_view_delivered_unimsg(self):
        return self._action_view_documents_filtered_unimsg("delivered")

    def action_view_read_unimsg(self):
        return self._action_view_documents_filtered_unimsg("read")

    def action_view_clicked_unimsg(self):
        return self._action_view_documents_filtered_unimsg("clicked")

    def action_view_replied_unimsg(self):
        return self._action_view_documents_filtered_unimsg("replied")

    def _action_view_documents_filtered_unimsg(self, view_filter):
        """Participants of this activity whose message reached ``view_filter``.

        ``sent``/``delivered``/``read``/``replied`` follow the state ladder
        (``delivered`` includes ``read`` and ``replied``); ``clicked`` uses the
        click date; anything else gives no participant.
        """
        action = self.env["ir.actions.actions"]._for_xml_id(
            "marketing_automation.marketing_participants_action_mail"
        )
        if view_filter in STATE_LADDER:
            states = STATE_LADDER[STATE_LADDER.index(view_filter) :]
            traces = self.trace_ids.filtered(
                lambda t: t.unimsg_message_id.state in states
            )
        elif view_filter == "clicked":
            traces = self.trace_ids.filtered(
                lambda t: t.unimsg_message_id.links_click_datetime
            )
        else:
            traces = self.env["marketing.trace"]
        action.update(
            {
                "display_name": _(
                    "Participants of %(name)s (%(filter)s)",
                    name=self.name,
                    filter=view_filter,
                ),
                "domain": [("id", "in", traces.participant_id.ids)],
                "context": dict(self.env.context, create=False),
            }
        )
        return action
