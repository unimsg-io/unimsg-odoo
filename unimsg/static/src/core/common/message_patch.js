import { Message } from "@mail/core/common/message";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

import { getPlatform } from "./platforms";

patch(Message.prototype, {
    /**
     * @param {MouseEvent} ev
     */
    async onClick(ev) {
        const id = Number(ev.target.dataset.oeId);
        if (ev.target.closest(".o_unimsg_channel_redirect")) {
            ev.preventDefault();
            let channel = await this.store["discuss.channel"].getOrFetch(id);
            if (!channel?.self_member_id) {
                await this.store.fetchStoreData("/discuss/channel/add_members", {
                    channel_id: id,
                    user_ids: [this.store.self_user.id],
                });
                channel = await this.store["discuss.channel"].getOrFetch(id);
            }
            channel.open();
            return;
        }
        super.onClick(ev);
    },

    get unimsgPlatform() {
        // the platform of the account that sent/received the message, so the
        // chatter of a record (no Discuss channel) shows the right channel icon
        return getPlatform(
            this.message.unimsgPlatformKey || this.message.channel_id?.unimsg_platform
        );
    },

    getUnimsgStatusIcon() {
        const statusIcons = {
            outgoing: "schedule",
            sent: "check",
            delivered: "check_circle",
            read: "check_circle",
            replied: "reply",
            received: "check",
            error: "error",
            bounced: "block",
            cancel: "cancel",
        };
        return statusIcons[this.message.unimsgStatus] || "help";
    },

    getUnimsgStatusClass() {
        const statusClasses = {
            outgoing: "text-warning",
            sent: "text-success",
            delivered: "text-success",
            read: "oi-filled text-success",
            replied: "text-success",
            received: "text-success",
            error: "text-danger",
            bounced: "text-danger",
            cancel: "text-danger",
        };
        return statusClasses[this.message.unimsgStatus] || "text-muted";
    },

    getUnimsgStatusTitle() {
        const statusTitles = {
            outgoing: _t("The message is being processed."),
            sent: _t("The message has been sent."),
            delivered: _t("The message has been successfully delivered."),
            read: _t("The message has been read by the recipient."),
            replied: _t("The recipient has replied to the message."),
            received: _t("The message has been successfully received."),
            error: _t("There was an issue sending this message."),
            bounced: _t("The message has been bounced."),
            cancel: _t("The message has been canceled."),
        };
        return (
            statusTitles[this.message.unimsgStatus] ||
            _t("The status of this message is currently unknown.")
        );
    },

    get unimsgDegradedTitle() {
        return _t("Delivered as plain text on this channel");
    },
});
