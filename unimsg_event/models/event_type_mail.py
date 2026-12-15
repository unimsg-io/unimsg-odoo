from odoo import fields, models


class EventTypeMail(models.Model):
    _inherit = "event.type.mail"

    notification_type = fields.Selection(selection_add=[("unimsg", "Unimsg")])
    template_ref = fields.Reference(
        ondelete={"unimsg.template": "cascade"},
        selection_add=[("unimsg.template", "Unimsg")],
    )

    def _compute_notification_type(self):
        super()._compute_notification_type()
        unimsg = self.filtered(
            lambda s: s.template_ref and s.template_ref._name == "unimsg.template"
        )
        unimsg.notification_type = "unimsg"
