import { mailModels } from "@mail/../tests/mail_test_helpers";

import { fields } from "@web/../tests/web_test_helpers";
import { serializeDateTime } from "@web/core/l10n/dates";

const { DateTime } = luxon;

const isUnimsgChannel = (channel) => channel.channel_type === "unimsg";

export class DiscussChannel extends mailModels.DiscussChannel {
    unimsg_channel_valid_until = fields.Datetime({
        default: () => serializeDateTime(DateTime.local().plus({ days: 1 })),
    });
    unimsg_platform = fields.Char({ default: "whatsapp" });
    unimsg_window_enforced = fields.Boolean({ default: true });

    /** @override */
    _store_channel_fields(res) {
        super._store_channel_fields(res);
        res.one("group_public_id", ["full_name"], { predicate: isUnimsgChannel });
        res.attr("unimsg_channel_valid_until", undefined, { predicate: isUnimsgChannel });
        res.one("unimsg_partner_id", [], { predicate: isUnimsgChannel });
        res.attr("unimsg_platform", undefined, { predicate: isUnimsgChannel });
        res.attr("unimsg_window_enforced", undefined, { predicate: isUnimsgChannel });
    }

    /**
     * @override
     * @type {typeof mailModels.DiscussChannel["prototype"]["_types_allowing_seen_infos"]}
     */
    _types_allowing_seen_infos() {
        return super._types_allowing_seen_infos(...arguments).concat(["unimsg"]);
    }
}
