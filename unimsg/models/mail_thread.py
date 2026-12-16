from odoo import models

from odoo.addons.mail.tools.discuss import Store


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def _store_thread_fields(self, res: Store.FieldList, *, request_list, **kwargs):
        super()._store_thread_fields(res, request_list=request_list, **kwargs)
        can_send = self.env["unimsg.template"]._can_use_unimsg(self._name)
        res.attr("canSendUnimsg", can_send)
