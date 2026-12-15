from odoo.tests import TransactionCase, tagged

from odoo.addons.unimsg.models.discuss_channel import DiscussChannel


@tagged("unimsg", "post_install", "-at_install")
class TestChannelConstraint(TransactionCase):
    def test_widen_foreign_definition(self):
        foreign = (
            "CHECK (channel_type = 'channel' OR channel_type = 'whatsapp' "
            "OR group_public_id IS NULL)"
        )
        widened = DiscussChannel._unimsg_widen_group_check(foreign)
        self.assertIn("'whatsapp'", widened)
        self.assertIn("'unimsg'", widened)
        self.assertEqual(DiscussChannel._unimsg_widen_group_check(widened), widened)

    def test_registry_constraint_allows_unimsg(self):
        definitions = dict(
            (key, definition)
            for key, definition, _msg in self.env["discuss.channel"]._sql_constraints
        )
        self.assertIn("'unimsg'", definitions["group_public_id_check"])
        self.assertIn("'channel'", definitions["group_public_id_check"])

    def test_database_constraint_allows_unimsg(self):
        self.env.cr.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conname = 'discuss_channel_group_public_id_check'"
        )
        self.assertIn("'unimsg'", self.env.cr.fetchone()[0])
