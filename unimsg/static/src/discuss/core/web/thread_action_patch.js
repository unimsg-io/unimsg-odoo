import { ThreadAction } from "@mail/core/common/thread_actions";
import { patch } from "@web/core/utils/patch";

patch(ThreadAction.prototype, {
    _condition({ action, channel, owner, store }) {
        if (
            channel?.channel_type === "unimsg" &&
            action.id === "advanced-settings" &&
            channel.unimsg_partner_id?.notEq(store.self_user?.partner_id) &&
            !owner.isDiscussContent
        ) {
            return true;
        }
        return super._condition(...arguments);
    },
});
