import json

from odoo import _, models


class PosOrder(models.Model):
    _inherit = "pos.order"

    def action_sent_receipt_on_unimsg(self, phone, ticket_image, basic_image=False):
        """Send the receipt image (and the invoice, if any) to ``phone``.

        Called by the POS receipt screen. Does nothing unless unimsg is enabled
        on the POS config with a receipt template and a phone was typed.
        """
        config = self.config_id
        if (
            not self
            or not config.unimsg_enabled
            or not config.unimsg_receipt_template_id
            or not phone
        ):
            return
        self.ensure_one()
        receipt = self.env["ir.attachment"].create(
            {
                "name": f"Receipt-{self.name}.jpg",
                "type": "binary",
                "datas": ticket_image,
                "res_model": "pos.order",
                "res_id": self.id,
                "mimetype": "image/jpeg",
            }
        )
        composer = self.env["unimsg.composer"].create(
            {
                "attachment_id": receipt.id,
                "phone": phone,
                "template_id": config.unimsg_receipt_template_id.id,
                "res_model": "pos.order",
                "res_ids": json.dumps(self.ids),
            }
        )
        composer._send_unimsg_template()
        self.mobile = phone
        if self.to_invoice and config.unimsg_invoice_template_id and self.account_move:
            invoice_composer = self.env["unimsg.composer"].create(
                {
                    "phone": phone,
                    "template_id": config.unimsg_invoice_template_id.id,
                    "res_model": "account.move",
                    "res_ids": json.dumps(self.account_move.ids),
                }
            )
            # the receipt is already sent: do not raise on misconfiguration
            invoice_composer._send_unimsg_template(force_send_by_cron=True)

    def _get_unimsg_safe_fields(self):
        return {"partner_id.name", "name", "company_id.name"}

    def action_send_unimsg(self):
        return {
            "name": _("Send Unimsg"),
            "view_mode": "form",
            "res_model": "unimsg.composer",
            "type": "ir.actions.act_window",
            "context": {"template_types": ["marketing"]},
            "target": "new",
        }
