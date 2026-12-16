from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pos_unimsg_enabled = fields.Boolean(
        related="pos_config_id.unimsg_enabled", readonly=False
    )
    pos_unimsg_receipt_template_id = fields.Many2one(
        "unimsg.template",
        related="pos_config_id.unimsg_receipt_template_id",
        readonly=False,
    )
    pos_unimsg_invoice_template_id = fields.Many2one(
        "unimsg.template",
        related="pos_config_id.unimsg_invoice_template_id",
        readonly=False,
    )

    @api.constrains("pos_unimsg_receipt_template_id")
    def _check_unimsg_receipt_template(self):
        for record in self:
            template = record.pos_unimsg_receipt_template_id
            if template:
                if template.header_type != "image":
                    raise ValidationError(
                        _("The receipt template must have an Image header type.")
                    )
                if not (template.phone_field or template.use_default_recipient):
                    raise ValidationError(
                        _(
                            "The receipt template must use the default recipient "
                            "or have a phone field."
                        )
                    )

    @api.constrains("pos_unimsg_invoice_template_id")
    def _check_unimsg_invoice_template(self):
        for record in self:
            template = record.pos_unimsg_invoice_template_id
            if template and not (template.phone_field or template.use_default_recipient):
                raise ValidationError(
                    _(
                        "The invoice template must use the default recipient "
                        "or have a phone field."
                    )
                )
