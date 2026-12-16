import logging

from odoo import models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class PosOrder(models.Model):
    _inherit = "pos.order"

    def action_pos_order_paid(self):
        res = super().action_pos_order_paid()
        template = self.preset_id.unimsg_receipt_template_id
        if self.source in ("mobile", "kiosk") and self.mobile and template:
            try:
                self.action_sent_receipt_on_unimsg(self.mobile, template=template)
            except (ValidationError, UserError) as e:
                _logger.warning(
                    "Error while sending unimsg receipt for self order %s : %s",
                    self.name,
                    e.args[0],
                )
        return res
