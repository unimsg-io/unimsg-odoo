import json

from odoo import _, api, models
from odoo.exceptions import UserError, ValidationError


class AccountFollowupReport(models.AbstractModel):
    _inherit = "account.followup.report"

    @api.model
    def _send_unimsg(
        self, partner, unimsg_composer=None, followup_line=None, **kwargs
    ):
        """Send the follow-up to the customer through unimsg."""
        if not unimsg_composer:
            if not followup_line:
                raise ValidationError(
                    _("unimsg_composer and followup_line cannot both be None")
                )

            unimsg_composer = self.env["unimsg.composer"].create(
                {
                    "res_ids": json.dumps(partner.ids),
                    "res_model": "res.partner",
                    "phone": partner._get_followup_unimsg_number(),
                    "template_id": followup_line.unimsg_template_id.id,
                }
            )
        if not unimsg_composer.phone:
            raise UserError(_("A phone number is required to use Unimsg"))
        if not unimsg_composer.template_id:
            raise UserError(_("A template is required to use Unimsg"))

        unimsg_composer._send_unimsg_template()
