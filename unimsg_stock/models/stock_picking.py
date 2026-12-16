import json

from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _get_unimsg_safe_fields(self) -> set:
        """Fields a non-admin template author may use."""
        return {"partner_id.name", "name", "company_id.name"}

    def _send_confirmation_email(self):
        super()._send_confirmation_email()
        # Sudo as the user has not always the right to read this unimsg template.
        pickings = self.filtered(
            lambda picking: picking.company_id._get_text_validation("unimsg")
            and picking.picking_type_id.code == "outgoing"
            and picking.company_id.sudo().stock_confirmation_unimsg_template_id
        )
        grouped = pickings.grouped(
            lambda p: p.company_id.sudo().stock_confirmation_unimsg_template_id
        )
        for template, template_pickings in grouped.items():
            # Remove 'active_model' to prevent an incorrect 'res_model' in the
            # composer's default_get, as the picking might be opened from another
            # action like stock_picking_type_action.
            context = self.env.context.copy()
            context.pop("active_model", None)
            self.env["unimsg.composer"].with_context(context).create(
                {
                    "batch_mode": len(template_pickings) > 1,
                    "res_model": template_pickings._name,
                    "res_ids": json.dumps(template_pickings.ids),
                    "template_id": template.id,
                }
            )._send_unimsg_template(force_send_by_cron=True)
