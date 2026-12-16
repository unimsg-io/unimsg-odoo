from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_base_automation", "post_install", "-at_install")
class TestOnUnlink(UnimsgCommon):
    def tearDown(self):
        # on_create/on_unlink rules patch the model: take the patches off again
        self.env["base.automation"]._unregister_hook()
        super().tearDown()

    def _action_values(self):
        return [
            (
                0,
                0,
                {
                    "name": "send",
                    "model_id": self.env["ir.model"]._get_id("res.partner"),
                    "state": "unimsg",
                    "usage": "base_automation",
                },
            )
        ]

    def _rule(self, trigger, actions=True):
        return self.env["base.automation"].create(
            {
                "name": "um",
                "model_id": self.env["ir.model"]._get_id("res.partner"),
                "trigger": trigger,
                "action_server_ids": self._action_values() if actions else [],
            }
        )

    def test_unimsg_action_refused_on_deletion(self):
        with self.assertRaises(ValidationError):
            self._rule("on_unlink")

    def test_action_added_to_a_deletion_rule_is_refused(self):
        rule = self._rule("on_unlink", actions=False)
        with self.assertRaises(ValidationError):
            rule.write({"action_server_ids": self._action_values()})

    def test_trigger_switched_to_deletion_is_refused(self):
        rule = self._rule("on_create")
        with self.assertRaises(ValidationError):
            rule.trigger = "on_unlink"

    def test_unimsg_action_allowed_on_creation(self):
        self.assertTrue(self._rule("on_create").action_server_ids)
