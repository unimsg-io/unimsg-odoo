from odoo import api, fields, models


class ResUsers(models.Model):
    """Expose the unimsg Discuss setting on the user preferences."""

    _inherit = "res.users"

    unimsg_auto_open_chat_window = fields.Boolean(
        string="Open Unimsg Chats Automatically",
        compute="_compute_unimsg_auto_open_chat_window",
        inverse="_inverse_unimsg_auto_open_chat_window",
        user_writeable=True,
        help="Open a chat window when a customer writes on a unimsg channel.",
    )

    @api.depends_context("uid")
    def _compute_unimsg_auto_open_chat_window(self):
        settings = self.env["res.users.settings"].sudo()
        for user in self:
            record = settings.search([("user_id", "=", user.id)], limit=1)
            user.unimsg_auto_open_chat_window = (
                record.unimsg_auto_open_chat_window if record else True
            )

    def _inverse_unimsg_auto_open_chat_window(self):
        for user in self:
            settings = (
                self.env["res.users.settings"].sudo()._find_or_create_for_user(user)
            )
            settings.unimsg_auto_open_chat_window = user.unimsg_auto_open_chat_window
