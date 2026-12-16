import logging
import mimetypes
import re

from markupsafe import Markup

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.safe_eval import safe_eval
from odoo.tools.urls import urljoin

from odoo.addons.unimsg.tools.lang_list import LANGUAGES, RTL_LANGUAGES
from odoo.addons.unimsg.tools.text_formatting import format_markup_to_html
from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi
from odoo.addons.unimsg.tools.unimsg_exception import UnimsgError

_logger = logging.getLogger(__name__)

LATITUDE_LONGITUDE_REGEX = (
    r"^[-+]?([1-8]?\d(\.\d+)?|90(\.0+)?),\s*"
    r"[-+]?(180(\.0+)?|((1[0-7]\d)|([1-9]?\d))(\.\d+)?)$"
)

COMMON_PHONE_SAFE_FIELDS = {
    "mobile",
    "phone",
    "phone_sanitized",
    "phone_sanitized.phone",
    "partner_id.phone",
    "x_studio_mobile",
    "x_studio_phone",
    "x_studio_partner_id.phone",
    "x_studio_partner_id.phone_sanitized",
}

# Extract the value of a variable: ``user_name`` or ``1`` out of ``{{user_name}}``.
TEMPLATE_VARIABLE_REGEX = r"{{([^{}]+)}}"
NAMED_VARIABLE_VALUE_REGEX = r"[a-z][a-z0-9_]*"
NAMED_VARIABLE_REGEX = r"{{" + NAMED_VARIABLE_VALUE_REGEX + r"}}"
NUMBER_VARIABLE_VALUE_REGEX = r"[1-9][0-9]*"
NUMBER_VARIABLE_REGEX = r"{{" + NUMBER_VARIABLE_VALUE_REGEX + r"}}"

TEMPLATE_NAME_RE = re.compile(r"^[a-z0-9_]{1,512}$")


class UnimsgTemplate(models.Model):
    """A message template, created here and reviewed by unimsg."""

    _name = "unimsg.template"
    _inherit = ["mail.thread"]
    _description = "Unimsg Template"
    _order = "sequence asc, write_date desc, id"

    @api.model
    def _get_default_account_id(self):
        first = self.env["unimsg.account"].search(
            [("allowed_company_ids", "in", self.env.companies.ids)], limit=1
        )
        return first.id if first else False

    name = fields.Char(string="Name", tracking=True)
    template_name = fields.Char(
        string="Template Name",
        compute="_compute_template_name",
        readonly=False,
        store=True,
        copy=False,
    )
    sequence = fields.Integer(required=True, default=0)
    active = fields.Boolean(default=True)

    account_id = fields.Many2one(
        comodel_name="unimsg.account",
        string="Account",
        compute="_compute_account_id",
        ondelete="cascade",
        precompute=True,
        readonly=False,
        store=True,
    )
    platform = fields.Selection(related="account_id.platform", store=True)
    template_uid = fields.Char(string="Unimsg Template ID", copy=False)
    error_msg = fields.Char(string="Error Message")
    review_note = fields.Char(string="Review Note", copy=False)

    model_id = fields.Many2one(
        string="Applies to",
        comodel_name="ir.model",
        default=lambda self: self.env["ir.model"]._get_id("res.partner"),
        ondelete="cascade",
        required=True,
        store=True,
        tracking=1,
    )
    model = fields.Char(
        string="Related Document Model",
        related="model_id.model",
        precompute=True,
        store=True,
        readonly=True,
    )
    use_default_recipient = fields.Boolean(
        string="Default Recipient",
        default=True,
        help="Send the message to the default recipient of the record (e.g. its "
        "partner). When disabled, set the phone field path yourself.",
    )
    phone_field = fields.Char(
        string="Phone Field",
        compute="_compute_phone_field",
        precompute=True,
        readonly=False,
        store=True,
    )
    lang_code = fields.Selection(
        string="Language", selection=LANGUAGES, default="en", required=True
    )
    template_type = fields.Selection(
        [
            ("authentication", "Authentication"),
            ("marketing", "Marketing"),
            ("utility", "Utility"),
        ],
        string="Category",
        default="marketing",
        tracking=True,
        required=True,
        help="Authentication - One-time passwords used to authenticate a "
        "transaction or login.\n"
        "Marketing - Promotions or information about your business, products or "
        "services. Or any message that isn't utility or authentication.\n"
        "Utility - Messages about a specific transaction, account, order or "
        "customer request.",
    )
    status = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending", "Pending"),
            ("in_appeal", "In Appeal"),
            ("approved", "Approved"),
            ("paused", "Paused"),
            ("disabled", "Disabled"),
            ("rejected", "Rejected"),
            ("pending_deletion", "Pending Deletion"),
            ("deleted", "Deleted"),
            ("limit_exceeded", "Limit Exceeded"),
        ],
        string="Status",
        default="draft",
        copy=False,
        tracking=True,
    )
    quality = fields.Selection(
        [("none", "None"), ("red", "Red"), ("yellow", "Yellow"), ("green", "Green")],
        string="Quality",
        default="none",
        copy=False,
        tracking=True,
    )
    allowed_user_ids = fields.Many2many(
        comodel_name="res.users", string="Users", domain=[("share", "=", False)]
    )

    body = fields.Text(string="Template body", tracking=True)
    header_type = fields.Selection(
        [
            ("none", "None"),
            ("text", "Text"),
            ("image", "Image"),
            ("video", "Video"),
            ("document", "Document"),
            ("location", "Location"),
        ],
        string="Header Type",
        default="none",
    )
    header_text = fields.Char(string="Template Header Text", size=60)
    header_attachment_id = fields.Many2one(
        "ir.attachment",
        string="Template Static Header",
        bypass_search_access=True,
        compute="_compute_header_attachment_id",
        readonly=False,
        store=True,
        copy=False,  # attachments are copied in ``copy_data``, never shared
    )
    footer_text = fields.Char(string="Footer Message")
    report_id = fields.Many2one(
        comodel_name="ir.actions.report",
        string="Report",
        compute="_compute_report_id",
        readonly=False,
        store=True,
        domain="[('model', '=', model)]",
        tracking=True,
    )
    variable_ids = fields.One2many(
        "unimsg.template.variable",
        "template_id",
        string="Template Variables",
        store=True,
        compute="_compute_variable_ids",
        precompute=True,
        readonly=False,
        copy=False,
    )
    button_ids = fields.One2many(
        "unimsg.template.button", "template_id", string="Buttons", copy=True
    )
    variable_type = fields.Selection(
        [("positional", "Number"), ("named", "Name")],
        string="Variable Type",
        default="positional",
        required=True,
        help="How variables are written in the template:\n"
        "- Number: {{1}}, {{2}}, ...\n"
        "- Name: {{customer_name}}, {{order_id}}, ...",
    )
    warning_message = fields.Text(compute="_compute_warning_message")
    header_warning = fields.Char(
        compute="_compute_header_warning",
        help="Why the media header may not reach the customer on this channel.",
    )

    messages_count = fields.Integer(
        string="Messages Count", compute="_compute_messages_count"
    )
    has_action = fields.Boolean(string="Has Action", compute="_compute_has_action")

    _unique_name_account_template = models.Constraint(
        'unique(template_name, lang_code, account_id)',
        "Duplicate template is not allowed for one unimsg account.",
    )

    # ------------------------------------------------------------
    # CONSTRAINTS
    # ------------------------------------------------------------

    @api.constrains("body", "variable_type")
    def _check_body_text(self):
        for template in self:
            body_variables = re.findall(TEMPLATE_VARIABLE_REGEX, template.body or "")
            if not body_variables:
                continue
            invalid = [
                var
                for var in body_variables
                if not template._is_valid_variable(var, with_braces=False)
            ]
            if invalid:
                raise ValidationError(
                    _(
                        'Invalid variables: %(variables)s\nVariable type "%(type)s" '
                        "expects format like %(expected)s.",
                        variables=", ".join("{{%s}}" % var for var in invalid),
                        type=dict(template._fields["variable_type"].selection).get(
                            template.variable_type
                        ),
                        expected=template._get_variable_format_example(),
                    )
                )
            if template.variable_type == "positional":
                template._check_positional_sequence(
                    sorted({int(var) for var in body_variables})
                )

    @api.constrains("header_text", "header_type", "variable_type")
    def _check_header_text(self):
        for tmpl in self.filtered(lambda t: t.header_type == "text"):
            header_variables = re.findall(TEMPLATE_VARIABLE_REGEX, tmpl.header_text or "")
            if not header_variables:
                continue
            if len(header_variables) > 1:
                raise ValidationError(
                    _("The Header Text must contain at most one variable.")
                )
            if tmpl.variable_type == "named":
                if not tmpl._is_valid_variable(header_variables[0], with_braces=False):
                    raise ValidationError(
                        _(
                            'Variable type "Name" expects placeholders like '
                            "{{customer_name}} in the header text."
                        )
                    )
            elif header_variables[0] != "1":
                raise ValidationError(
                    _(
                        'Variable type "Number" only supports {{1}} as a placeholder '
                        "in the header text."
                    )
                )

    @api.constrains("template_name")
    def _check_template_name(self):
        for tmpl in self.filtered("template_name"):
            if not TEMPLATE_NAME_RE.match(tmpl.template_name):
                raise ValidationError(
                    _(
                        "The template name may only contain lowercase letters, "
                        "digits and underscores."
                    )
                )

    @api.constrains("phone_field", "model", "use_default_recipient")
    def _check_phone_field(self):
        is_system = self.env.user.has_group("base.group_system")
        for tmpl in self.filtered(lambda t: t.phone_field and not t.use_default_recipient):
            model = self.env[tmpl.model]
            if not is_system:
                if not model.has_access("read"):
                    description = self.env["ir.model"]._get(tmpl.model).display_name
                    raise AccessError(
                        _("You can not select field of %(model)s.", model=description)
                    )
                if tmpl.phone_field not in set(model._unimsg_get_safe_phone_fields()):
                    raise AccessError(
                        _(
                            "You are not allowed to use %(field)s in phone field, "
                            "contact your administrator to configure it.",
                            field=tmpl.phone_field,
                        )
                    )
            try:
                model._find_value_from_field_path(tmpl.phone_field)
            except UserError as err:
                raise ValidationError(
                    _(
                        "'%(field)s' does not seem to be a valid field path on %(model)s",
                        field=tmpl.phone_field,
                        model=tmpl.model,
                    )
                ) from err

    @api.constrains("header_attachment_id", "header_type", "report_id")
    def _check_header_attachment_id(self):
        supported = self.env["unimsg.message"]._SUPPORTED_ATTACHMENT_TYPE
        for tmpl in self:
            attachment = tmpl.header_attachment_id
            if attachment:
                if tmpl.header_type not in ("image", "video", "document"):
                    raise ValidationError(
                        _(
                            "Only templates using media header types may have "
                            "header documents"
                        )
                    )
                if attachment.mimetype not in supported[tmpl.header_type]:
                    raise ValidationError(
                        _(
                            "File type %(file_type)s not supported for header type "
                            "%(header_type)s",
                            file_type=attachment.mimetype,
                            header_type=tmpl.header_type,
                        )
                    )
            elif tmpl.header_type == "document" and not tmpl.report_id:
                raise ValidationError(_("Header document or report is required"))
            elif tmpl.header_type in ("image", "video"):
                raise ValidationError(_("Header document is required"))

    @api.constrains("button_ids", "variable_ids")
    def _check_buttons(self):
        for tmpl in self:
            if len(tmpl.button_ids) > 10:
                raise ValidationError(_("Maximum 10 buttons allowed."))
            if len(tmpl.button_ids.filtered(lambda b: b.button_type == "url")) > 2:
                raise ValidationError(_("Maximum 2 URL buttons allowed."))
            if (
                len(tmpl.button_ids.filtered(lambda b: b.button_type == "phone_number"))
                > 1
            ):
                raise ValidationError(_("Maximum 1 Call Number button allowed."))

    @api.constrains("variable_ids", "variable_type")
    def _check_body_variables(self):
        for template in self:
            variables = template.variable_ids.filtered(lambda v: v.line_type == "body")
            if not variables:
                continue
            free_text = variables.filtered(lambda v: v.field_type == "free_text")
            if len(free_text) > 10:
                raise ValidationError(
                    _("Only 10 free text is allowed in body of template")
                )
            if template.variable_type == "positional":
                template._check_positional_sequence(
                    sorted(var._extract_variable_value() or 0 for var in variables)
                )

    def _check_positional_sequence(self, indices):
        """Raise unless ``indices`` is the sequence 1..n."""
        if indices and (indices[0] != 1 or indices[-1] != len(indices)):
            missing = (
                next(
                    (
                        i
                        for i in range(1, len(indices))
                        if indices[i - 1] + 1 != indices[i]
                    ),
                    0,
                )
                + 1
            )
            raise ValidationError(
                _(
                    "Body variables should start at 1 and not skip any number, "
                    "missing %d",
                    missing,
                )
            )

    @api.constrains("header_type", "variable_ids", "variable_type")
    def _check_header_variables(self):
        for template in self:
            location_vars = template.variable_ids.filtered(
                lambda v: v.line_type == "location"
            )
            text_vars = template.variable_ids.filtered(
                lambda v: v.line_type == "header"
            )
            if template.header_type == "location" and len(location_vars) != 4:
                raise ValidationError(
                    _(
                        'When using a "location" header, there should 4 location variables not %(count)d.',
                        count=len(location_vars),
                    )
                )
            if template.header_type != "location" and location_vars:
                raise ValidationError(
                    _(
                        'Location variables should only exist when a "location" header is selected.'
                    )
                )
            if len(text_vars) > 1:
                raise ValidationError(
                    _(
                        "There should be at most 1 variable in the header of the template."
                    )
                )
            if text_vars:
                if template.variable_type == "positional":
                    if text_vars._extract_variable_value() != 1:
                        raise ValidationError(
                            _("Free text variable in the header should be {{1}}")
                        )
                elif not template._is_valid_variable(text_vars.name):
                    raise ValidationError(
                        _(
                            "Free text variable in the header should be a valid "
                            "named placeholder like {{user_name}}"
                        )
                    )

    @api.constrains("model")
    def _check_model(self):
        for template in self:
            if (
                self.env["ir.actions.server"]
                .sudo()
                .search_count(
                    [
                        ("unimsg_template_id", "=", template.id),
                        ("model_name", "!=", template.model),
                    ]
                )
            ):
                raise UserError(
                    _(
                        "You cannot modify a template model when it is linked to server actions."
                    )
                )

    # ------------------------------------------------------------
    # COMPUTES / ONCHANGE
    # ------------------------------------------------------------

    @api.depends("model", "use_default_recipient")
    def _compute_phone_field(self):
        to_reset = self.filtered(lambda t: not t.model or t.use_default_recipient)
        if to_reset:
            to_reset.phone_field = False
        for template in self - to_reset:
            model = self.env[template.model]
            if template.phone_field:
                try:
                    model._find_value_from_field_path(template.phone_field)
                    continue
                except UserError:
                    pass
            if "phone" in model._fields:
                template.phone_field = "phone"

    @api.depends("header_type")
    def _compute_header_attachment_id(self):
        to_reset = self.filtered(
            lambda t: t.header_type not in ("image", "video", "document")
        )
        if to_reset:
            to_reset.header_attachment_id = False

    @api.depends("name", "status", "template_uid")
    def _compute_template_name(self):
        slugify = self.env["ir.http"]._slugify
        for template in self:
            if not template.template_name or (
                template.status == "draft" and not template.template_uid
            ):
                slug = re.sub(r"\W+", "_", slugify(template.name or "")).lower()
                slug = re.sub(r"[^a-z0-9_]", "", slug)
                template.template_name = slug or f"template_{template.id or 'new'}"

    @api.depends("header_type", "model")
    def _compute_report_id(self):
        """Reset when the header type or model changes (ill defined report)."""
        to_reset = self.filtered(
            lambda t: t.report_id.model != t.model or t.header_type != "document"
        )
        if to_reset:
            to_reset.report_id = False

    @api.depends("header_type", "header_text", "body", "variable_type")
    def _compute_variable_ids(self):
        for tmpl in self:
            to_delete = self.env["unimsg.template.variable"]
            to_create = []

            header_vars = tmpl._find_variables(tmpl.header_text)
            body_vars = set(tmpl._find_variables(tmpl.body))

            existing_header = tmpl.variable_ids.filtered(
                lambda v: v.line_type == "header"
            )
            header_vals = {
                "line_type": "header",
                "template_id": tmpl.id,
            }
            if header_vars and not existing_header:
                to_create.append({"name": header_vars[0], **header_vals})
            elif not header_vars and existing_header:
                to_delete += existing_header
            elif existing_header and existing_header.name != header_vars[0]:
                to_delete += existing_header
                to_create.append({"name": header_vars[0], **header_vals})

            existing_location = tmpl.variable_ids.filtered(
                lambda v: v.line_type == "location"
            )
            if tmpl.header_type == "location" and not existing_location:
                to_create += [
                    {"name": name, "line_type": "location", "template_id": tmpl.id}
                    for name in ("name", "address", "latitude", "longitude")
                ]
            elif tmpl.header_type != "location" and existing_location:
                to_delete += existing_location

            existing_body = tmpl.variable_ids.filtered(lambda v: v.line_type == "body")
            existing_names = existing_body.mapped("name")
            to_create += [
                {"name": name, "line_type": "body", "template_id": tmpl.id}
                for name in sorted(n for n in body_vars if n not in existing_names)
            ]
            to_delete += existing_body.filtered(lambda v: v.name not in body_vars)

            tmpl.variable_ids = [(3, rec.id) for rec in to_delete] + [
                (0, 0, vals) for vals in to_create
            ]

    @api.depends("button_ids")
    @api.depends(
        "header_type",
        "header_attachment_id.file_size",
        "account_id.platform_id.template_media_header",
        "account_id.platform_id.max_file_mb",
    )
    def _compute_header_warning(self):
        """Warn when a media header cannot be delivered as is on the channel."""
        for template in self:
            warning = False
            platform = template.account_id.platform_id
            if platform and template.header_type in ("image", "video", "document"):
                limit = platform.max_file_mb * 1024 * 1024
                if not platform.template_media_header:
                    warning = _(
                        "%(platform)s cannot carry a media header: it is sent as a "
                        "separate message after the text.",
                        platform=platform.name,
                    )
                elif limit and template.header_attachment_id.file_size > limit:
                    warning = _(
                        "The header file is larger than the %(limit)s MB that "
                        "%(platform)s accepts.",
                        limit=platform.max_file_mb,
                        platform=platform.name,
                    )
            template.header_warning = warning

    @api.depends(
        "button_ids.button_type", "button_ids.website_url", "button_ids.has_invalid_number"
    )
    def _compute_warning_message(self):
        for template in self:
            messages = []
            if any(
                button.button_type == "url"
                and (button.website_url or "").startswith("/")
                for button in template.button_ids
            ):
                messages.append(
                    _(
                        '- Button URL will be modified to include the domain. '
                        '(e.g., "/my_path" will be "https://mydomain.odoo.com/my_path")'
                    )
                )
            if any(template.button_ids.mapped("has_invalid_number")):
                messages.append(
                    _('- The phone number set in "Buttons" does not look correct.')
                )
            template.warning_message = "\n".join(messages)

    def _compute_account_id(self):
        """Default account, unless the template name is already used on it."""
        default_account_id = self._get_default_account_id()
        account_less = self.filtered(lambda t: not t.account_id)
        existing = set(
            self.env["unimsg.template"]
            .search(
                [
                    ("template_name", "in", account_less.mapped("template_name")),
                    ("account_id", "=", default_account_id),
                ]
            )
            .mapped("template_name")
        )
        for template in account_less:
            if template.template_name not in existing:
                template.account_id = default_account_id

    @api.depends("model_id")
    def _compute_has_action(self):
        for tmpl in self:
            action = (
                self.env["ir.actions.act_window"]
                .sudo()
                .search(
                    [
                        ("res_model", "=", "unimsg.composer"),
                        ("binding_model_id", "=", tmpl.model_id.id),
                    ],
                    limit=1,
                )
            )
            tmpl.has_action = bool(action)

    def _compute_messages_count(self):
        counts = dict(
            self.env["unimsg.message"]._read_group(
                [("template_id", "in", self.ids)], ["template_id"], ["__count"]
            )
        )
        for tmpl in self:
            tmpl.messages_count = counts.get(tmpl, 0)

    @api.depends("active", "name", "status", "account_id.name")
    def _compute_display_name(self):
        for template in self:
            if not template.name:
                template.display_name = ""
                continue
            display_name = template.name
            if template.account_id.name:
                display_name = _(
                    "%(template_name)s [%(account_name)s]",
                    template_name=display_name,
                    account_name=template.account_id.name,
                )
            if not template.active:
                display_name = _("%s (Archived)", display_name)
            elif template.status != "approved":
                display_name = _("%s (Draft)", display_name)
            template.display_name = display_name

    @api.onchange("header_type")
    def _onchange_header_type(self):
        not_text = self.filtered(lambda t: t.header_type != "text")
        if not_text:
            not_text.header_text = False

    @api.onchange("account_id")
    def _onchange_account_id(self):
        """Avoid carrying remote data when changing account."""
        self.status = "draft"
        self.quality = "none"
        self.template_uid = False

    # ------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("model_id"):
                vals["model"] = (
                    self.env["ir.model"].sudo().browse(vals["model_id"]).model
                )
        records = super().create(vals_list)
        records.variable_ids._check_field_name()
        records._link_header_attachment()
        return records

    def write(self, vals):
        if vals.get("model_id"):
            vals["model"] = self.env["ir.model"].sudo().browse(vals["model_id"]).model
        res = super().write(vals)
        if "model_id" in vals:
            self.variable_ids._check_field_name()
        if "header_attachment_id" in vals:
            self._link_header_attachment()
        return res

    def _link_header_attachment(self):
        """Make each template own its header attachment.

        An attachment belongs to a single record: a free one is taken over, one
        already owned elsewhere is copied.
        """
        for tmpl in self.filtered("header_attachment_id"):
            attachment = tmpl.header_attachment_id
            if attachment.res_model == tmpl._name and attachment.res_id == tmpl.id:
                continue
            if not attachment.res_id and attachment.res_model in (False, tmpl._name):
                attachment.write({"res_id": tmpl.id, "res_model": tmpl._name})
            else:
                tmpl.header_attachment_id = attachment.copy(
                    {"res_id": tmpl.id, "res_model": tmpl._name, "res_field": False}
                )

    def copy_data(self, default=None):
        default = {} if default is None else default
        values_list = super().copy_data(default=default)
        for values, template in zip(values_list, self):
            if not values.get("name"):
                values["name"] = _("Unnamed (copy)")
            if not values.get("template_name"):
                values["template_name"] = f"{template.template_name}_copy"
            if not values.get("header_attachment_id") and template.header_attachment_id:
                # create() copies it when it already belongs to another record
                values["header_attachment_id"] = template.header_attachment_id.id
            if template.variable_ids:
                commands = values.get("variable_ids", []) + [
                    (
                        0,
                        0,
                        {
                            "button_id": False,
                            "demo_value": variable.demo_value,
                            "field_name": variable.field_name,
                            "field_type": variable.field_type,
                            "line_type": variable.line_type,
                            "name": variable.name,
                        },
                    )
                    for variable in template.variable_ids
                    if not variable.button_id
                ]
                if commands:
                    values["variable_ids"] = commands
        return values_list

    # ------------------------------------------------------------
    # REGISTER (SUBMIT) A TEMPLATE
    # ------------------------------------------------------------

    def _get_template_head_component(self, file_handle):
        """Return the HEADER component, or None."""
        if self.header_type == "none":
            return None
        component = {"type": "HEADER", "format": self.header_type.upper()}
        if self.header_type == "text" and self.header_text:
            component["text"] = self.header_text
            params = self.variable_ids.filtered(lambda v: v.line_type == "header")[:1]
            if params and self.variable_type == "named":
                component["example"] = {
                    "header_text_named_params": [
                        {
                            "param_name": params._extract_variable_value(),
                            "example": params.demo_value,
                        }
                    ]
                }
            elif params:
                component["example"] = {"header_text": params.mapped("demo_value")}
        elif self.header_type in ["image", "video", "document"]:
            component["example"] = {"header_handle": [file_handle]}
        return component

    def _get_template_body_component(self):
        """Return the BODY component, or None."""
        if not self.body:
            return None
        component = {"type": "BODY", "text": self.body}
        params = self.variable_ids.filtered(lambda v: v.line_type == "body")
        if params:
            params = self._sort_body_variables(params)
            if self.variable_type == "named":
                component["example"] = {
                    "body_text_named_params": [
                        {
                            "param_name": var._extract_variable_value(),
                            "example": var.demo_value,
                        }
                        for var in params
                    ]
                }
            else:
                component["example"] = {"body_text": [params.mapped("demo_value")]}
        return component

    def _get_template_button_component(self):
        """Return the BUTTONS component, or None."""
        if not self.button_ids:
            return None
        buttons = []
        for button in self.button_ids:
            data = {"type": button.button_type.upper(), "text": button.name}
            if button.button_type == "url":
                data.update(self._get_url_button_data(button))
            elif button.button_type == "phone_number":
                data["phone_number"] = button.call_number
            buttons.append(data)
        return {"type": "BUTTONS", "buttons": buttons}

    def _get_url_button_data(self, button):
        url = button.website_url or ""
        if url.startswith("/"):
            url = urljoin(button.get_base_url(), url)
        data = {"url": url}
        if button.url_type == "dynamic":
            data["url"] += "{{1}}"
            data["example"] = button.variable_ids[0].demo_value
        return data

    def _get_template_footer_component(self):
        if not self.footer_text:
            return None
        return {"type": "FOOTER", "text": self.footer_text}

    def _get_sample_record(self):
        return self.env[self.model].search([], limit=1)

    def _build_submit_payload(self, file_handle=False) -> dict:
        """Return the JSON body of the create/update template call."""
        components = [self._get_template_body_component()]
        components += [
            comp
            for comp in (
                self._get_template_head_component(file_handle),
                self._get_template_button_component(),
                self._get_template_footer_component(),
            )
            if comp
        ]
        payload = {
            "name": self.template_name,
            "language": self.lang_code,
            "category": self.template_type.upper(),
            "components": components,
        }
        if self.variable_type == "named":
            payload["parameter_format"] = "named"
        return payload

    def button_submit_template(self):
        """Register the template on unimsg (rules-based review)."""
        self.ensure_one()
        if not self.template_type:
            raise ValidationError(_("Template category is missing"))
        api = UnimsgApi(self.account_id)
        attachment = False
        if self.header_type in ("image", "video", "document"):
            if self.header_type == "document" and self.report_id:
                record = self._get_sample_record()
                if not record:
                    raise ValidationError(
                        _(
                            "There is no record for preparing demo pdf in model %(model)s",
                            model=self.model_id.name,
                        )
                    )
                attachment = self._generate_attachment_from_report(record)
            else:
                attachment = self.header_attachment_id
            if not attachment:
                raise ValidationError(_("Header Document is missing"))
        file_handle = False
        try:
            if attachment:
                file_handle = api.upload_template_sample(attachment)
            payload = self._build_submit_payload(file_handle)
            if self.template_uid:
                api.update_template(self.template_uid, payload)
                self.write({"status": "pending", "error_msg": False})
            else:
                response = api.create_template(payload)
                self.write(
                    {
                        "template_uid": response["id"],
                        "status": self._remote_status(response["status"]) or "pending",
                        "error_msg": False,
                    }
                )
        except UnimsgError as err:
            raise UserError(str(err)) from err

    # ------------------------------------------------------------
    # SYNC
    # ------------------------------------------------------------

    def button_sync_template(self):
        """Refresh this template from unimsg."""
        self.ensure_one()
        try:
            response = UnimsgApi(self.account_id).get_template(self.template_uid)
        except UnimsgError as err:
            raise ValidationError(str(err)) from err
        if response.get("id"):
            self._update_template_from_response(response)
        return {"type": "ir.actions.client", "tag": "reload"}

    # Meta states that are not ours: they all mean "usable, but watch it".
    _REMOTE_STATUS_ALIASES = {"flagged": "approved", "reinstated": "approved"}

    @api.model
    def _remote_status(self, value):
        """Return the ``status`` selection value of a remote status, or False.

        unimsg (and Meta) may send states this module does not model; they must
        be ignored, not crash the webhook or the poll.
        """
        status = (value or "").lower()
        status = self._REMOTE_STATUS_ALIASES.get(status, status)
        if status in dict(self._fields["status"].selection):
            return status
        _logger.warning("unimsg: unknown template status %r ignored", value)
        return False

    @api.model
    def _remote_category(self, value):
        """Return the ``template_type`` selection value of a remote category."""
        category = (value or "").lower()
        if category in dict(self._fields["template_type"].selection):
            return category
        _logger.warning("unimsg: unknown template category %r ignored", value)
        return False

    @api.model
    def _remote_quality(self, value):
        """Return the ``quality`` selection value of a remote quality score."""
        score = (value or "unknown").lower()
        score = "none" if score == "unknown" else score
        return score if score in dict(self._fields["quality"].selection) else "none"

    @api.model
    def _create_template_from_response(self, remote, account):
        vals = self._get_template_vals_from_response(remote, account)
        vals["variable_ids"] = [Command.create(var) for var in vals["variable_ids"]]
        for button in vals["button_ids"]:
            button["variable_ids"] = [
                Command.create(var) for var in button["variable_ids"]
            ]
        vals["button_ids"] = [Command.create(button) for button in vals["button_ids"]]
        attachment_vals = vals.pop("header_attachment_vals")
        if attachment_vals:
            vals["header_attachment_id"] = (
                self.env["ir.attachment"].create(attachment_vals).id
            )
        return vals

    def _get_additional_button_values(self, button):
        """Hook for bridge modules (e.g. tracked URL buttons)."""
        return {}

    def _update_template_from_response(self, remote):
        self.ensure_one()
        update_fields = (
            "body",
            "header_type",
            "header_text",
            "footer_text",
            "lang_code",
            "template_type",
            "status",
            "quality",
            "variable_type",
        )
        vals = self._get_template_vals_from_response(remote, self.account_id)
        update_vals = {name: vals[name] for name in update_fields}
        update_vals["review_note"] = vals.get("review_note", False)

        # keep the Odoo-specific variable mapping (fields, free text)
        commands = []
        existing = {(v.name, v.line_type): v.id for v in self.variable_ids}
        for variable in vals["variable_ids"]:
            if not existing.pop((variable["name"], variable["line_type"]), False):
                commands.append(Command.create(variable))
        commands.extend(Command.delete(rec_id) for rec_id in existing.values())
        update_vals["variable_ids"] = commands

        for button in vals["button_ids"]:
            button["variable_ids"] = [
                Command.create(var) for var in button["variable_ids"]
            ]
            button.update(self._get_additional_button_values(button))
        update_vals["button_ids"] = [Command.clear()] + [
            Command.create(button) for button in vals["button_ids"]
        ]
        if not self.header_attachment_id or self.header_type != vals["header_type"]:
            attachment_vals = vals["header_attachment_vals"]
            update_vals["header_attachment_id"] = (
                self.env["ir.attachment"].create(attachment_vals).id
                if attachment_vals
                else False
            )
        self.write(update_vals)

    def _get_template_vals_from_response(self, remote, account):
        """Translate a Graph template into field values (x2many as dicts)."""
        vals = {
            "body": False,
            "button_ids": [],
            "footer_text": False,
            "header_text": False,
            "header_attachment_vals": False,
            "header_type": "none",
            "lang_code": remote["language"],
            "name": remote["name"].replace("_", " ").title(),
            "quality": self._remote_quality(
                (remote.get("quality_score") or {}).get("score")
            ),
            "status": self._remote_status(remote["status"]) or "pending",
            "template_name": remote["name"],
            "template_type": self._remote_category(remote["category"]) or "marketing",
            "variable_ids": [],
            "variable_type": "positional",
            "account_id": account.id,
            "template_uid": str(remote["id"]),
            "review_note": remote.get("rejected_reason") or False,
        }
        for component in remote.get("components", []):
            kind = component["type"]
            if kind == "HEADER":
                self._parse_header_component(component, vals, account)
            elif kind == "BODY":
                vals["body"] = component["text"]
                example = component.get("example") or {}
                if named := example.get("body_text_named_params"):
                    vals["variable_type"] = "named"
                    for param in named:
                        vals["variable_ids"].append(
                            {
                                "name": "{{%s}}" % param["param_name"],
                                "demo_value": param["example"],
                                "line_type": "body",
                            }
                        )
                else:
                    for index, value in enumerate((example.get("body_text") or [[]])[0]):
                        vals["variable_ids"].append(
                            {
                                "name": "{{%s}}" % (index + 1),
                                "demo_value": value,
                                "line_type": "body",
                            }
                        )
            elif kind == "FOOTER":
                vals["footer_text"] = component["text"]
            elif kind == "BUTTONS":
                for index, button in enumerate(component["buttons"]):
                    if button["type"] not in ("URL", "PHONE_NUMBER", "QUICK_REPLY"):
                        continue
                    example = button.get("example") or []
                    if isinstance(example, str):
                        example = [example]
                    button_vals = {
                        "sequence": index,
                        "name": button["text"],
                        "button_type": button["type"].lower(),
                        "call_number": button.get("phone_number"),
                        "website_url": (button.get("url") or "").replace("{{1}}", "")
                        or None,
                        "url_type": "dynamic" if example else "static",
                        "variable_ids": [
                            {
                                "name": "{{%s}}" % (i + 1),
                                "demo_value": value,
                                "line_type": "button",
                            }
                            for i, value in enumerate(example)
                        ],
                    }
                    vals["button_ids"].append(button_vals)
        return vals

    def _parse_header_component(self, component, vals, account):
        header_format = component["format"]
        vals["header_type"] = header_format.lower()
        if header_format == "TEXT":
            vals["header_text"] = component["text"]
            example = component.get("example") or {}
            if named := example.get("header_text_named_params"):
                vals["variable_type"] = "named"
                for param in named:
                    vals["variable_ids"].append(
                        {
                            "name": "{{%s}}" % param["param_name"],
                            "demo_value": param["example"],
                            "line_type": "header",
                        }
                    )
            else:
                for index, value in enumerate(example.get("header_text", [])):
                    vals["variable_ids"].append(
                        {
                            "name": "{{%s}}" % (index + 1),
                            "demo_value": value,
                            "line_type": "header",
                        }
                    )
        elif header_format == "LOCATION":
            for name in ("name", "address", "latitude", "longitude"):
                vals["variable_ids"].append({"name": name, "line_type": "location"})
        elif header_format in ("IMAGE", "VIDEO", "DOCUMENT"):
            handle = ((component.get("example") or {}).get("header_handle") or [False])[
                0
            ]
            data = mimetype = False
            if handle:
                try:
                    data, mimetype = UnimsgApi(account).download_sample(handle)
                except UnimsgError:
                    data = False
            if not data:
                data = b"AAAA"
                mimetype = {
                    "IMAGE": "image/jpeg",
                    "VIDEO": "video/mp4",
                    "DOCUMENT": "application/pdf",
                }[header_format]
            extension = mimetypes.guess_extension((mimetype or "").split(";")[0]) or ""
            vals["header_attachment_vals"] = {
                "name": f"{vals['template_name']}{extension}",
                "res_model": self._name,
                "res_id": self.ids[0] if self else False,
                "raw": data,
                "mimetype": (mimetype or "").split(";")[0],
            }

    @api.model
    def _cron_poll_pending(self):
        """Poll pending templates: review is asynchronous and rules-based."""
        for template in self.search(
            [("status", "=", "pending"), ("template_uid", "!=", False)]
        ):
            try:
                with self.env.cr.savepoint():
                    remote = UnimsgApi(template.account_id).get_template(
                        template.template_uid
                    )
                    if remote.get("status"):
                        template._apply_remote_status(remote)
            except UnimsgError:
                continue
            except Exception:  # noqa: BLE001 - one template must not stop the poll
                _logger.exception("unimsg: polling template %s failed", template.id)

    def _apply_remote_status(self, remote):
        """Write status/category/quality of a remote template only."""
        self.ensure_one()
        status = self._remote_status(remote["status"])
        if not status:
            return
        vals = {"status": status}
        if self._remote_category(remote.get("category")):
            vals["template_type"] = self._remote_category(remote["category"])
        if remote.get("rejected_reason"):
            vals["review_note"] = remote["rejected_reason"]
        self.write(vals)
        if vals["status"] == "rejected":
            self.message_post(
                body=_("Your Template has been rejected.")
                + (
                    Markup("<br/>") + _("Reason : %s", remote["rejected_reason"])
                    if remote.get("rejected_reason")
                    else ""
                )
            )

    @api.model
    def _process_webhook(self, field, value):
        """Apply a template webhook (status / quality / category)."""
        uid = value.get("message_template_id")
        template = (
            self.sudo()
            .with_context(active_test=False)
            .search([("template_uid", "=", str(uid))], limit=1)
        )
        if not template:
            return False
        if field == "message_template_status_update":
            status = self._remote_status(value.get("event"))
            if not status:
                return False
            template.write({"status": status})
            if status == "rejected":
                body = _("Your Template has been rejected.")
                description = (value.get("other_info") or {}).get(
                    "description"
                ) or value.get("reason")
                if description:
                    body += Markup("<br/>") + _("Reason : %s", description)
                    template.review_note = description
                template.message_post(body=body)
        elif field == "message_template_quality_update":
            template.write(
                {"quality": self._remote_quality(value.get("new_quality_score"))}
            )
        elif field == "template_category_update":
            category = self._remote_category(value.get("new_category"))
            if category:
                template.write({"template_type": category})
        return True

    # ------------------------------------------------------------
    # SEND A TEMPLATE
    # ------------------------------------------------------------

    def _get_header_component(self, free_text_json, variables_value, attachment):
        """Header component of a template message."""
        header = []
        header_type = self.header_type
        header_var = self.variable_ids.filtered(lambda v: v.line_type == "header")[:1]
        if header_type == "text" and header_var:
            value = (
                (free_text_json or {}).get("header_text")
                or variables_value.get(f"header-{header_var.name}")
                or " "
            )
            parameter = {"type": "text", "text": value}
            if self.variable_type == "named":
                parameter["parameter_name"] = header_var._extract_variable_value()
            header = {"type": "header", "parameters": [parameter]}
        elif header_type in ["image", "video", "document"]:
            if not self.account_id.platform_id.template_media_header:
                # the channel cannot carry it: sent apart by the message (D15)
                return header
            header = {
                "type": "header",
                "parameters": [
                    self.env["unimsg.message"]._prepare_attachment_vals(
                        attachment, self.account_id
                    )
                ],
            }
        elif header_type == "location":
            header = {
                "type": "header",
                "parameters": [self._prepare_location_vals(variables_value)],
            }
        return header

    def _prepare_location_vals(self, variables_value):
        self._check_location_latitude_longitude(
            variables_value.get("location-latitude"),
            variables_value.get("location-longitude"),
        )
        return {
            "type": "location",
            "location": {
                "name": variables_value.get("location-name"),
                "address": variables_value.get("location-address"),
                "latitude": variables_value.get("location-latitude"),
                "longitude": variables_value.get("location-longitude"),
            },
        }

    def _get_body_component(self, free_text_json, variables_value):
        """Body component: positional ``{{n}}`` parameters."""
        body_variables = self.variable_ids.filtered(lambda v: v.line_type == "body")
        if not body_variables:
            return None
        parameters = []
        free_text_count = 1
        for var in self._sort_body_variables(body_variables):
            free_value = (
                var.field_type == "free_text"
                and (free_text_json or {}).get(f"free_text_{free_text_count}")
                or False
            )
            parameter = {
                "type": "text",
                "text": free_value
                or variables_value.get(f"{var.line_type}-{var.name}")
                or " ",
            }
            if self.variable_type == "named":
                parameter["parameter_name"] = var._extract_variable_value()
            parameters.append(parameter)
            if var.field_type == "free_text":
                free_text_count += 1
        return {"type": "body", "parameters": parameters}

    def _get_button_components(self, free_text_json, variables_value):
        """URL-button suffix components."""
        components = []
        if not self.variable_ids:
            return components
        dynamic = self.button_ids._filter_dynamic_buttons().sorted(lambda b: b.sequence)
        positions = {button: index for index, button in enumerate(self.button_ids)}
        free_index = 1
        for button in dynamic:
            variable = button.variable_ids[0]
            if variable.field_type == "free_text":
                value = (free_text_json or {}).get(
                    f"button_dynamic_url_{free_index}"
                ) or " "
                free_index += 1
            else:
                value = variables_value.get(f"button-{button.name}") or " "
            value = value.replace(button.website_url, "").lstrip("/")
            components.append(
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": positions.get(button),
                    "parameters": [{"type": "text", "text": value}],
                }
            )
        return components

    def _get_send_template_vals(self, record, message):
        """Return ``(template payload, attachment)`` for a message."""
        self.ensure_one()
        free_text_json = message.free_text_json
        attachment = message.mail_message_id.attachment_ids
        variables_value = self.variable_ids._get_variables_value(record)
        if not attachment and self.report_id:
            attachment = self._generate_attachment_from_report(record)
        if not attachment and self.header_attachment_id:
            attachment = self.header_attachment_id
        components = []
        header = self._get_header_component(free_text_json, variables_value, attachment)
        body = self._get_body_component(free_text_json, variables_value)
        buttons = self._get_button_components(free_text_json, variables_value)
        if header:
            components.append(header)
        if body:
            components.append(body)
        components.extend(buttons)
        vals = {"name": self.template_name, "language": {"code": self.lang_code}}
        if components:
            vals["components"] = components
        return vals, attachment

    # ------------------------------------------------------------
    # ACTIONS
    # ------------------------------------------------------------

    def button_reset_to_draft(self):
        for tmpl in self:
            tmpl.write({"status": "draft"})

    def action_open_messages(self):
        self.ensure_one()
        return {
            "name": _(
                "Message Statistics Of %(template_name)s", template_name=self.name
            ),
            "view_mode": "list,form,graph",
            "res_model": "unimsg.message",
            "domain": [("template_id", "=", self.id)],
            "type": "ir.actions.act_window",
        }

    def button_create_action(self):
        """Create the bulk-send action bound to the template model."""
        self.check_access("write")
        actions = (
            self.env["ir.actions.act_window"]
            .sudo()
            .search(
                [
                    ("res_model", "=", "unimsg.composer"),
                    ("binding_model_id", "in", self.model_id.ids),
                ]
            )
        )
        return (
            self.env["ir.actions.act_window"]
            .sudo()
            .create(
                [
                    {
                        "binding_model_id": model.id,
                        "name": _("Unimsg Message"),
                        "res_model": "unimsg.composer",
                        "target": "new",
                        "type": "ir.actions.act_window",
                        "view_mode": "form",
                    }
                    for model in (self.model_id - actions.binding_model_id)
                ]
            )
        )

    def button_delete_action(self):
        self.check_access("write")
        self.env["ir.actions.act_window"].sudo().search(
            [
                ("res_model", "=", "unimsg.composer"),
                ("binding_model_id", "in", self.model_id.ids),
            ]
        ).unlink()

    def _generate_attachment_from_report(self, record=False):
        """Render the report of the template as an attachment."""
        if record and self.header_type == "document" and self.report_id:
            content, report_format = self.report_id._render_qweb_pdf(
                self.report_id, record.id
            )
            if self.report_id.print_report_name:
                report_name = (
                    safe_eval(self.report_id.print_report_name, {"object": record})
                    + "."
                    + report_format
                )
            else:
                report_name = self.display_name + "." + report_format
            return self.env["ir.attachment"].create(
                {"name": report_name, "raw": content, "mimetype": "application/pdf"}
            )
        return self.env["ir.attachment"]

    def _check_location_latitude_longitude(self, latitude, longitude):
        if not re.match(LATITUDE_LONGITUDE_REGEX, f"{latitude}, {longitude}"):
            raise ValidationError(
                _(
                    "Location Latitude and Longitude %(latitude)s / %(longitude)s is not in proper format.",
                    latitude=latitude,
                    longitude=longitude,
                )
            )

    # ------------------------------------------------------------
    # RENDERING
    # ------------------------------------------------------------

    def _get_formatted_body(self, demo_fallback=False, variable_values=None):
        """Body (and bold header) with the variables substituted."""
        self.ensure_one()
        variable_values = variable_values or {}
        header = ""
        if self.header_type == "text" and self.header_text:
            header = self.header_text
            header_vars = self.variable_ids.filtered(lambda v: v.line_type == "header")
            if header_vars:
                name = header_vars[0].name
                fallback = header_vars[0].demo_value if demo_fallback else " "
                header = header.replace(
                    name, variable_values.get(f"header-{name}", fallback)
                )
        body = self.body or ""
        for var in self.variable_ids.filtered(lambda v: v.line_type == "body"):
            fallback = var.demo_value if demo_fallback else " "
            body = body.replace(
                var.name, variable_values.get(f"{var.line_type}-{var.name}", fallback)
            )
        return format_markup_to_html(f"*{header}*\n\n{body}" if header else body)

    def _get_degraded_text(self, demo_fallback=True):
        """Plain text a channel without markup/buttons support receives."""
        self.ensure_one()
        from odoo.tools import html2plaintext

        text = html2plaintext(self._get_formatted_body(demo_fallback=demo_fallback))
        lines = [text.strip()]
        if self.footer_text:
            lines.append(self.footer_text)
        for index, button in enumerate(self.button_ids, 1):
            suffix = f": {button.website_url}" if button.button_type == "url" else ""
            lines.append(f"[{index}] {button.name}{suffix}")
        return "\n".join(lines)

    def _get_preview_values(self, body, platform=None) -> dict:
        """Values of the ``unimsg.template_message_preview`` QWeb template.

        Args:
            body: rendered body (HTML) of the message.
            platform: channel the preview is drawn for (background and bubble
                style follow it); defaults to the platform of the template.
        """
        self.ensure_one()
        return {
            "body": body,
            "buttons": self.button_ids,
            "header_type": self.header_type,
            "footer_text": self.footer_text,
            "language_direction": "rtl" if self._is_rtl() else "ltr",
            "platform": platform or self.platform or "other",
        }

    def _is_rtl(self) -> bool:
        self.ensure_one()
        return self.lang_code.split("_")[0] in RTL_LANGUAGES

    # ------------------------------------------------------------
    # TOOLS
    # ------------------------------------------------------------

    @api.model
    def _can_use_unimsg(self, model_name):
        if not self.has_access("read"):
            return False
        return self.env.user.has_group("unimsg.group_unimsg_admin") or bool(
            self._find_default_for_model(model_name)
        )

    @api.model
    def _find_default_for_model(self, model_name, account=None):
        """First approved template of ``model_name`` the user may send.

        Args:
            model_name: technical name of the document model.
            account: optional ``unimsg.account`` the template must belong to.
        """
        domain = [
            ("model", "=", model_name),
            ("status", "=", "approved"),
            "|",
            ("allowed_user_ids", "=", False),
            ("allowed_user_ids", "in", self.env.user.ids),
        ]
        if account:
            domain.append(("account_id", "=", account.id))
        return self.search(domain, limit=1)

    def _find_variables(self, text):
        """Placeholders (with braces) of the current variable type found in text."""
        self.ensure_one()
        return re.findall(self._get_variable_regex(), text or "")

    def _get_variable_format_example(self):
        self.ensure_one()
        if self.variable_type == "named":
            return "{{customer_name}}, {{order_id}}, ..."
        return "{{1}}, {{2}}, ..."

    def _get_variable_regex(self, with_braces=True):
        self.ensure_one()
        if self.variable_type == "named":
            return NAMED_VARIABLE_REGEX if with_braces else NAMED_VARIABLE_VALUE_REGEX
        return NUMBER_VARIABLE_REGEX if with_braces else NUMBER_VARIABLE_VALUE_REGEX

    def _is_valid_variable(self, variable, with_braces=True):
        self.ensure_one()
        return bool(
            re.fullmatch(self._get_variable_regex(with_braces=with_braces), variable)
        )

    def _sort_body_variables(self, variables):
        """Body variables in the order Meta expects their values.

        Named variables follow their first appearance in the body, positional
        ones their number.
        """
        self.ensure_one()
        if self.variable_type == "named":
            body = self.body or ""
            return variables.sorted(key=lambda v: body.find(v.name))
        return variables.sorted(key=lambda v: v._extract_variable_value() or 0)

    def get_template_demo_values(self):
        """Demo values used as placeholders in the composer free-text fields.

        Returns:
            dict: ``{"free_text_1": demo, "header_text_1": demo, ...}``.
        """
        self.ensure_one()
        demo_values = {}
        if self.header_type == "text":
            header_variable = next(
                (
                    v
                    for v in self.variable_ids
                    if v.line_type == "header" and v.field_type == "free_text"
                ),
                None,
            )
            if header_variable:
                demo_values["header_text_1"] = header_variable.demo_value
        body_variables = self._sort_body_variables(
            self.variable_ids.filtered(
                lambda v: v.line_type == "body" and v.field_type == "free_text"
            )
        )
        for index, variable in enumerate(body_variables, start=1):
            demo_values[f"free_text_{index}"] = variable.demo_value
        button_variables = self.variable_ids.filtered(
            lambda v: v.line_type == "button" and v.field_type == "free_text"
        ).sorted(key=lambda v: v.button_id.sequence)
        for index, variable in enumerate(button_variables, start=1):
            demo_values[f"button_dynamic_url_{index}"] = variable.demo_value
        return demo_values
