import { Store } from "@mail/core/common/store_service";
import { patch } from "@web/core/utils/patch";

patch(Store.prototype, {
    async getMessagePostParams({ thread }) {
        const params = await super.getMessagePostParams(...arguments);

        if (thread.channel_type === "unimsg") {
            params.post_data.message_type = "unimsg_message";
        }
        return params;
    },

    async openUnimsgChannel(id, name) {
        const thread = this.Thread.insert({
            channel_type: "unimsg",
            id,
            model: "discuss.channel",
            name,
        });
        if (!thread.avatarCacheKey) {
            thread.avatarCacheKey = "hello";
        }
        if (!thread.hasSelfAsMember) {
            const data = await this.env.services.orm.call(
                "discuss.channel",
                "unimsg_channel_join_and_pin",
                [[id]]
            );
            this.insert(data);
        } else if (!thread.is_pinned) {
            thread.pin();
        }
        thread.open();
    },
});
