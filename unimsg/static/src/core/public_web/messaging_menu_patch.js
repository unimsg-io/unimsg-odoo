import { MessagingMenu } from "@mail/core/public_web/messaging_menu";
import { ThreadIcon } from "@mail/core/common/thread_icon";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

patch(MessagingMenu, {
    components: { ...MessagingMenu.components, ThreadIcon },
});

patch(MessagingMenu.prototype, {
    get _tabs() {
        const items = super._tabs;
        const hasUnimsg = Object.values(this.store.Thread.records).some(
            ({ channel_type }) => channel_type === "unimsg"
        );
        if (hasUnimsg) {
            items.push({
                counter: this.store.discuss.unimsg.threadsWithCounter.length,
                icon: "o-unimsg-logoIcon",
                id: "unimsg",
                label: _t("Unimsg"),
                sequence: 80,
            });
        }
        return items;
    },
});
