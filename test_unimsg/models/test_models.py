from odoo import api, fields, models
from odoo.addons.base.models.res_partner import _tz_get


class UnimsgTestBase(models.Model):
    """Base test model: mail thread support, phone and partners."""

    _name = "unimsg.test.base"
    _description = "Unimsg Base Test"
    _inherit = ["mail.thread"]

    name = fields.Char("Name")
    country_id = fields.Many2one("res.country", "Country")
    customer_id = fields.Many2one("res.partner", "Customer")
    guest_ids = fields.Many2many("res.partner")
    phone = fields.Char("Phone", compute="_compute_phone", readonly=False, store=True)
    user_id = fields.Many2one("res.users", string="Salesperson")
    datetime = fields.Datetime()
    selection_id = fields.Many2one("unimsg.test.selection", "Selection")
    selection_field = fields.Selection(
        [
            ("selection_key_1", "Selection Value 1"),
            ("selection_key_2", "Selection Value 2"),
            ("selection_key_3", "Selection Value 3"),
        ],
        string="Selection Field",
        default="selection_key_1",
    )

    @api.depends("customer_id")
    def _compute_phone(self):
        for record in self.filtered(lambda rec: not rec.phone):
            record.phone = record.customer_id.phone

    def _mail_get_partner_fields(self, introspect_fields=False):
        return ["customer_id", "guest_ids"]

    def _unimsg_get_safe_phone_fields(self):
        return super()._unimsg_get_safe_phone_fields() + [
            "customer_id.phone",
            "guest_ids.phone",
        ]


class UnimsgTestNoThread(models.Model):
    """No mail thread, hence no way to find a responsible."""

    _name = "unimsg.test.nothread"
    _description = "Unimsg NoThread / NoResponsible"

    name = fields.Char("Name")
    country_id = fields.Many2one("res.country", "Country")
    customer_id = fields.Many2one("res.partner", "Customer")
    phone = fields.Char("Phone", compute="_compute_phone", readonly=False, store=True)
    user_id = fields.Many2one("res.users", string="Salesperson")

    @api.depends("customer_id")
    def _compute_phone(self):
        for record in self.filtered(lambda rec: not rec.phone):
            record.phone = record.customer_id.phone


class UnimsgTestNoThreadNoName(models.Model):
    """Same as no thread, without a name (``customer_id`` is the rec name)."""

    _name = "unimsg.test.nothread.noname"
    _description = "Unimsg NoThread / NoResponsible /NoName"
    _rec_name = "customer_id"

    country_id = fields.Many2one("res.country", "Country")
    customer_id = fields.Many2one("res.partner", "Customer")
    phone = fields.Char("Phone", compute="_compute_phone", readonly=False, store=True)
    user_id = fields.Many2one("res.users", string="Salesperson")

    @api.depends("customer_id")
    def _compute_phone(self):
        for record in self.filtered(lambda rec: not rec.phone):
            record.phone = record.customer_id.phone


class UnimsgTestResponsible(models.Model):
    """Base test model with several responsible users."""

    _name = "unimsg.test.responsible"
    _description = "Unimsg Responsible Test"
    _inherit = ["unimsg.test.base"]

    user_ids = fields.Many2many("res.users", string="Salespersons")


class UnimsgTestSelection(models.Model):
    """Selection model used to test selection fields through a chain."""

    _name = "unimsg.test.selection"
    _description = "Unimsg Selection Test"

    selection_field = fields.Selection(
        [
            ("selection_key_4", "Selection Value 4"),
            ("selection_key_5", "Selection Value 5"),
            ("selection_key_6", "Selection Value 6"),
        ],
        string="Selection Field",
        default="selection_key_4",
    )


class UnimsgTestTimezone(models.Model):
    """Base test model with a timezone field."""

    _name = "unimsg.test.timezone"
    _description = "Unimsg Timezone Test"
    _inherit = ["unimsg.test.base"]

    tz = fields.Selection(_tz_get, string="Timezone")
