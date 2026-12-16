from odoo.tests import tagged, users

from .common import UnimsgFullCase


@tagged("unimsg", "unimsg_template", "post_install", "-at_install")
class TestUnimsgTemplate(UnimsgFullCase):
    @users("unimsg_admin")
    def test_template_phone_field_chain(self):
        """``phone_field`` can be a field chain (``customer_id.phone``)."""
        template = self.env["unimsg.template"].create(
            {
                "body": "Hello Phone Field Chain",
                "model_id": self.env["ir.model"]._get_id(self.test_base_records._name),
                "name": "Unimsg Template",
                "phone_field": "customer_id.phone",
                "use_default_recipient": False,
                "template_name": "phone_field_chain",
                "status": "approved",
                "account_id": self.account.id,
            }
        )
        for test_record in (
            self.test_base_record_nopartner + self.test_base_record_partner
        ):
            with self.subTest(test_record=test_record):
                test_record = test_record.with_env(self.env)
                composer = self._instanciate_unimsg_composer_from_records(
                    template, test_record
                )
                with self.mockUnimsgGateway():
                    composer.action_send_unimsg_template()
                self.assertUnimsgMessageFromRecord(
                    test_record,
                    status=(
                        "sent"
                        if test_record == self.test_base_record_partner
                        else "error"
                    ),
                    fields_values={"recipient": test_record.customer_id.phone},
                )
