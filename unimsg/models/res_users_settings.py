from odoo import fields, models


class ResUsersSettings(models.Model):
    _inherit = "res.users.settings"

    is_discuss_sidebar_category_unimsg_open = fields.Boolean(
        string="Unimsg Category Open",
        default=True,
        help="If checked, the Unimsg category is open in the discuss sidebar",
    )
