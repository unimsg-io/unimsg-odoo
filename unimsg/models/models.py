from odoo import api, models

from odoo.addons.unimsg.models.unimsg_template import COMMON_PHONE_SAFE_FIELDS
from odoo.addons.unimsg.tools import phone_validation as unimsg_phone_validation


class BaseModel(models.AbstractModel):
    _inherit = "base"

    @api.model
    def _unimsg_phone_format(
        self, fpath=None, number=None, raise_on_format_error=False
    ):
        """Format a number with the best possible country (singleton)."""
        self.ensure_one()
        phone_record_country = None
        if fpath:
            path, _sep, _field = fpath.rpartition(".")
            phone_record = self.mapped(path) if path else self
            country_field = phone_record._phone_get_country_field()
            phone_record_country = (
                phone_record[country_field] if country_field else None
            )
        return unimsg_phone_validation.unimsg_phone_format(
            self,
            country=phone_record_country or self._phone_get_country().get(self.id),
            number=(next(iter(self.mapped(fpath)), None) if fpath else number) or "",
            force_format="WHATSAPP",
            raise_exception=raise_on_format_error,
        )

    def _unimsg_get_portal_url(self):
        """URL a customer can open to see the record.

        The model list lives here so no bridge module is needed for the
        standard apps; other modules extend the method.
        """
        if self._name in {
            "sale.order",
            "account.move",
            "project.project",
            "project.task",
            "purchase.order",
            "helpdesk.ticket",
        } and hasattr(self, "get_portal_url"):
            self.ensure_one()
            return self.get_portal_url()
        contactus = self.env.ref("website.contactus_page", raise_if_not_found=False)
        return contactus.url if contactus else False

    def _unimsg_get_responsible(
        self, related_message=False, related_record=False, unimsg_account=False
    ):
        """Users to notify when a customer answers a template of this record.

        Heuristic: a ``user_id``/``user_ids`` field of the record, plus the
        author of the original message; else the record creator, then its last
        editor, then the ``notify_user_ids`` of the account. Only active
        internal users that are not the superuser are considered.
        """
        self.ensure_one()
        responsible = self.env["res.users"]

        def suitable(user):
            return user.active and user._is_internal() and not user._is_superuser()

        for field in ["user_id", "user_ids"]:
            if field in self._fields and self[field]:
                responsible = self[field].filtered(suitable)
        if related_message:
            responsible |= related_message.author_id.user_ids.filtered(suitable)
        if responsible:
            return responsible
        if related_message and not related_record:
            related_record = self.env[related_message.model].browse(
                related_message.res_id
            )
        if related_record:
            responsible = related_record.create_uid.filtered(suitable)
            if not responsible:
                responsible = related_record.write_uid.filtered(suitable)
        if not responsible:
            if not unimsg_account:
                unimsg_account = self.env["unimsg.account"].search([], limit=1)
            responsible = unimsg_account.notify_user_ids
        return responsible

    def _unimsg_get_safe_phone_fields(self):
        """Field paths a non-admin template author may use as phone field."""
        return list(COMMON_PHONE_SAFE_FIELDS)
