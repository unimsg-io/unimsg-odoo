from odoo import fields, models


class EventRegistration(models.Model):
    _inherit = "event.registration"

    date_tz = fields.Selection(related="event_id.date_tz")

    def _unimsg_get_portal_url(self):
        """Event page when ``website_event`` is installed (introspected)."""
        self.ensure_one()
        if "website_url" in self.event_id._fields and self.event_id.website_url:
            return self.event_id.website_url
        return super()._unimsg_get_portal_url()

    def _unimsg_get_responsible(
        self, related_message=False, related_record=False, unimsg_account=False
    ):
        if self.event_user_id:
            return self.event_user_id
        return super()._unimsg_get_responsible(
            related_message, related_record, unimsg_account
        )

    def _get_unimsg_safe_fields(self):
        return {
            "name",
            "event_id.name",
            "event_id.organizer_id.name",
            "event_date_range",
            "event_id.user_id.name",
            "event_id.user_id.mobile",
            "event_id.address_id.city",
            "event_id.address_id.name",
            "event_id.address_id.contact_address_complete",
            "event_id.address_id.partner_latitude",
            "event_id.address_id.partner_longitude",
        }
