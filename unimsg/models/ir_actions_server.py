import json

from odoo import _, api, fields, models


class IrActionsServer(models.Model):
    """Add the *Send Unimsg message* option to server actions."""

    _inherit = "ir.actions.server"

    # inserted before the followers option
    state = fields.Selection(
        selection_add=[("unimsg", "Send Unimsg Message"), ("followers",)],
        ondelete={"unimsg": "cascade"},
    )
    unimsg_template_id = fields.Many2one(
        "unimsg.template",
        "Unimsg Template",
        compute="_compute_unimsg_template_id",
        ondelete="restrict",
        readonly=False,
        store=True,
        domain="[('model_id', '=', model_id), ('status', '=', 'approved')]",
    )

    def _name_depends(self):
        return [*super()._name_depends(), "unimsg_template_id"]

    def _generate_action_name(self):
        self.ensure_one()
        if self.state == "unimsg" and self.unimsg_template_id:
            return _(
                "Send %(template_name)s", template_name=self.unimsg_template_id.name
            )
        return super()._generate_action_name()

    @api.depends("model_id", "state")
    def _compute_unimsg_template_id(self):
        to_reset = self.filtered(
            lambda act: act.state != "unimsg"
            or (act.model_id != act.unimsg_template_id.model_id)
        )
        if to_reset:
            to_reset.unimsg_template_id = False

    def _run_action_unimsg_multi(self, eval_context=None):
        if not self.unimsg_template_id or self._is_recompute():
            return False
        records = eval_context.get("records") or eval_context.get("record")
        if not records:
            return False
        self.env["unimsg.composer"].create(
            {
                "res_ids": json.dumps(records.ids),
                "res_model": records._name,
                "template_id": self.unimsg_template_id.id,
            }
        )._send_unimsg_template(force_send_by_cron=True)
        return False
