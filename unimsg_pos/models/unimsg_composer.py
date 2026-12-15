from odoo import _, models


class UnimsgComposer(models.TransientModel):
    _inherit = "unimsg.composer"

    def _send_unimsg_template(self, force_send_by_cron=False):
        res = super()._send_unimsg_template(force_send_by_cron=force_send_by_cron)
        if len(res) and self.res_model == "pos.order":
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Unimsg messages triggered successfully!"),
                    "type": "success",
                    "next": {"type": "ir.actions.act_window_close"},
                },
            }
        return res
