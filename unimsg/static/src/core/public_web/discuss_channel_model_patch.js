import { DiscussChannel } from "@mail/discuss/core/common/discuss_channel_model";

import { patch } from "@web/core/utils/patch";

patch(DiscussChannel.prototype, {
    get autoOpenChatWindowOnNewMessage() {
        if (this.channel_type === "unimsg") {
            // per-user setting pushed by the server; opens by default
            return (
                this.store.self_user?.res_users_settings_id?.unimsg_auto_open_chat_window ?? true
            );
        }
        return super.autoOpenChatWindowOnNewMessage;
    },
    showThreadIcon() {
        return this.channel_type === "unimsg" || super.showThreadIcon(...arguments);
    },
});
