from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.pos_self_order.tests.self_order_common_test import SelfOrderCommonTest
from odoo.addons.unimsg.tests.common import MockUnimsgGateway


@tagged("unimsg", "unimsg_pos_self_order", "post_install", "-at_install")
class TestUnimsgPosSelfOrder(MockUnimsgGateway, SelfOrderCommonTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        account = cls.env["unimsg.account"].create(
            {
                "name": "Self Order WA",
                "platform": "whatsapp",
                "app_uid": "1101",
                "app_secret": "s3cr3t" * 5,
                "account_uid": "2101",
                "phone_uid": "3101",
                "token": "tok_self_order",
                "notify_user_ids": [(6, 0, cls.env.ref("base.user_admin").ids)],
            }
        )
        cls.template = cls.env.ref("unimsg_pos.unimsg_template_pos_receipt")
        cls.template.write(
            {"account_id": account.id, "status": "approved", "template_uid": "tpl_so"}
        )

    def _create_order(self, source="mobile", mobile="+1 (307) 410-6456"):
        self.pos_config.open_ui()
        return self.env["pos.order"].create(
            {
                "source": source,
                "config_id": self.pos_config.id,
                "session_id": self.pos_config.current_session_id.id,
                "company_id": self.pos_config.company_id.id,
                "amount_total": 2.20,
                "amount_paid": 2.20,
                "amount_tax": 0.0,
                "amount_return": 0.0,
                "preset_id": self.out_preset.id,
                "pos_reference": "1000-004-00001",
                "name": "Order 1001",
                "state": "draft",
                "mobile": mobile,
                "lines": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.cola.id,
                            "price_unit": 2.2,
                            "qty": 1,
                            "tax_ids": False,
                            "price_subtotal": 2.20,
                            "price_subtotal_incl": 2.20,
                        },
                    )
                ],
            }
        )

    def _pay(self, order):
        self.env["pos.make.payment"].with_context(
            active_id=order.id, active_ids=order.ids
        ).create(
            {"amount": 2.20, "payment_method_id": self.bank_payment_method.id}
        ).check()

    def _unimsg_messages(self, order):
        return order.message_ids.filtered(lambda m: m.message_type == "unimsg_message")

    def test_unimsg_receipt_sent_for_self_order(self):
        self.out_preset.unimsg_receipt_template_id = self.template
        order = self._create_order()
        self._pay(order)
        self.assertEqual(self.out_preset.unimsg_receipt_template_id, self.template)
        self.assertEqual(
            len(self._unimsg_messages(order)),
            1,
            "A unimsg confirmation should be sent when a self order is paid.",
        )
        self.assertIn(
            "unimsg_receipt_template_id",
            self.env["pos.preset"]._load_pos_self_data_fields(self.pos_config),
        )

    def test_no_unimsg_without_template_or_for_cashier_orders(self):
        self.out_preset.unimsg_receipt_template_id = False
        order = self._create_order()
        self._pay(order)
        self.assertFalse(self._unimsg_messages(order))

        self.out_preset.unimsg_receipt_template_id = self.template
        cashier_order = self._create_order(source="pos")
        self._pay(cashier_order)
        self.assertFalse(self._unimsg_messages(cashier_order))

    def test_sending_failure_never_blocks_the_payment(self):
        self.out_preset.unimsg_receipt_template_id = self.template
        order = self._create_order()
        with patch(
            "odoo.addons.unimsg_pos.models.pos_order.PosOrder.action_sent_receipt_on_unimsg",
            side_effect=UserError("boom"),
        ) as mocked:
            self._pay(order)
        mocked.assert_called_once()
        self.assertEqual(order.state, "paid")
        self.assertFalse(self._unimsg_messages(order))
