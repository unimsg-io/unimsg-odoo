from odoo import fields, models

from odoo.addons.mail.tools.discuss import Store


class ResUsersSettings(models.Model):
    _inherit = "res.users.settings"

    unimsg_auto_open_chat_window = fields.Boolean(
        string="Open Unimsg Chats Automatically",
        default=True,
        help="Open a chat window when a customer writes on a unimsg channel. "
        "With several channels it can get noisy: switch it off to only get the "
        "counter and the notification.",
    )

    def _unimsg_platforms(self):
        """Keys of the platforms the user has an account for (archived ones too).

        The Discuss sidebar shows one tab per platform listed here.
        """
        # not sudo: the multi-company rule of the accounts applies to the user
        accounts = self.env["unimsg.account"].sudo(False).with_context(active_test=False)
        return sorted(platform for (platform,) in accounts._read_group([], ["platform"]))

    def _store_settings_fields(self, res: Store.FieldList):
        super()._store_settings_fields(res)
        res.attr("unimsg_auto_open_chat_window")
        res.attr("unimsg_platforms", lambda settings: settings._unimsg_platforms())
