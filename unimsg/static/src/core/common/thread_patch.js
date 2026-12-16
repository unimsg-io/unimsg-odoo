import { Thread } from "@mail/core/common/thread";
import { patch } from "@web/core/utils/patch";

patch(Thread.prototype, {
    isSquashed(msg, prevMsg) {
        if (msg.unimsgStatus === "error") {
            return false;
        }
        return super.isSquashed(msg, prevMsg);
    },

    get isUnimsgThreadDisabled() {
        return Boolean(
            this.channel?.channel_type === "unimsg" &&
                this.props.thread.composer?.threadExpired
        );
    },
});
