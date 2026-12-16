from odoo import fields, models

UNIMSG_PLANNING_TEMPLATES = [
    "unimsg_template_schedule_published",
    "unimsg_template_open_shift_available",
    "unimsg_template_assigned_shift",
    "unimsg_template_shift_reassigned",
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _default_unimsg_planning_template(self, xmlid):
        # a new company is on no account yet, so it can only read a template without one
        template = self.env.ref(xmlid, raise_if_not_found=False)
        return template if template and not template.sudo().account_id else False

    planning_medium = fields.Selection([('mail', 'Email'), ('unimsg', 'Unimsg')], string="Send Planning", default='mail')
    unimsg_template_schedule_published = fields.Many2one('unimsg.template', string="Schedule Publishing Template", default=lambda self: self._default_unimsg_planning_template('unimsg_planning.unimsg_template_planning_schedule_published'))
    unimsg_template_open_shift_available = fields.Many2one('unimsg.template', string="Open Shift Template", default=lambda self: self._default_unimsg_planning_template('unimsg_planning.unimsg_template_planning_open_shift_available'))
    unimsg_template_assigned_shift = fields.Many2one('unimsg.template', string="Assigned Shift Template", default=lambda self: self._default_unimsg_planning_template('unimsg_planning.unimsg_template_planning_assigned_shift'))
    unimsg_template_shift_reassigned = fields.Many2one('unimsg.template', string="Shift Reassigned Template", default=lambda self: self._default_unimsg_planning_template('unimsg_planning.unimsg_template_planning_shift_reassigned'))
