from odoo.tests import tagged
from odoo.addons.unimsg.tests.common import UnimsgCommon


@tagged("unimsg", "unimsg_delivery", "post_install", "-at_install")
class TestSmoke(UnimsgCommon):
    def test_safe_fields_and_demo_templates(self):
        expected = {
            "partner_id.name",
            "name",
            "company_id.name",
            "carrier_tracking_url",
        }
        self.assertEqual(self.env["stock.picking"]._get_unimsg_safe_fields(), expected)
        for xml_id in ["unimsg_delivery.unimsg_template_sale_order_ship"]:
            template = self.env.ref(xml_id)
            self.assertEqual(template.status, "draft")
            self.assertEqual(template.template_type, "utility")
            self.assertEqual(template.header_type, "document")
            # re-running the constraint proves the variables validate
            template.variable_ids._check_field_name()
