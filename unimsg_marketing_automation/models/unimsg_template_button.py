from odoo import fields, models


class UnimsgTemplateButton(models.Model):
    _inherit = "unimsg.template.button"

    url_type = fields.Selection(
        selection_add=[("tracked", "Tracked")], ondelete={"tracked": "set default"}
    )

    def _filter_dynamic_buttons(self):
        """A tracked button carries a generated suffix, like a dynamic one."""
        tracked = self.filtered(
            lambda b: b.button_type == "url" and b.url_type == "tracked"
        )
        return super()._filter_dynamic_buttons() + tracked
