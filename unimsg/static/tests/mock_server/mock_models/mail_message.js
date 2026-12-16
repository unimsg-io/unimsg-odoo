import { mailModels } from "@mail/../tests/mail_test_helpers";

export class MailMessage extends mailModels.MailMessage {
    /** @override */
    _store_message_fields(res) {
        /** @type {import("mock_models").UnimsgMessage} */
        const UnimsgMessage = this.env["unimsg.message"];

        super._store_message_fields(...arguments);
        const find = (message) =>
            UnimsgMessage.search_read([["mail_message_id", "=", message.id]])[0];
        const predicate = (message) =>
            message.message_type === "unimsg_message" && Boolean(find(message));
        res.attr("unimsgStatus", (message) => find(message).state, { predicate });
        res.attr("unimsgDegraded", (message) => Boolean(find(message).degraded), { predicate });
        res.attr("unimsgPlatformKey", (message) => find(message).platform || false, { predicate });
    }
}
