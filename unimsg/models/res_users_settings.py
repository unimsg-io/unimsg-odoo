from odoo import fields, models

from odoo.addons.mail.tools.discuss import Store


class ResUsersSettings(models.Model):
    _inherit = "res.users.settings"

    is_discuss_sidebar_category_unimsg_open = fields.Boolean(
        string="Unimsg Category Open",
        default=True,
        help="If checked, the Unimsg category is open in the discuss sidebar",
    )
    unimsg_auto_open_chat_window = fields.Boolean(
        string="Open Unimsg Chats Automatically",
        default=True,
        help="Open a chat window when a customer writes on a unimsg channel. "
        "With several channels it can get noisy: switch it off to only get the "
        "counter and the notification.",
    )

    def _store_settings_fields(self, res: Store.FieldList):
        super()._store_settings_fields(res)
        res.attr("unimsg_auto_open_chat_window")
