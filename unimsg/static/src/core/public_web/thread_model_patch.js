import { Thread } from "@mail/core/common/thread_model";
import { patch } from "@web/core/utils/patch";

patch(Thread.prototype, {
    _computeDiscussAppCategory() {
        return this.channel_type === "unimsg"
            ? this.store.discuss.unimsg
            : super._computeDiscussAppCategory();
    },
});
