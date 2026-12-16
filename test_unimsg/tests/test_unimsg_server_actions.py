from odoo.tests import tagged, users

from .common import UnimsgFullCase


@tagged("unimsg", "unimsg_actions", "post_install", "-at_install")
class TestUnimsgServerAction(UnimsgFullCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.test_server_action = cls.env["ir.actions.server"].create(
            {
                "name": "Test Action",
                "model_id": cls.env["ir.model"]._get_id("unimsg.test.base"),
                "state": "unimsg",
                "unimsg_template_id": cls.unimsg_template.id,
            }
        )

    def test_action_unimsg(self):
        """A server action of type unimsg queues a message per record."""
        context = {
            "active_model": "unimsg.test.base",
            "active_ids": self.test_base_records.ids,
        }
        with self.with_user("employee"), self.mockUnimsgGateway(flush=False):
            self.test_server_action.with_context(**context).run()
        self.assertUnimsgMessageFromRecord(
            self.test_base_record_nopartner, status="outgoing"
        )
        self.assertUnimsgMessageFromRecord(
            self.test_base_record_partner, status="outgoing"
        )

    @users("admin")
    def test_compute_unimsg_template_id(self):
        """The template is dropped on state change or model change."""
        action = self.test_server_action
        action.state = "code"
        self.assertFalse(action.unimsg_template_id)

        action.write({"state": "unimsg", "unimsg_template_id": self.unimsg_template.id})
        action.model_id = self.env["ir.model"]._get_id("res.country")
        self.assertFalse(action.unimsg_template_id)
