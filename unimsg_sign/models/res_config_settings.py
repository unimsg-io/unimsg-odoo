from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    sign_unimsg_enabled = fields.Boolean(
        related='company_id.sign_unimsg_enabled',
        readonly=False,
    )

    sign_send_request_unimsg_template_id = fields.Many2one(
        related='company_id.sign_send_request_unimsg_template_id',
        readonly=False,
        help="Approved Unimsg template used to send signature requests."
    )

    request_completion_unimsg_template_id = fields.Many2one(
        related='company_id.request_completion_unimsg_template_id',
        readonly=False,
        help="Approved Unimsg template sent when a signature request is completed."
    )

    request_refusal_unimsg_template_id = fields.Many2one(
        related='company_id.request_refusal_unimsg_template_id',
        readonly=False,
        help="Approved Unimsg template sent when a signature request is refused."
    )
