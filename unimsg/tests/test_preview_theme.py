from odoo.tests import Form, tagged

from .common import UnimsgCommon

PLATFORMS = ("whatsapp", "telegram", "instagram", "bale", "rubika", "eitaa", "webchat")


@tagged("unimsg", "post_install", "-at_install")
class TestPreviewTheme(UnimsgCommon):
    def _account(self, platform):
        return self.env["unimsg.account"].create(
            {
                "name": f"Prev {platform}",
                "platform": platform,
                "app_uid": f"a-{platform}",
                "app_secret": "secret" * 4,
                "account_uid": f"w-{platform}",
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": f"p-{platform}",
                "token": "tok",
                "notify_user_ids": [(6, 0, self.user_admin_unimsg.ids)],
            }
        )

    def test_wizard_preview_follows_template_platform(self):
        for platform in PLATFORMS:
            with self.subTest(platform=platform):
                template = self._make_template(
                    account_id=self._account(platform).id,
                    template_name=f"prev_{platform}",
                )
                preview = self.env["unimsg.preview"].create(
                    {"template_id": template.id}
                )
                self.assertIn(
                    f"o_unimsg_preview_{platform}", str(preview.preview_unimsg)
                )

    def test_preview_values_default_platform(self):
        template = self._make_template()
        values = template._get_preview_values("<p>x</p>")
        self.assertEqual(values["platform"], "whatsapp")
        self.assertEqual(
            template._get_preview_values("x", platform="bale")["platform"], "bale"
        )

    def test_composer_preview_follows_selected_account(self):
        wa = self._make_template(name="WA", template_uid="pv_wa")
        tg = self._make_template(
            name="TG",
            template_name="pv_tg",
            template_uid="pv_tg",
            account_id=self.account_telegram.id,
        )
        form = Form(
            self.env["unimsg.composer"].with_context(
                active_model="res.partner",
                active_id=self.test_partner.id,
                active_ids=self.test_partner.ids,
            )
        )
        form.template_id = wa
        self.assertIn("o_unimsg_preview_whatsapp", str(form.preview_unimsg))
        form.account_id = self.account_telegram
        self.assertEqual(form.template_id, tg)
        self.assertIn("o_unimsg_preview_telegram", str(form.preview_unimsg))
