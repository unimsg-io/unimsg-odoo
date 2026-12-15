from odoo import api, fields, models


class UnimsgPreview(models.TransientModel):
    """Preview of a template, with the variant a text-only channel receives."""

    _name = "unimsg.preview"
    _description = "Preview template"

    template_id = fields.Many2one(comodel_name="unimsg.template", string="Templates")
    preview_unimsg = fields.Html(
        compute="_compute_preview_unimsg", string="Message Preview"
    )
    degraded_text = fields.Text(
        compute="_compute_preview_unimsg", string="Plain text variant"
    )

    @api.depends("template_id")
    def _compute_preview_unimsg(self):
        for record in self:
            template = record.template_id
            if template:
                record.preview_unimsg = self.env["ir.qweb"]._render(
                    "unimsg.template_message_preview",
                    template._get_preview_values(
                        template._get_formatted_body(demo_fallback=True)
                    ),
                )
                record.degraded_text = template._get_degraded_text()
            else:
                record.preview_unimsg = None
                record.degraded_text = False
