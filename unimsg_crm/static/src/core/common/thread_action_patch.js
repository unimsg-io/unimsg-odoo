import { patch } from "@web/core/utils/patch";
import { ThreadAction } from "@mail/core/common/thread_actions";

// The "create-lead" action and ``store.has_access_create_lead`` are provided by
// crm_livechat; this only makes the action available on unimsg conversations.
patch(ThreadAction.prototype, {
    _condition({ action, channel, owner, store }) {
        if (
            channel?.channel_type === "unimsg" &&
            action.id === "create-lead" &&
            store.has_access_create_lead &&
            !owner.isDiscussSidebarChannelActions
        ) {
            return true;
        }
        return super._condition(...arguments);
    },
});
