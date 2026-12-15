import { Thread } from "@mail/core/common/thread_model";
import { patch } from "@web/core/utils/patch";
import { deserializeDateTime } from "@web/core/l10n/dates";

import { toRaw } from "@odoo/owl";

import { getPlatform } from "./platforms";

patch(Thread.prototype, {
    get importantCounter() {
        if (this.channel_type === "unimsg") {
            return this.selfMember?.message_unread_counter || this.message_needaction_counter;
        }
        return super.importantCounter;
    },
    get autoOpenChatWindowOnNewMessage() {
        if (this.channel_type === "unimsg") {
            // per-user setting pushed by the server; defaults to the reference behaviour
            return this.store.settings?.unimsg_auto_open_chat_window ?? true;
        }
        return super.autoOpenChatWindowOnNewMessage;
    },
    get canLeave() {
        return this.channel_type !== "unimsg" && super.canLeave;
    },
    get canUnpin() {
        if (this.channel_type === "unimsg") {
            return this.importantCounter === 0;
        }
        return super.canUnpin;
    },

    get avatarUrl() {
        if (this.channel_type === "unimsg" && this.correspondent) {
            return this.correspondent.persona.avatarUrl;
        }
        return super.avatarUrl;
    },

    get isChatChannel() {
        return this.channel_type === "unimsg" || super.isChatChannel;
    },

    get unimsgPlatform() {
        return getPlatform(this.unimsg_platform);
    },

    get unimsgChannelValidUntilDatetime() {
        if (!this.unimsg_channel_valid_until) {
            return undefined;
        }
        return toRaw(deserializeDateTime(this.unimsg_channel_valid_until));
    },

    /** True when the platform enforces a reply window and a deadline is known. */
    get unimsgWindowActive() {
        return Boolean(
            this.channel_type === "unimsg" &&
                this.unimsg_window_enforced &&
                this.unimsgChannelValidUntilDatetime
        );
    },
});
