import logging
import re

from odoo import _, exceptions, fields, models

from odoo.addons.phone_validation.tools import phone_validation
from odoo.addons.unimsg.tools import phone_validation as unimsg_phone_validation
from odoo.addons.unimsg.tools.phone_validation import identifier_kind

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = "res.partner"

    unimsg_channel_count = fields.Integer(
        string="Unimsg Channel Count", compute="_compute_unimsg_channel_count"
    )
    unimsg_identity_ids = fields.One2many(
        "unimsg.contact.identity", "partner_id", string="Unimsg Identities"
    )

    def _compute_unimsg_channel_count(self):
        counts = {partner.id: 0 for partner in self}
        grouped = self.env["discuss.channel.member"]._read_group(
            domain=[
                ("channel_id.channel_type", "=", "unimsg"),
                ("partner_id", "in", self.ids),
            ],
            groupby=["partner_id"],
            aggregates=["id:count"],
        )
        for partner, count in grouped:
            counts[partner.id] += count
        for partner in self:
            partner.unimsg_channel_count = counts[partner.id]

    # MAIL OVERRIDES

    def _creation_message(self):
        if self.env.context.get("partner_from_unimsg"):
            return _("Partner created by incoming unimsg message.")
        return super()._creation_message()

    # IDENTITY / PARTNER SEARCH-OR-CREATE

    def _unimsg_identifier_kind(self, account, identifiers):
        """Kind of the identifier of an inbound message."""
        value = identifiers.get("raw") or identifiers.get("identifier") or ""
        return identifier_kind(account.platform, value)

    def _get_unimsg_identity(self, account, identifier):
        """Return the identity of ``identifier`` on ``account`` (may be empty)."""
        return (
            self.env["unimsg.contact.identity"]
            .sudo()
            .search(
                [("account_id", "=", account.id), ("identifier", "=", identifier)],
                limit=1,
            )
        )

    def _find_or_create_from_unimsg_identifiers(self, identifiers, name, account):
        """Return the partner matching the identifiers, creating it if needed."""
        identity = self._get_unimsg_identity(account, identifiers.get("identifier"))
        partner = identity.partner_id
        if not partner:
            partner = self._find_from_unimsg_identifiers(identifiers, account)
        if not partner:
            values = self._get_create_values_from_unimsg_identifiers(
                identifiers, account
            )
            values["name"] = name or identifiers.get("identifier")
            partner = (
                self.env["res.partner"]
                .with_context(partner_from_unimsg=True)
                .create(values)
            )
        partner._update_from_unimsg_identifiers(identifiers, account)
        return partner

    def _find_from_unimsg_identifiers(self, identifiers, account=None):
        """Find a partner by its phone number; empty for non-phone identifiers."""
        if account and self._unimsg_identifier_kind(account, identifiers) != "phone":
            return self.env["res.partner"]
        formatted = self._format_unimsg_phone(identifiers.get("identifier") or "")
        if not formatted:
            return self.env["res.partner"]
        region_data = phone_validation.phone_get_region_data_for_number(formatted)
        national = str(region_data["national_number"])
        partners = self._unimsg_search_phone_mobile("=", formatted)
        if not partners:
            partners = self._unimsg_search_phone_mobile("=like", national)
        return partners[:1]

    def _update_from_unimsg_identifiers(self, identifiers, account):
        """Upsert the identity and fill the phone of the partner when empty."""
        self.ensure_one()
        identifier = identifiers.get("identifier")
        if not identifier:
            return
        kind = self._unimsg_identifier_kind(account, identifiers)
        identity = self._get_unimsg_identity(account, identifier)
        values = {}
        if identifiers.get("wa_id"):
            values["wa_id"] = identifiers["wa_id"]
        if identifiers.get("name"):
            values["display_name_remote"] = identifiers["name"]
        if identifiers.get("raw"):
            values["last_inbound_at"] = fields.Datetime.now()
        if identity:
            if values:
                identity.write(values)
        else:
            self.env["unimsg.contact.identity"].sudo().create(
                dict(
                    values,
                    account_id=account.id,
                    partner_id=self.id,
                    identifier=identifier,
                    identifier_kind=kind,
                )
            )
        if kind == "phone" and not self.mobile:
            self.mobile = f"+{identifier}"

    def _get_create_values_from_unimsg_identifiers(self, identifiers, account=None):
        """Creation values: country and mobile for phone identifiers."""
        if account and self._unimsg_identifier_kind(account, identifiers) != "phone":
            return {}
        formatted = self._format_unimsg_phone(identifiers.get("identifier") or "")
        if not formatted:
            return {}
        region_data = phone_validation.phone_get_region_data_for_number(formatted)
        # do not set a country if the phone code is not unique: we cannot guess
        country = self.env["res.country"].search(
            [("phone_code", "=", int(region_data["phone_code"]))]
        )
        if len(country) > 1:
            country = country.filtered(
                lambda c: c.code.lower() == region_data["code"].lower()
            )
        return {
            "country_id": country.id if len(country) == 1 else False,
            "mobile": formatted,
        }

    def _format_unimsg_phone(self, number):
        """E.164 version of ``number`` (digits with country code) or False."""
        if not number:
            return False
        search_number = number if number.startswith("+") else f"+{number}"
        try:
            return unimsg_phone_validation.unimsg_phone_format(
                self.env.company,
                number=search_number,
                force_format="E164",
                raise_exception=True,
            )
        except Exception:  # noqa: BLE001 - must not crash inbound processing
            _logger.warning("unimsg: impossible to format incoming number %s", number)
            return False

    def _unimsg_search_phone_mobile(self, operator, number):
        """Find partners by ``mobile``/``phone`` ignoring separators.

        ``+`` and ``00`` prefixes are equivalent. ``mail.thread.phone``'s search
        is not used because it relies on a stored sanitized field.
        """
        assert operator in {"=", "=like"}
        number = number.strip()
        if not number:
            return self.browse()
        if len(number) < self.env["mail.thread.phone"]._phone_search_min_length:
            raise exceptions.UserError(
                _(
                    "Please enter at least 3 characters when searching a Phone/Mobile number."
                )
            )
        phone_fields = ["mobile", "phone"]
        pattern = r"[\s\\./\(\)\-]"
        sql_operator = "LIKE" if operator == "=like" else "="
        if number.startswith(("+", "00")):
            where = " OR ".join(f"""partner.{field} IS NOT NULL AND (
                        REGEXP_REPLACE(partner.{field}, %s, '', 'g') {sql_operator} %s OR
                        REGEXP_REPLACE(partner.{field}, %s, '', 'g') {sql_operator} %s
                )""" for field in phone_fields)
            term = re.sub(pattern, "", number[1 if number.startswith("+") else 2 :])
            if operator == "=like":
                term = f"%{term}"
            params = (pattern, "00" + term, pattern, "+" + term) * len(phone_fields)
        else:
            where = " OR ".join(
                f"(partner.{field} IS NOT NULL AND "
                f"REGEXP_REPLACE(partner.{field}, %s, '', 'g') {sql_operator} %s)"
                for field in phone_fields
            )
            term = re.sub(pattern, "", number)
            if operator == "=like":
                term = f"%{term}"
            params = (pattern, term) * len(phone_fields)
        self.env.cr.execute(
            f"SELECT partner.id FROM {self._table} partner WHERE {where};", params
        )
        return self.browse([row[0] for row in self.env.cr.fetchall()])

    def action_open_partner_unimsg_channels(self):
        return {
            "name": _("Unimsg Chats"),
            "type": "ir.actions.act_window",
            "domain": [
                ("channel_type", "=", "unimsg"),
                ("channel_partner_ids", "in", self.ids),
            ],
            "res_model": "discuss.channel",
            "views": [
                (self.env.ref("unimsg.discuss_channel_view_list_unimsg").id, "list")
            ],
        }
