from odoo import _, api, models
from odoo.exceptions import ValidationError


class BaseAutomation(models.Model):
    _inherit = "base.automation"

    @api.constrains("trigger", "action_server_ids")
    def _check_trigger_state(self):
        """Refuse *Send Unimsg Message* on deletion, like the mail actions.

        The message is queued and sent later from the record: once the record
        is deleted there is nothing left to build the message from.
        """
        super()._check_trigger_state()
        for rule in self:
            if rule.trigger == "on_unlink" and rule.action_server_ids.filtered(
                lambda action: action.state == "unimsg"
            ):
                raise ValidationError(
                    _(
                        "A Unimsg message cannot be sent when deleting records, as "
                        "there are no more records to build the message from!"
                    )
                )
