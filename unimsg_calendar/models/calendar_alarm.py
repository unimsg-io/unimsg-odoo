from odoo import api, fields, models


class CalendarAlarm(models.Model):
    _inherit = "calendar.alarm"

    alarm_type = fields.Selection(
        selection_add=[("unimsg", "Unimsg Message")],
        ondelete={"unimsg": "set default"},
    )
    unimsg_template_id = fields.Many2one(
        "unimsg.template",
        string="Unimsg Template",
        domain=[("model", "=", "calendar.attendee"), ("status", "=", "approved")],
        compute="_compute_unimsg_template_id",
        readonly=False,
        store=True,
        help="Template used to render unimsg reminder content.",
    )

    @api.depends("alarm_type")
    def _compute_unimsg_template_id(self):
        self.filtered(lambda a: a.alarm_type != "unimsg").unimsg_template_id = False
