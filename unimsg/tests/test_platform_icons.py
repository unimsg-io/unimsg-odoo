from odoo.tests import HttpCase, tagged
from odoo.tools import file_path


@tagged("unimsg", "post_install", "-at_install")
class TestPlatformIcons(HttpCase):
    def test_every_platform_has_a_served_icon(self):
        platforms = self.env["unimsg.platform"].search([])
        self.assertTrue(platforms)
        for platform in platforms:
            with self.subTest(platform=platform.key):
                url = platform.icon_url
                self.assertTrue(url.startswith("/unimsg/static/img/"))
                file_path("unimsg/" + url.removeprefix("/unimsg/"))
                self.assertEqual(self.url_open(url).status_code, 200)

    def test_real_artwork_for_main_channels(self):
        for key in ("whatsapp", "telegram", "instagram", "bale", "rubika", "eitaa"):
            with self.subTest(key=key):
                platform = self.env["unimsg.platform"]._get_by_key(key)
                self.assertRegex(platform.icon_url, rf"/platforms/(small/)?{key}\.svg$")

    def test_small_glyphs_for_big_brands(self):
        for key in ("whatsapp", "telegram", "instagram"):
            with self.subTest(key=key):
                platform = self.env["unimsg.platform"]._get_by_key(key)
                self.assertIn("/platforms/small/", platform.icon_url)
                self.assertEqual(self.url_open(platform.icon_url).status_code, 200)

    def test_account_exposes_icon(self):
        account = self.env["unimsg.account"].create(
            {
                "name": "Icon",
                "platform": "bale",
                "app_uid": "1",
                "app_secret": "s",
                "account_uid": "2",
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": "3",
                "token": "t",
                "notify_user_ids": [(6, 0, self.env.ref("base.user_admin").ids)],
            }
        )
        self.assertTrue(account.platform_icon_url.endswith("/platforms/bale.svg"))

    def test_logo_vector_is_served(self):
        res = self.url_open("/unimsg/static/img/logo/unimsg.svg")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"<svg", res.content)
