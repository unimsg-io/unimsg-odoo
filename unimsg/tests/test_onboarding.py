from odoo.tests import tagged

from .common import UnimsgCommon

ACCOUNT_URL = "https://app.unimsg.io"
DOCS_URL = "https://unimsg.io/docs"


@tagged("unimsg", "post_install", "-at_install")
class TestOnboarding(UnimsgCommon):
    """New users are told where to create their account, App and channels."""

    def _assert_links(self, text):
        self.assertIn(f'href="{ACCOUNT_URL}"', text)
        self.assertIn(f'href="{DOCS_URL}"', text)

    def test_accounts_empty_state(self):
        action = self.env.ref("unimsg.unimsg_account_action")
        self._assert_links(str(action.help))

    def test_templates_empty_state(self):
        action = self.env.ref("unimsg.unimsg_template_action")
        self._assert_links(str(action.help))

    def test_account_form_banner(self):
        arch = self.env["unimsg.account"].get_view(view_type="form")["arch"]
        self._assert_links(arch)
        # it goes away once the account is connected
        self.assertIn("connection_state == 'connected'", arch)

    def test_settings_block(self):
        arch = self.env["res.config.settings"].get_view(view_type="form")["arch"]
        self._assert_links(arch)

    def test_links_open_in_a_new_tab_safely(self):
        arch = self.env["unimsg.account"].get_view(view_type="form")["arch"]
        for url in (ACCOUNT_URL, DOCS_URL):
            tag = arch[arch.index(f'href="{url}"') :].split(">", 1)[0]
            self.assertIn('target="_blank"', tag)
            self.assertIn("noopener", tag)
