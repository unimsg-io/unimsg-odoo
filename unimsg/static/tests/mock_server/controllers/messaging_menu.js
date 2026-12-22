import { messagingMenuHelpers } from "@mail/../tests/mock_server/controllers/discuss/messaging_menu";

import { patch } from "@web/core/utils/patch";

// Mirrors `unimsg/controllers/messaging_menu.py` (UnimsgMessagingMenuController):
// registers one tab per platform (`unimsg_<platform>`), on top of mail/discuss's tabs.

const TAB_PREFIX = "unimsg_";

patch(messagingMenuHelpers, {
    _get_menu_tab_domain(env, tab_id) {
        if (tab_id.startsWith(TAB_PREFIX)) {
            return [
                ["channel_type", "=", "unimsg"],
                ["unimsg_platform", "=", tab_id.slice(TAB_PREFIX.length)],
                ["self_member_id.is_pinned", "=", true],
            ];
        }
        return super._get_menu_tab_domain(env, tab_id);
    },
    _get_menu_tab_filter_domain(env, tab_id, filter_id) {
        if (tab_id.startsWith(TAB_PREFIX) && filter_id === `${tab_id}_unread`) {
            return [["self_member_id.is_unread", "=", true]];
        }
        return super._get_menu_tab_filter_domain(env, tab_id, filter_id);
    },
});
