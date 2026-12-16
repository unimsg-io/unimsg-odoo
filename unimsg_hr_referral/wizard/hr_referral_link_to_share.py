from odoo import fields, models


class HrReferralLinkToShare(models.TransientModel):
    _inherit = "hr.referral.link.to.share"

    recipient = fields.Char(
        string="Recipient",
        help="Phone number of the person to message. This is a cold contact: "
        "the platform may limit how many new people you can reach.",
    )

    def _get_unimsg_safe_fields(self):
        return {"job_id.name", "job_id.company_id.name", "url", "recipient"}

    def _phone_get_number_fields(self):
        return ["recipient"]
