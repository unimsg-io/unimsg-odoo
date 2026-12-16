from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SignSendRequest(models.TransientModel):
    _inherit = 'sign.send.request'

    is_unimsg_feature_enabled = fields.Boolean(compute="_compute_is_unimsg_feature_enabled")

    @api.depends('template_id')
    def _compute_is_unimsg_feature_enabled(self):
        """
        Checks if all required Unimsg templates are configured and approved.
        """
        self.is_unimsg_feature_enabled = self.env.company._check_if_unimsg_sign_is_enabled(check_if_approved=True)

    def send_via_unimsg(self):
        self.ensure_one()
        self._check_unimsg_requirements()
        request = self.with_context(send_channel='unimsg').create_request()
        return self._create_log_and_close(request)

    def _check_unimsg_requirements(self):
        signers = self.signer_ids.mapped('partner_id')
        if any(not signer.phone for signer in signers):
            raise UserError(_("All signers must have a phone number to send messages via Unimsg."))
