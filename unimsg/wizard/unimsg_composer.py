import json
import logging
import re

from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError

_logger = logging.getLogger(__name__)


class UnimsgComposer(models.TransientModel):
    """Send a template to one or several records."""

    _name = "unimsg.composer"
    _description = "Send Unimsg Wizard"

    def _raise_no_template_error(self, res_model):
        """Tell the user no approved template exists for ``res_model``."""
        if self.env.user.has_group("unimsg.group_unimsg_admin"):
            raise RedirectWarning(
                _("No approved Unimsg Templates are available for this model."),
                self.env.ref("unimsg.unimsg_template_action").id,
                _("Configure Templates"),
                {"search_default_model": res_model},
            )
        raise ValidationError(
            _("No approved Unimsg Templates are available for this model.")
        )

    @api.model
    def default_get(self, fields_list):
        result = super().default_get(fields_list)
        context = self.env.context
        if (
            "template_id" in fields_list or "res_model" in fields_list
        ) and context.get("active_model"):
            result["res_model"] = context["active_model"]
            template = self.env["unimsg.template"]._find_default_for_model(
                result["res_model"], account=self._default_account()
            )
            if template and not result.get("template_id"):
                result["template_id"] = template.id
            elif not template and not result.get("template_id"):
                self._raise_no_template_error(result["res_model"])
        if context.get("active_ids") or context.get("active_id"):
            result["res_ids"] = json.dumps(
                context.get("active_ids") or [context.get("active_id")]
            )
        if context.get("active_ids") and len(context["active_ids"]) > 1:
            result["batch_mode"] = True
        return result

    @api.model
    def _default_account(self):
        """Account preselected through ``default_account_id`` or None."""
        account_id = self.env.context.get("default_account_id")
        return self.env["unimsg.account"].browse(account_id) if account_id else None

    # documents
    attachment_id = fields.Many2one("ir.attachment", index=True)
    res_ids = fields.Char("Document IDs", required=True)
    res_model = fields.Char("Document Model Name", required=True)
    batch_mode = fields.Boolean("Is Multiple Records")

    # account
    account_id = fields.Many2one(
        comodel_name="unimsg.account",
        string="Account",
        compute="_compute_account_id",
        store=True,
        precompute=True,
        readonly=False,
        required=True,
        help="Channel account the message is sent from. Only accounts you can "
        "use for this document type are listed.",
    )
    available_account_ids = fields.Many2many(
        comodel_name="unimsg.account",
        compute="_compute_available_account_ids",
        string="Available accounts",
    )

    # content
    phone = fields.Char(
        string="Phone", compute="_compute_number", readonly=False, store=True
    )
    invalid_phone_number_count = fields.Integer(
        compute="_compute_invalid_phone_number_count"
    )
    template_id = fields.Many2one(
        comodel_name="unimsg.template",
        string="Template",
        domain="[('model', '=', res_model), ('status', '=', 'approved'),"
        " ('account_id', '=', account_id)]",
    )
    preview_unimsg = fields.Html(
        compute="_compute_preview_unimsg", string="Message Preview"
    )

    # free texts
    number_of_free_text = fields.Integer(compute="_compute_number_of_free_text")
    number_of_free_text_button = fields.Integer(
        compute="_compute_number_of_free_text_button"
    )
    is_header_free_text = fields.Boolean(compute="_compute_is_header_free_text")
    is_button_dynamic = fields.Boolean(compute="_compute_is_button_dynamic")
    header_text_1 = fields.Char(
        string="Header Free Text", compute="_compute_free_text", store=True
    )
    free_text_1 = fields.Char(
        string="Free Text 1", compute="_compute_free_text", store=True
    )
    free_text_2 = fields.Char(
        string="Free Text 2", compute="_compute_free_text", store=True
    )
    free_text_3 = fields.Char(
        string="Free Text 3", compute="_compute_free_text", store=True
    )
    free_text_4 = fields.Char(
        string="Free Text 4", compute="_compute_free_text", store=True
    )
    free_text_5 = fields.Char(
        string="Free Text 5", compute="_compute_free_text", store=True
    )
    free_text_6 = fields.Char(
        string="Free Text 6", compute="_compute_free_text", store=True
    )
    free_text_7 = fields.Char(
        string="Free Text 7", compute="_compute_free_text", store=True
    )
    free_text_8 = fields.Char(
        string="Free Text 8", compute="_compute_free_text", store=True
    )
    free_text_9 = fields.Char(
        string="Free Text 9", compute="_compute_free_text", store=True
    )
    free_text_10 = fields.Char(
        string="Free Text 10", compute="_compute_free_text", store=True
    )
    button_dynamic_url_1 = fields.Char(
        string="Button Url 1", compute="_compute_button_dynamic_url", store=True
    )
    button_dynamic_url_2 = fields.Char(
        string="Button Url 2", compute="_compute_button_dynamic_url", store=True
    )

    # ------------------------------------------------------------
    # VALIDATION
    # ------------------------------------------------------------

    def _check_dynamic_button_placeholders(self):
        """Check typed button URLs start with the right URL and replaced ``???``."""
        self.ensure_one()
        errors = []
        buttons = (
            self.template_id.button_ids._filter_dynamic_buttons()
            .sorted("sequence")
            .filtered(lambda b: b.variable_ids.field_type == "free_text")
        )
        for button, value in zip(
            buttons, [self.button_dynamic_url_1, self.button_dynamic_url_2]
        ):
            # tracked links are generated, never typed
            if button.url_type != "dynamic":
                continue
            if not value or not value.startswith(button.website_url):
                errors.append(
                    _(
                        "Button URL %(input_url)s must start with %(original_url)s, only replace the placeholder.",
                        input_url=value or "",
                        original_url=button.website_url,
                    )
                )
            elif (
                value.replace(button.website_url, "") == "???"
                or value == button.website_url
            ):
                errors.append(
                    _(
                        "You must replace the placeholder in dynamic urls: %(input_url)s",
                        input_url=value,
                    )
                )
        if errors:
            raise ValidationError("\n".join(errors))

    # ------------------------------------------------------------
    # ACCOUNT
    # ------------------------------------------------------------

    def _get_available_templates(self):
        """Approved templates of this document type the user may send."""
        self.ensure_one()
        domain = [("model", "=", self.res_model), ("status", "=", "approved")]
        template_types = self.env.context.get("template_types")
        if template_types:
            domain.append(("template_type", "in", template_types))
        return self.env["unimsg.template"].search(domain)

    @api.depends("res_model")
    @api.depends_context("uid", "template_types")
    def _compute_available_account_ids(self):
        """Accounts the user can read (company rule) with a usable template."""
        for composer in self:
            composer.available_account_ids = (
                composer._get_available_templates().account_id
                if composer.res_model
                else self.env["unimsg.account"]
            )

    @api.depends("template_id", "res_model")
    def _compute_account_id(self):
        """The account follows the template; kept while the template is empty."""
        for composer in self:
            if composer.template_id.account_id:
                composer.account_id = composer.template_id.account_id
            elif not composer.account_id:
                composer.account_id = composer.available_account_ids[:1]

    @api.onchange("account_id")
    def _onchange_account_id(self):
        """Pick a template of the new account when the current one is not."""
        for composer in self:
            if composer.template_id.account_id != composer.account_id:
                composer.template_id = self.env[
                    "unimsg.template"
                ]._find_default_for_model(
                    composer.res_model, account=composer.account_id
                )

    def _check_account_access(self):
        """The selected account must be usable by the user and own the template."""
        self.ensure_one()
        if self.account_id.id not in self.available_account_ids.ids:
            raise ValidationError(
                _("You cannot send messages from the selected account.")
            )
        if self.template_id.account_id != self.account_id:
            raise ValidationError(
                _(
                    "The template %(template)s does not belong to the account "
                    "%(account)s.",
                    template=self.template_id.display_name,
                    account=self.account_id.display_name,
                )
            )

    # ------------------------------------------------------------
    # COMPUTES
    # ------------------------------------------------------------

    @api.depends("template_id")
    @api.depends_context("default_phone")
    def _compute_number(self):
        """Number to contact: single mode editable, batch mode informative."""
        for composer in self:
            template = composer.template_id
            records = self.env[composer.res_model].browse(composer._get_res_ids())
            numbers = []
            use_default_recipient = template.use_default_recipient
            recipients_info = (
                records[:12]._phone_get_recipients_info()
                if use_default_recipient
                else {}
            )
            for record in records[:12]:
                if use_default_recipient:
                    if number := recipients_info[record.id]["number"]:
                        numbers.append(number)
                elif template.phone_field:
                    try:
                        numbers.append(
                            record._find_value_from_field_path(template.phone_field)
                        )
                    except UserError as err:
                        raise ValidationError(
                            _(
                                "Template %(template_name)s holds a wrong configuration for 'phone field'\n%(error_msg)s",
                                template_name=template.name,
                                error_msg=err.args[0],
                            )
                        ) from err
            if not composer.batch_mode:
                phone = self.env.context.get("default_phone")
                if not phone:
                    phone = numbers[0] if numbers and numbers[0] else composer.phone
            elif not numbers:
                phone = False
            else:
                other_count = len(records) - len(numbers)
                phone = ", ".join(self._extract_digits(num) for num in numbers if num)
                if other_count:
                    phone += _(", ... (%s Others)", other_count)
            composer.phone = phone

    @api.depends("phone", "batch_mode")
    def _compute_invalid_phone_number_count(self):
        for composer in self:
            records = composer._get_active_records()
            template = composer.template_id
            if composer.batch_mode:
                use_default_recipient = template.use_default_recipient
                recipients_info = (
                    records._phone_get_recipients_info() if use_default_recipient else {}
                )
                count = 0
                for rec in records:
                    if use_default_recipient:
                        # already sanitized (E164)
                        valid = recipients_info[rec.id]["sanitized"]
                    elif template.phone_field:
                        valid = rec._unimsg_phone_format(fpath=template.phone_field)
                    else:
                        valid = False
                    count += not valid
            elif composer.phone:
                count = 0 if records._unimsg_phone_format(number=composer.phone) else 1
            else:
                count = 1
            composer.invalid_phone_number_count = count

    @api.depends(lambda self: self._get_free_text_fields() + ["account_id"])
    def _compute_preview_unimsg(self):
        for record in self:
            rec = record._get_active_records()
            if record.template_id and rec:
                record.preview_unimsg = self.env["ir.qweb"]._render(
                    "unimsg.template_message_preview",
                    record.template_id._get_preview_values(
                        record._get_html_preview_unimsg(rec=rec[0]),
                        platform=record.account_id.platform,
                    ),
                )
            else:
                record.preview_unimsg = None

    @api.depends("template_id")
    def _compute_number_of_free_text_button(self):
        for rec in self:
            rec.number_of_free_text_button = len(
                rec.template_id.variable_ids.filtered(
                    lambda v: v.field_type == "free_text" and v.line_type == "button"
                )
            )

    @api.depends("template_id")
    def _compute_number_of_free_text(self):
        for rec in self:
            rec.number_of_free_text = len(
                rec.template_id.variable_ids.filtered(
                    lambda v: v.field_type == "free_text" and v.line_type == "body"
                )
            )

    @api.depends("template_id")
    def _compute_is_header_free_text(self):
        for rec in self:
            rec.is_header_free_text = bool(
                rec.template_id.variable_ids.filtered(
                    lambda v: v.field_type == "free_text" and v.line_type == "header"
                )
            )

    @api.depends("template_id")
    def _compute_is_button_dynamic(self):
        for rec in self:
            rec.is_button_dynamic = bool(
                rec.template_id.variable_ids.filtered(
                    lambda v: v.field_type == "free_text" and v.line_type == "button"
                )
            )

    @api.depends("template_id")
    def _compute_button_dynamic_url(self):
        for rec in self:
            buttons = (
                rec.template_id.button_ids._filter_dynamic_buttons()
                .sorted("sequence")
                .filtered(lambda b: b.variable_ids.field_type == "free_text")
            )
            if not rec._origin.button_dynamic_url_1:
                rec.button_dynamic_url_1 = (
                    buttons[0].variable_ids.demo_value if len(buttons) > 0 else ""
                )
            if not rec._origin.button_dynamic_url_2:
                rec.button_dynamic_url_2 = (
                    buttons[1].variable_ids.demo_value if len(buttons) > 1 else ""
                )

    @api.depends("template_id")
    def _compute_free_text(self):
        for rec in self:
            variables = rec.template_id.variable_ids
            if rec.template_id.header_type == "text":
                header_params = variables.filtered(lambda v: v.line_type == "header")
                if header_params:
                    param = header_params[0]
                    if param.field_type == "free_text" and not rec.header_text_1:
                        rec.header_text_1 = param.demo_value
            if variables:
                count = 1
                body_vars = rec.template_id._sort_body_variables(
                    variables.filtered(
                        lambda v: v.line_type == "body" and v.field_type == "free_text"
                    )
                )
                for param in body_vars:
                    if not rec._origin[f"free_text_{count}"]:
                        rec[f"free_text_{count}"] = param.demo_value
                    count += 1

    @staticmethod
    def _extract_digits(string):
        if not string:
            return string
        return "".join(re.findall(r"\d+", string))

    @staticmethod
    def _get_free_text_fields():
        return [
            "template_id",
            "header_text_1",
            "button_dynamic_url_1",
            "button_dynamic_url_2",
        ] + [f"free_text_{i}" for i in range(1, 11)]

    # ------------------------------------------------------------
    # SEND MESSAGES
    # ------------------------------------------------------------

    def action_send_unimsg_template(self):
        self.ensure_one()
        if not self.template_id:
            raise ValidationError(_("Please select a Unimsg Template to send."))
        self._check_account_access()
        self._check_dynamic_button_placeholders()
        return self._send_unimsg_template()

    def _create_unimsg_messages(self, force_create=False):
        """Log a mail message per record and create the ``unimsg.message``."""
        records = self._get_active_records()
        template = self.template_id
        if template.variable_ids:
            if (
                "user_phone" in template.variable_ids.mapped("field_type")
                and not self.env.user.phone
            ):
                raise ValidationError(
                    _(
                        "User phone number required in template but no value set on user profile."
                    )
                )
        free_text_json = self._get_text_free_json()
        message_vals_all = []
        raise_exception = not (self.batch_mode or force_create)
        use_default_recipient = template.use_default_recipient
        recipients_info = (
            records._phone_get_recipients_info()
            if use_default_recipient and self.batch_mode
            else {}
        )
        for rec in records:
            mobile_number = formatted = False
            if self.batch_mode and use_default_recipient:
                info = recipients_info[rec.id]
                mobile_number = info["number"]
                # sanitized (E164) to the channel format
                formatted = (
                    rec._unimsg_phone_format(
                        number=info["sanitized"],
                        raise_on_format_error=raise_exception,
                    )
                    if info["sanitized"]
                    else False
                )
            elif self.batch_mode:
                if template.phone_field:
                    formatted = rec._unimsg_phone_format(
                        fpath=template.phone_field,
                        raise_on_format_error=raise_exception,
                    )
                    mobile_number = rec.mapped(template.phone_field)[0]
            else:
                mobile_number = self.phone
                formatted = rec._unimsg_phone_format(
                    number=mobile_number, raise_on_format_error=raise_exception
                )
            message_vals = {}
            if not formatted:
                message_vals.update({"failure_type": "phone_invalid", "state": "error"})
            post_values = {
                "attachment_ids": [self.attachment_id.id] if self.attachment_id else [],
                "body": self._get_html_preview_unimsg(rec=rec),
                "message_type": "unimsg_message",
                "partner_ids": hasattr(rec, "_mail_get_partners")
                and rec._mail_get_partners()[rec.id].ids
                or rec._unimsg_get_responsible().partner_id.ids,
            }
            if hasattr(records, "_message_log"):
                message = rec._message_log(**post_values)
            else:
                message = self.env["mail.message"].create(
                    dict(
                        post_values,
                        res_id=rec.id,
                        model=self.res_model,
                        subtype_id=self.env["ir.model.data"]._xmlid_to_res_id(
                            "mail.mt_note"
                        ),
                    )
                )
            message_vals_all.append(
                message_vals
                | {
                    "mail_message_id": message.id,
                    "recipient": mobile_number,
                    "recipient_formatted": formatted,
                    "free_text_json": free_text_json,
                    "template_id": template.id,
                    "account_id": self.account_id.id or template.account_id.id,
                }
            )
        if message_vals_all:
            return self.env["unimsg.message"].create(message_vals_all)
        return self.env["unimsg.message"]

    def _send_unimsg_template(self, force_send_by_cron=False):
        """Log the messages on the documents and queue them for sending.

        Nothing is sent in this transaction: a cron sends the queue from its own
        worker, so the click (or the automation, scheduler or POS) that got here
        never waits for unimsg.

        Args:
            force_send_by_cron: for automatic senders; an invalid number marks
                its message as failed instead of raising an error to a user.
        """
        messages = self._create_unimsg_messages(force_create=force_send_by_cron)
        if messages:
            messages._send()
            return messages
        return self.env["unimsg.message"]

    def _get_text_free_json(self):
        """The typed free texts, as stored on the message."""
        self.ensure_one()
        values = {}
        if self.header_text_1:
            values["header_text"] = self.header_text_1
        for index in range(1, self.number_of_free_text + 1):
            if self[f"free_text_{index}"]:
                values[f"free_text_{index}"] = self[f"free_text_{index}"]
        if self.button_dynamic_url_1:
            values["button_dynamic_url_1"] = self.button_dynamic_url_1
        if self.button_dynamic_url_2:
            values["button_dynamic_url_2"] = self.button_dynamic_url_2
        return values

    def _get_html_preview_unimsg(self, rec):
        """Rendered body for ``rec``, overridden by the typed free texts."""
        self.ensure_one()
        values = self.template_id.variable_ids._get_variables_value(rec)
        text_vars = self.template_id.variable_ids.filtered(
            lambda v: v.field_type == "free_text"
        )
        body_vars = self.template_id._sort_body_variables(
            text_vars.filtered(lambda v: v.line_type == "body")
        )
        for index, var in zip(range(1, self.number_of_free_text + 1), body_vars):
            typed = self[f"free_text_{index}"]
            if typed:
                values[f"body-{var.name}"] = typed
        header_var = text_vars.filtered(lambda v: v.line_type == "header")[:1]
        if self.header_text_1 and header_var:
            values[f"header-{header_var.name}"] = self.header_text_1
        return self.template_id._get_formatted_body(variable_values=values)

    # ------------------------------------------------------------
    # TOOLS
    # ------------------------------------------------------------

    def _get_res_ids(self):
        self.ensure_one()
        value = self.res_ids
        if isinstance(value, str):
            value = json.loads(value)
        return value

    def _get_active_records(self):
        self.ensure_one()
        return self.env[self.res_model].browse(self._get_res_ids())
