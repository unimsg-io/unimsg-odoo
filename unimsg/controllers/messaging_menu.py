from odoo.fields import Domain

from odoo.addons.mail.controllers.discuss.messaging_menu import (
    DiscussMessagingMenuController,
)

TAB_PREFIX = "unimsg_"
UNREAD_SUFFIX = "_unread"


class UnimsgMessagingMenuController(DiscussMessagingMenuController):
    """One messaging menu tab per platform: ``unimsg_<platform>``."""

    def _get_menu_tab_domain(self, tab_id):
        if tab_id.startswith(TAB_PREFIX):
            return Domain(
                [
                    ("channel_type", "=", "unimsg"),
                    ("unimsg_account_id.platform", "=", tab_id[len(TAB_PREFIX) :]),
                    ("self_member_id.is_pinned", "=", True),
                ]
            )
        return super()._get_menu_tab_domain(tab_id)

    def _get_menu_tab_filter_domain(self, tab_id, filter_id):
        if tab_id.startswith(TAB_PREFIX):
            if filter_id == tab_id + UNREAD_SUFFIX:
                return Domain("self_member_id.is_unread", "=", True)
            return Domain.FALSE  # unknown filter: rejected as a bad request
        return super()._get_menu_tab_filter_domain(tab_id, filter_id)
