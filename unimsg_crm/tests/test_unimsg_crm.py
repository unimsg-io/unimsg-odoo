from odoo.tests import tagged

from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_crm", "post_install", "-at_install")
class TestUnimsgCrm(UnimsgCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_admin_unimsg.write(
            {"group_ids": [(4, cls.env.ref("sales_team.group_sale_salesman").id)]}
        )
        cls.operator = cls.env["res.partner"].create({"name": "Test Operator"})
        cls.channel = cls.env["discuss.channel"].create(
            {
                "name": "Test Unimsg Channel",
                "channel_type": "unimsg",
                "unimsg_account_id": cls.account.id,
                "unimsg_identifier": "32456998877",
                "unimsg_partner_id": cls.test_partner.id,
                "channel_partner_ids": [(4, cls.test_partner.id)],
            }
        )

    def test_prepare_lead_create_values(self):
        lead = self.env["crm.lead"].create(
            self.channel._prepare_lead_create_values(
                self.operator, "/lead Test Lead"
            )
        )
        self.assertRecordValues(
            lead,
            [
                {
                    "name": "Test Lead",
                    "referred": self.operator.name,
                    "source_id": self.env.ref("unimsg_crm.utm_source_unimsg").id,
                    "medium_id": self.env.ref("utm.utm_medium_messaging").id,
                    "partner_id": self.test_partner.id,
                }
            ],
        )
        self.assertEqual(lead.utm_reference, self.account)

    def test_lead_button_opens_channels(self):
        lead = self.env["crm.lead"].create(
            {"name": "Lead", "partner_id": self.test_partner.id}
        )
        self.assertEqual(lead.unimsg_channel_count, 1)
        action = lead.action_open_lead_unimsg_channels()
        channels = self.env["discuss.channel"].search(action["domain"])
        self.assertEqual(channels, self.channel)
        no_partner = self.env["crm.lead"].create({"name": "Nobody"})
        action = no_partner.action_open_lead_unimsg_channels()
        self.assertFalse(self.env["discuss.channel"].search(action["domain"]))
