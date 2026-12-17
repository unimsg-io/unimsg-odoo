from odoo import models

from odoo.addons.mail.tools.discuss import Store


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def _thread_to_store(self, store: Store, fields, *, request_list=None):
        super()._thread_to_store(store, fields, request_list=request_list)
        if request_list:
            store.add(
                self,
                {
                    "canSendUnimsg": self.env["unimsg.template"]._can_use_unimsg(
                        self._name
                    )
                },
                as_thread=True,
            )
