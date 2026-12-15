import { Message } from "@mail/core/common/message";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

import { getPlatform } from "./platforms";

patch(Message.prototype, {
    get showSeenIndicator() {
        return super.showSeenIndicator && this.message.unimsgStatus !== "error";
    },
    /**
     * @param {MouseEvent} ev
     */
    async onClick(ev) {
        const id = Number(ev.target.dataset.oeId);
        if (ev.target.closest(".o_unimsg_channel_redirect")) {
            ev.preventDefault();
            let thread = await this.store.Thread.getOrFetch({ model: "discuss.channel", id });
            if (!thread?.hasSelfAsMember) {
                await this.env.services.orm.call("discuss.channel", "add_members", [[id]], {
                    partner_ids: [this.store.self.id],
                });
                thread = await this.store.Thread.getOrFetch({ model: "discuss.channel", id });
            }
            thread.open();
            return;
        }
        super.onClick(ev);
    },

    get unimsgPlatform() {
        // the platform of the account that sent/received the message, so the
        // chatter of a record (no Discuss channel) shows the right channel icon
        return getPlatform(
            this.message.unimsgPlatformKey || this.message.thread?.unimsg_platform
        );
    },

    getUnimsgStatusIcon() {
        const statusIcons = {
            outgoing: "fa-clock-o",
            sent: "fa-check",
            delivered: "fa-check-circle-o",
            read: "fa-check-circle",
            replied: "fa-reply",
            received: "fa-check",
            error: "fa-exclamation-circle",
            bounced: "fa-ban",
            cancel: "fa-times-circle",
        };
        return statusIcons[this.message.unimsgStatus] || "fa-question-circle-o";
    },

    getUnimsgStatusClass() {
        const statusClasses = {
            outgoing: "text-warning",
            sent: "text-success",
            delivered: "text-success",
            read: "text-success",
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
