from odoo import models

from odoo.addons.mail.tools.discuss import Store


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def _thread_to_store(self, store: Store, /, *, request_list=None, **kwargs):
        super()._thread_to_store(store, request_list=request_list, **kwargs)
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
