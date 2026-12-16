from odoo import models


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    def _prepare_lead_create_values(self, partner, key):
        values = super()._prepare_lead_create_values(partner, key)
        if self.channel_type == "unimsg":
            utm = self.env["utm.mixin"]
            values["source_id"] = utm._utm_ref("unimsg_crm.utm_source_unimsg").id
            values["medium_id"] = utm._utm_ref("utm.utm_medium_messaging").id
            if self.unimsg_partner_id and not values.get("partner_id"):
                values["partner_id"] = self.unimsg_partner_id.id
            if self.unimsg_account_id:
                account = self.unimsg_account_id
                values["utm_reference"] = f"{account._name},{account.id}"
        return values
