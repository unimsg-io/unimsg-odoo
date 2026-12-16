from urllib.parse import urlsplit

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.urls import urljoin

from odoo.addons.phone_validation.tools import phone_validation


class UnimsgTemplateButton(models.Model):
    """A button of a template: URL (static/dynamic), call number, quick reply."""

    _name = "unimsg.template.button"
    _description = "Unimsg Template Button"
    _order = "sequence,id"

    sequence = fields.Integer()
    name = fields.Char(string="Button Text", copy=True)
    template_id = fields.Many2one(
        comodel_name="unimsg.template",
        required=True,
        index=True,
        ondelete="cascade",
    )
    button_type = fields.Selection(
        [
            ("url", "Visit Website"),
            ("phone_number", "Call Number"),
            ("quick_reply", "Quick Reply"),
        ],
        string="Type",
        required=True,
        default="quick_reply",
    )
    url_type = fields.Selection(
        [("static", "Static"), ("dynamic", "Dynamic")],
        string="Url Type",
        default="static",
    )
    website_url = fields.Char(string="Website URL")
    call_number = fields.Char(string="Call Number")
    has_invalid_number = fields.Boolean(compute="_compute_has_invalid_number")
    variable_ids = fields.One2many(
        "unimsg.template.variable",
        "button_id",
        compute="_compute_variable_ids",
        precompute=True,
        store=True,
        copy=True,
    )

    _unique_name_per_template = models.Constraint(
        "UNIQUE(name, template_id)",
        "Button names must be unique in a given template",
    )

    @api.constrains("name")
    def _check_name(self):
        if self.filtered(lambda b: b.name and len(b.name) > 25):
            raise ValidationError(_("Button Text cannot exceed 25 characters."))

    @api.depends("button_type", "call_number")
    def _compute_has_invalid_number(self):
        for button in self:
            invalid = False
            if button.button_type == "phone_number" and button.call_number:
                try:
                    phone_validation.phone_format(button.call_number, False, False)
                except UserError:
                    country = self.env.user.country_id or self.env.company.country_id
                    if country:
                        try:
                            phone_validation.phone_format(
                                button.call_number, country.code, country.phone_code
                            )
                        except UserError:
                            invalid = True
            button.has_invalid_number = invalid

    def _get_button_variable_vals(self, button):
        return {
            "demo_value": (button.website_url or "") + "???",
            "line_type": "button",
            "name": button.name,
            "template_id": button.template_id.id,
        }

    def _filter_dynamic_buttons(self):
        """Return the URL buttons whose suffix is a variable."""
        return self.filtered(
            lambda b: b.button_type == "url" and b.url_type == "dynamic"
        )

    @api.depends("button_type", "url_type", "website_url", "name")
    def _compute_variable_ids(self):
        dynamic = self._filter_dynamic_buttons()
        to_clear = self - dynamic
        for button in dynamic:
            if button.variable_ids:
                button.variable_ids = [
                    (
                        1,
                        button.variable_ids[0].id,
                        self._get_button_variable_vals(button),
                    )
                ]
            else:
                button.variable_ids = [(0, 0, self._get_button_variable_vals(button))]
        if to_clear:
            to_clear.variable_ids = [(5, 0)]

    @api.constrains("variable_ids", "url_type")
    def _check_variable_ids(self):
        for button in self:
            if len(button.variable_ids) > 1:
                raise ValidationError(_("Buttons may only contain one placeholder."))
            # bridges extend ``_filter_dynamic_buttons`` (e.g. tracked urls)
            is_dynamic = bool(button._filter_dynamic_buttons())
            if button.variable_ids and not is_dynamic:
                raise ValidationError(_("Only dynamic urls may have a placeholder."))
            if is_dynamic and not button.variable_ids:
                raise ValidationError(_("All dynamic urls must have a placeholder."))

    @api.onchange("website_url")
    def _onchange_website_url(self):
        if not self.website_url:
            return
        if self.website_url.startswith("/"):
            base_url = self.get_base_url()
            if base_url and "localhost" not in base_url:
                self.website_url = urljoin(base_url, self.website_url)
        elif not urlsplit(self.website_url).scheme:
            self.website_url = f"https://{self.website_url}"
