import {
    MENU_TABS,
    MessagingMenu,
} from "@mail/core/public_web/messaging_menu/messaging_menu_model";
import { fields } from "@mail/model/export";

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

MENU_TABS.UNIMSG = "unimsg";

patch(MessagingMenu.prototype, {
    setup() {
        super.setup(...arguments);
        this.unimsgTab = fields.One("MessagingMenuTab", {
            compute() {
                if (this.store.self_user?.share !== false) {
                    return null;
                }
                return {
                    id: MENU_TABS.UNIMSG,
                    icon: "",
                    iconClass: "o-unimsg-logoIcon",
                    sequence: 106,
                    label: _t("Unimsg"),
                    emptyState: {
                        title: _t("No Unimsg conversations yet."),
                    },
                    filters: [
                        {
                            id: "unimsg_unread",
                            text: _t("Unread"),
                            includesChannel: (c) =>
                                Boolean(c.importantCounter ?? c.needactionCounter),
                        },
                    ],
                    includesChannel: (c) =>
                        c.channel_type === "unimsg" &&
                        (c.self_member_id?.is_pinned || c.isLocallyPinned),
                    recordType: "discuss.channel",
                };
            },
            eager: true,
        });
    },
});
