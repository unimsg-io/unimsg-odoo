from odoo.exceptions import UserError, ValidationError
from markupsafe import escape

from odoo.tests import tagged

from odoo.addons.sign.tests.sign_request_common import SignRequestCommon
from odoo.addons.unimsg_sign.tests.common import UnimsgSignCommon


@tagged("unimsg", "unimsg_sign", "post_install", "-at_install")
class TestSignRequest(SignRequestCommon, UnimsgSignCommon):

    def test_sign_request_templates_unimsg_validations(self):
        """
        This method checks if a validation error occurs when verifying the existence of signature request Unimsg templates.
        """
        partner_ids = [self.partner_1.id, self.partner_2.id, self.partner_3.id]
        wizard = self.create_sign_send_request_wizard(self.template_3_roles, partner_ids)
        # Changing the ID of one of the templates to simulate deletion, then returning the ID
        self.env.company.sign_send_request_unimsg_template_id = None

        error_msg = 'sign_request model constraints should raise an error as one of the Unimsg templates doesn\'t exist.'
        with self.assertRaises(ValidationError, msg=error_msg):
            wizard.with_context(send_channel='unimsg').create_request()

    def test_sign_request_item_partner_phone_validations(self):
        """
        This method checks if a validation error occurs when verifying a partner's phone number during signature request item creation.
        """
        partner_ids = [self.partner_1.id, self.partner_2.id, self.partner_without_phone.id]
        wizard = self.create_sign_send_request_wizard(self.template_3_roles, partner_ids)

        error_msg = 'sign_request_item model constraints should raise an error as one of the signers don\'t have a phone number.'
        with self.assertRaises(ValidationError, msg=error_msg):
            wizard.with_context(send_channel='unimsg').create_request()

    def test_sign_send_wizard_unimsg_checks(self):
        """
        This method checks if a validation error occurs when verifying the existence of a partner's phone number before sending messages within the sending wizard.
        """
        partner_ids = [self.partner_1.id, self.partner_2.id, self.partner_without_phone.id]
        wizard = self.create_sign_send_request_wizard(self.template_3_roles, partner_ids)

        error_msg = 'Send via Unimsg should raise an error as one of the signers partners don\'t have a phone number'
        with self.assertRaises(UserError, msg=error_msg):
            wizard.send_via_unimsg()

    def test_send_via_unimsg_and_sign_completion(self):
        """
        This method checks if Unimsg signature request and completion messages are sent properly.
        """

        partner_ids = [self.partner_1.id, self.partner_2.id, self.partner_3.id]
        wizard = self.create_sign_send_request_wizard(self.template_3_roles, partner_ids)
        with self.mockUnimsgGateway():
            wizard.send_via_unimsg()

        sign_request, sign_items = self.get_sign_request_and_items(self.template_3_roles.id)

        send_request_template_id = sign_request.communication_company_id.sign_send_request_unimsg_template_id.id
        request_completion_template_id = sign_request.communication_company_id.request_completion_unimsg_template_id.id
        messages = self.search_for_unimsg_messages(send_request_template_id)
        self.assertEqual(len(messages), 1)  # it's only sent to the first one in the list of signers (signing order enabled)

        sign_items[0].sign(self.signer_1_sign_values)
        messages = self.search_for_unimsg_messages(send_request_template_id)
        self.assertEqual(len(messages), 2)

        sign_items[1].sign(self.signer_2_sign_values)
        messages = self.search_for_unimsg_messages(send_request_template_id)
        self.assertEqual(len(messages), 3)

        sign_items[2].sign(self.signer_3_sign_values)
        messages = self.search_for_unimsg_messages(request_completion_template_id)
        self.assertEqual(len(messages), 3)

    def test_sign_refusal(self):
        """
        This method checks if Unimsg signature refusal messages are sent properly.
        """

        partner_ids = [self.partner_1.id, self.partner_2.id, self.partner_3.id]
        wizard = self.create_sign_send_request_wizard(self.template_3_roles, partner_ids)
        wizard.send_via_unimsg()

        sign_request, sign_items = self.get_sign_request_and_items(self.template_3_roles.id)

        sign_items[0].sudo()._refuse('sent', 'Refusal Reason 1')

        refusal_messages = self.env['unimsg.message'].search([
            ('template_id', '=', sign_request.communication_company_id.request_refusal_unimsg_template_id.id)
        ])

        self.assertEqual(len(refusal_messages), 3)

    def test_unimsg_messages_are_delivered_by_the_queue(self):
        """The signer message is queued, then delivered through the gateway."""
        partner_ids = [self.partner_1.id, self.partner_2.id, self.partner_3.id]
        wizard = self.create_sign_send_request_wizard(self.template_3_roles, partner_ids)
        with self.mockUnimsgGateway():
            wizard.send_via_unimsg()
        sign_request, sign_items = self.get_sign_request_and_items(self.template_3_roles.id)
        self.assertEqual(sign_request.send_channel, "unimsg")
        message = self.search_for_unimsg_messages(self.sign_request_unimsg_template.id)
        self.assertEqual(len(message), 1)
        self.assertEqual(message.state, "sent")
        self.assertEqual(len(self._sent), 1)
        self.assertIn(escape(sign_items[0].sudo().sign_link), message.body)

    def test_unimsg_safe_fields_cover_template_variables(self):
        safe_fields = self.env["sign.request.item"]._get_unimsg_safe_fields()
        for template in (
            self.sign_request_unimsg_template
            | self.sign_completion_unimsg_template
            | self.sign_refusal_unimsg_template
        ):
            self.assertLessEqual(set(template.variable_ids.mapped("field_name")), safe_fields)
