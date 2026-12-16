import json

from odoo import _, models


class PosOrder(models.Model):
    _inherit = "pos.order"

    def _get_unimsg_receipt_template(self):
        """Receipt template of the POS config, if unimsg is enabled on it."""
        if self.config_id.unimsg_enabled:
            return self.config_id.unimsg_receipt_template_id
        return self.env["unimsg.template"]

    def action_sent_receipt_on_unimsg(self, phone, template=None):
        """Send the receipt image (and the invoice, if any) to ``phone``.

        Called by the POS receipt popup. Does nothing unless a receipt template
        is available (``template`` or the enabled POS config's one) and a phone
        was typed. The ticket image is generated here. With an explicit
        ``template`` the invoice is not sent.
        """
        self.ensure_one()
        config = self.config_id
        receipt_template = template or self._get_unimsg_receipt_template()
        if not receipt_template or not phone:
            return
        receipt = self.env["ir.attachment"].create(
            {
                "name": f"Receipt-{self.name}.jpg",
                "type": "binary",
                "raw": self.order_receipt_generate_image(),
                "res_model": "pos.order",
                "res_id": self.id,
                "mimetype": "image/jpeg",
            }
        )
        composer = self.env["unimsg.composer"].create(
            {
                "attachment_id": receipt.id,
                "phone": phone,
                "template_id": receipt_template.id,
                "res_model": "pos.order",
                "res_ids": json.dumps(self.ids),
            }
        )
        composer._send_unimsg_template()
        self.mobile = phone
        if (
            not template
            and self.to_invoice
            and config.unimsg_invoice_template_id
            and self.account_move
        ):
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
