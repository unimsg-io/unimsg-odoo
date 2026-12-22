import { MessagingMenu } from "@mail/core/public_web/messaging_menu/messaging_menu_model";
import { fields } from "@mail/model/export";

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

import { PLATFORMS, getPlatform } from "@unimsg/core/common/platforms";

/** Id of the messaging menu tab listing the conversations of a platform. */
export function unimsgTabId(platform) {
    return `unimsg_${platform}`;
}

const order = (key) => {
    const index = Object.keys(PLATFORMS).indexOf(key);
    return index === -1 ? Object.keys(PLATFORMS).length : index;
};

patch(MessagingMenu.prototype, {
    setup() {
        super.setup(...arguments);
        // One tab per platform the user has an account for (WhatsApp, Telegram, ...).
        this.unimsgTabs = fields.Many("MessagingMenuTab", {
            compute() {
                if (this.store.self_user?.share !== false) {
                    return [];
                }
                const platforms = this.store.self_user?.res_users_settings_id?.unimsg_platforms ?? [];
                return platforms.map((key) => {
                    const platform = getPlatform(key);
                    const id = unimsgTabId(key);
                    return {
                        id,
                        icon: "",
                        iconClass: `o-unimsg-platformTabIcon o-unimsg-platform-${key}`,
                        // after the core tabs, in the order of the platform table
                        sequence: 106 + order(key) / 10,
                        label: key === "other" ? _t("Other") : platform.label,
                        emptyState: {
                            title: _t("No %(platform)s conversations yet.", {
                                platform: platform.label,
                            }),
                        },
                        filters: [
                            {
                                id: `${id}_unread`,
                                text: _t("Unread"),
                                includesChannel: (c) =>
                                    Boolean(c.importantCounter ?? c.needactionCounter),
                            },
                        ],
                        includesChannel: (c) =>
                            c.channel_type === "unimsg" &&
                            c.unimsg_platform === key &&
                            (c.self_member_id?.is_pinned || c.isLocallyPinned),
                        recordType: "discuss.channel",
                    };
                });
            },
            eager: true,
        });
    },
});
