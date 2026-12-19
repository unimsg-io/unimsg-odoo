from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from .common import UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestComposerAccount(UnimsgCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template_wa = cls._make_template(cls, name="WA tpl", template_uid="t_wa")
        cls.template_tg = cls._make_template(
            cls,
            name="TG tpl",
            template_name="tg_tpl",
            template_uid="t_tg",
            account_id=cls.account_telegram.id,
        )
        cls.other_company = cls.env["res.company"].create({"name": "Other Co"})
        cls.account_hidden = cls.env["unimsg.account"].create(
            {
                "name": "Hidden WA",
                "platform": "whatsapp",
                "app_uid": "1003",
                "app_secret": "hidden" * 5,
                "account_uid": "2003",
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": "3003",
                "token": "tok_hidden",
                "allowed_company_ids": [(6, 0, cls.other_company.ids)],
                "notify_user_ids": [(6, 0, cls.user_admin_unimsg.ids)],
            }
        )
        cls.template_hidden = cls._make_template(
            cls,
            name="Hidden tpl",
            template_name="hidden_tpl",
            template_uid="t_hid",
            account_id=cls.account_hidden.id,
        )

    def _form(self, user=None):
        composer = self.env["unimsg.composer"].with_user(
            user or self.user_employee_unimsg
        )
        return Form(
            composer.with_context(
                active_model="res.partner",
                active_id=self.test_partner.id,
                active_ids=self.test_partner.ids,
            )
        )

    def test_available_accounts_follow_access(self):
        form = self._form()
        available = form.available_account_ids
        self.assertEqual(
            set(available.ids), {self.account.id, self.account_telegram.id}
        )
        self.assertNotIn(self.account_hidden, available)

    def test_default_account_comes_from_template(self):
        form = self._form()
        self.assertEqual(form.account_id, form.template_id.account_id)

    def test_changing_account_changes_template(self):
        form = self._form()
        form.account_id = self.account_telegram
        self.assertEqual(form.template_id, self.template_tg)
        form.account_id = self.account
        self.assertEqual(form.template_id, self.template_wa)

    def test_changing_template_changes_account(self):
        form = self._form()
        form.template_id = self.template_tg
        self.assertEqual(form.account_id, self.account_telegram)

    def test_send_uses_selected_account(self):
        form = self._form()
        form.account_id = self.account_telegram
        composer = form.save()
        with self.mockUnimsgGateway():
            composer.action_send_unimsg_template()
        self.assertEqual(self._sent[0]["account"], self.account_telegram)
        message = self.env["unimsg.message"].search(
            [("template_id", "=", self.template_tg.id)]
        )
        self.assertEqual(message.account_id, self.account_telegram)

    def test_cannot_send_from_inaccessible_account(self):
        composer = (
            self.env["unimsg.composer"]
            .with_user(self.user_employee_unimsg)
            .create(
                {
                    "res_model": "res.partner",
                    "res_ids": f"[{self.test_partner.id}]",
                    "template_id": self.template_wa.id,
                }
            )
        )
        composer.sudo().account_id = self.account_hidden
        with self.assertRaises(ValidationError):
            composer.action_send_unimsg_template()

    def test_template_must_belong_to_account(self):
        composer = self.env["unimsg.composer"].create(
            {
                "res_model": "res.partner",
                "res_ids": f"[{self.test_partner.id}]",
                "template_id": self.template_wa.id,
            }
        )
        composer.account_id = self.account_telegram
        with self.assertRaises(ValidationError):
            composer.action_send_unimsg_template()

    def test_account_filtered_by_template_allowed_users(self):
        self.template_tg.allowed_user_ids = self.user_admin_unimsg
        form = self._form()
        self.assertEqual(set(form.available_account_ids.ids), {self.account.id})

    def test_account_without_template_keeps_account(self):
        self.template_tg.status = "draft"
        form = self._form()
        self.assertEqual(form.account_id, self.account)
        self.assertNotIn(self.account_telegram, form.available_account_ids)
