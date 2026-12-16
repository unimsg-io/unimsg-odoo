import { Message } from "@mail/core/common/message_model";
import { patch } from "@web/core/utils/patch";

patch(Message.prototype, {
    setup() {
        super.setup(...arguments);
        /** @type {string|undefined} state of the related unimsg message */
        this.unimsgStatus = undefined;
        /** @type {string|undefined} */
        this.unimsgPlatformKey = undefined;
        this.unimsgDegraded = undefined;
        this.unimsgForwarded = undefined;
    },
    get editable() {
        return this.channel_id?.channel_type !== "unimsg" && super.editable;
    },
    /** @override */
    get canReplyTo() {
        return super.canReplyTo && !this.thread?.composer?.threadExpired;
    },
    get isTranslatable() {
        return (
            super.isTranslatable ||
            (this.store.hasMessageTranslationFeature &&
                !this.isEmpty &&
                !this.isBodyEmpty &&
                this.channel_id?.channel_type === "unimsg" &&
                this.store.self_user?.share === false)
        );
    },
    showSeenIndicator(thread) {
        return super.showSeenIndicator(thread) && this.unimsgStatus !== "error";
    },
});
