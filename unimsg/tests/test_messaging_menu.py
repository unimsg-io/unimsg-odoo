from unittest.mock import patch

from odoo.fields import Domain
from odoo.tests import tagged

from odoo.addons.mail.tools.discuss import Store
from odoo.addons.unimsg.controllers.messaging_menu import (
    UnimsgMessagingMenuController,
)

from .common import MockIncomingUnimsg, UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestMessagingMenu(UnimsgCommon, MockIncomingUnimsg):
    """The Discuss sidebar has one tab per platform the user has an account for."""

    def _controller(self):
        """The controller, bound to the test environment instead of a request."""
        patcher = patch.object(UnimsgMessagingMenuController, "env", self.env)
        patcher.start()
        self.addCleanup(patcher.stop)
        return UnimsgMessagingMenuController()

    def _platforms(self, user):
        settings = self.env["res.users.settings"]._find_or_create_for_user(user)
        return settings.with_user(user)._unimsg_platforms()

    def test_platforms_of_the_user_accounts(self):
        self.assertEqual(
            self._platforms(self.user_employee_unimsg), ["telegram", "whatsapp"]
        )

    def test_archived_account_keeps_its_platform(self):
        self.account_telegram.active = False
        self.assertEqual(
            self._platforms(self.user_employee_unimsg), ["telegram", "whatsapp"]
        )

    def test_platform_of_another_company_is_not_listed(self):
        other_company = self.env["res.company"].create({"name": "Other Company"})
        self.env["unimsg.account"].create(
            {
                "name": "Other IG",
                "platform": "instagram",
                "app_uid": "1003",
                "app_secret": "igsecret" * 4,
                "account_uid": "2003",
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": "3003",
                "token": "tok_ig",
                "allowed_company_ids": [(6, 0, other_company.ids)],
                "notify_user_ids": [(6, 0, self.user_admin_unimsg.ids)],
            }
        )
        self.assertNotIn("instagram", self._platforms(self.user_employee_unimsg))

    def test_platforms_are_sent_with_the_user_settings(self):
        settings = self.env["res.users.settings"]._find_or_create_for_user(
            self.user_employee_unimsg
        )
        data = (
            self.env["res.users.settings"]
            .browse(settings.id)
            .with_user(self.user_employee_unimsg)
        )
        store = Store().add(data, "_store_settings_fields")
        sent = store._build_result()["res.users.settings"][0]
        self.assertEqual(sent["unimsg_platforms"], ["telegram", "whatsapp"])

    def test_tab_lists_the_channels_of_its_platform_only(self):
        self.account._process_webhook_event(
            "messages", self._text_value("555000111", "hi wa", "um.in.menu1")
        )
        self.account_telegram._process_webhook_event(
            "messages", self._text_value("555000222", "hi tg", "um.in.menu2")
        )
        channels = self.env["discuss.channel"].search([("channel_type", "=", "unimsg")])
        self.assertEqual(
            sorted(channels.mapped("unimsg_platform")), ["telegram", "whatsapp"]
        )
        user = self.user_employee_unimsg
        channels._add_members(partners=user.partner_id)
        controller = self._controller()
        domain = controller._get_menu_tab_domain("unimsg_telegram")
        found = self.env["discuss.channel"].with_user(user).search(domain)
        self.assertEqual(found.mapped("unimsg_platform"), ["telegram"])
        domain = controller._get_menu_tab_domain("unimsg_whatsapp")
        found = self.env["discuss.channel"].with_user(user).search(domain)
        self.assertEqual(found.mapped("unimsg_platform"), ["whatsapp"])

    def test_unread_filter_belongs_to_its_tab(self):
        controller = self._controller()
        self.assertNotEqual(
            controller._get_menu_tab_filter_domain(
                "unimsg_telegram", "unimsg_telegram_unread"
            ),
            Domain.FALSE,
        )
        self.assertEqual(
            controller._get_menu_tab_filter_domain(
                "unimsg_telegram", "unimsg_whatsapp_unread"
            ),
            Domain.FALSE,
        )
