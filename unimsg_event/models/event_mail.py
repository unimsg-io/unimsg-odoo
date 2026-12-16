import logging

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class EventMail(models.Model):
    _inherit = "event.mail"

    notification_type = fields.Selection(selection_add=[("unimsg", "Unimsg")])
    template_ref = fields.Reference(
        ondelete={"unimsg.template": "cascade"},
        selection_add=[("unimsg.template", "Unimsg")],
    )

    @api.constrains("template_ref")
    def _check_unimsg_template_phone_field(self):
        for record in self:
            if (
                record.notification_type == "unimsg"
                and not (
                    record.template_ref.phone_field
                    or record.template_ref.use_default_recipient
                )
            ):
                raise ValidationError(
                    _(
                        "Unimsg templates in events require either using default "
                        "recipients or setting a phone field."
                    )
                )

    def _compute_notification_type(self):
        super()._compute_notification_type()
        unimsg = self.filtered(
            lambda s: s.template_ref and s.template_ref._name == "unimsg.template"
        )
        unimsg.notification_type = "unimsg"

    def _execute_event_based_for_registrations(self, registrations):
        if self.notification_type == "unimsg":
            self._send_unimsg(registrations)
        return super()._execute_event_based_for_registrations(registrations)

    def _filter_template_ref(self):
        """Also drop schedulers whose Unimsg template is not approved."""
        valid = super()._filter_template_ref()
        invalid = valid.filtered(
            lambda s: s.notification_type == "unimsg"
            and s.template_ref.status != "approved"
        )
        for scheduler in invalid:
            _logger.warning(
                "Cannot process scheduler %s (event %s - ID %s) as it refers to "
                "unimsg template %s (ID %s) that is not approved",
                scheduler.id,
                scheduler.event_id.name,
                scheduler.event_id.id,
                scheduler.template_ref.name,
                scheduler.template_ref.id,
            )
        return valid - invalid

    def _filter_unimsg_template_ref(self):
        """Schedulers with an existing, approved template."""
        return self._filter_template_ref()

    def _template_model_by_notification_type(self):
        info = super()._template_model_by_notification_type()
        info["unimsg"] = "unimsg.template"
        return info

    def _send_unimsg(self, registrations):
        """Send the scheduler template to the attendees, queued by cron."""
        self.ensure_one()
        self.env["unimsg.composer"].with_context(active_ids=registrations.ids).create(
            {
                "res_model": "event.registration",
                "template_id": self.template_ref.id,
            }
        )._send_unimsg_template(force_send_by_cron=True)
