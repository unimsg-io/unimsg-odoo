from odoo.tests import TransactionCase, tagged

from odoo.addons.unimsg.tools.phone_validation import (
    identifier_kind,
    normalize_digits,
    unimsg_phone_format,
)


@tagged("unimsg", "post_install", "-at_install")
class TestPhoneFormat(TransactionCase):
    def test_persian_digits(self):
        self.assertEqual(normalize_digits("۰۹۱۲۳۴۵"), "0912345")
        self.assertEqual(normalize_digits("٠١٢"), "012")

    def test_format_be(self):
        partner = self.env["res.partner"].create(
            {"name": "BE", "country_id": self.env.ref("base.be").id}
        )
        self.assertEqual(
            unimsg_phone_format(
                partner, number="0456 99 88 77", force_format="WHATSAPP"
            ),
            "32456998877",
        )
        self.assertEqual(
            unimsg_phone_format(
                partner, number="۰۴۵۶ ۹۹ ۸۸ ۷۷", force_format="WHATSAPP"
            ),
            "32456998877",
        )

    def test_identifier_kind(self):
        self.assertEqual(identifier_kind("whatsapp", "32456998877"), "phone")

    def test_bale_sender_is_a_phone(self):
        self.assertEqual(identifier_kind("bale", "989921267228"), "phone")
        self.assertEqual(identifier_kind("bale", "some_user"), "username")
        # other channels keep treating bare numbers as ids
        self.assertEqual(identifier_kind("telegram", "989921267228"), "user_id")
