from odoo import _, models


class HrJob(models.Model):
    _inherit = "hr.job"

    def action_open_unimsg_composer(self):
        """Open the unimsg composer on a fresh referral link wizard."""
        self.ensure_one()
        link_to_share = self.env["hr.referral.link.to.share"].create(
            {"job_id": self.id, "channel": "direct"}
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "unimsg.composer",
            "view_mode": "form",
            "name": _("Share Job By Unimsg"),
            "target": "new",
            "context": {
                "active_id": link_to_share.id,
                "active_model": link_to_share._name,
            },
        }
