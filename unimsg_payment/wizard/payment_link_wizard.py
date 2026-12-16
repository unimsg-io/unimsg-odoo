from odoo import api, fields, models
from odoo.tools import format_amount


class PaymentLinkWizard(models.TransientModel):
    _inherit = "payment.link.wizard"

    can_send_unimsg = fields.Boolean(
        string="Can Send Unimsg", compute="_compute_can_send_unimsg"
    )

    @api.depends("res_model")
    @api.depends_context("uid")
    def _compute_can_send_unimsg(self):
        self.can_send_unimsg = self.env["unimsg.template"]._can_use_unimsg(
            "payment.link.wizard"
        )

    def action_send_unimsg(self):
        """Open the unimsg composer on this (transient) wizard.

        The composer reads ``active_model``/``active_id``, not ``default_res_*``.
        """
        self.ensure_one()
        record = self.env[self.res_model].browse(self.res_id)
        if "message_ids" in record._fields:
            record._message_log(
                body=self.env._(
                    "Payment link of %s has been generated for unimsg",
                    format_amount(self.env, self.amount, self.currency_id),
                )
            )
        return {
            "type": "ir.actions.act_window",
            "res_model": "unimsg.composer",
            "view_mode": "form",
            "target": "new",
            "context": {"active_model": self._name, "active_id": self.id},
        }

    def _get_unimsg_safe_fields(self):
        return {
            "partner_id.name",
            "currency_id.symbol",
            "amount",
            "company_id.name",
            "description",
            "link",
        }
