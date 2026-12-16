import { Store } from "@mail/core/common/store_service";
import { patch } from "@web/core/utils/patch";

patch(Store.prototype, {
    async getMessagePostParams({ thread }) {
        const params = await super.getMessagePostParams(...arguments);

        if (thread.channel?.channel_type === "unimsg") {
            params.post_data.message_type = "unimsg_message";
        }
        return params;
    },
});
