from odoo.tests import tagged

from .common import UnimsgFullCase


@tagged("unimsg", "unimsg_test_models", "post_install", "-at_install")
class TestTestModels(UnimsgFullCase):
    def test_models_installed(self):
        for model in (
            "base",
            "nothread",
            "nothread.noname",
            "responsible",
            "selection",
            "timezone",
        ):
            self.assertIn(f"unimsg.test.{model}", self.env)

    def test_safe_phone_fields_hook(self):
        fields_ = self.env["unimsg.test.base"]._unimsg_get_safe_phone_fields()
        self.assertIn("customer_id.phone", fields_)
        self.assertIn("guest_ids.phone", fields_)
        self.assertIn("phone", fields_)
        self.assertNotIn(
            "customer_id.phone", self.env["res.partner"]._unimsg_get_safe_phone_fields()
        )

    def test_phone_field_security(self):
        """Non-admin template authors are limited to the safe phone fields."""
        model_id = self.env["ir.model"]._get_id("unimsg.test.base")
        Template = self.env["unimsg.template"].with_user(self.user_admin_unimsg)
        # not in the safe list of the model
        with self.assertRaises(Exception):
            Template.create(
                {
                    "name": "unsafe",
                    "model_id": model_id,
                    "body": "x",
                    "account_id": self.account.id,
                    "phone_field": "customer_id.email",
                    "use_default_recipient": False,
                }
            )
        Template.create(
            {
                "name": "safe",
                "model_id": model_id,
                "body": "x",
                "account_id": self.account.id,
                "phone_field": "customer_id.phone",
                "use_default_recipient": False,
            }
        )
