import { mailModels } from "@mail/../tests/mail_test_helpers";
import { mailDataHelpers } from "@mail/../tests/mock_server/mail_mock_server";

import { fields, makeKwArgs } from "@web/../tests/web_test_helpers";
import { serializeDateTime } from "@web/core/l10n/dates";

const { DateTime } = luxon;

export class DiscussChannel extends mailModels.DiscussChannel {
    unimsg_channel_valid_until = fields.Datetime({
        default: () => serializeDateTime(DateTime.local().plus({ days: 1 })),
    });
    unimsg_platform = fields.Char({ default: "whatsapp" });
    unimsg_account_id = fields.Integer();
    unimsg_window_enforced = fields.Boolean({ default: true });

    /**
     * @override
     * @type {typeof mailModels.DiscussChannel["prototype"]["_to_store"]}
     */
    _to_store(store, fields) {
        /** @type {import("mock_models").ResPartner} */
        const ResPartner = this.env["res.partner"];

        super._to_store(...arguments);
        if (fields && Array.isArray(fields) && fields.length) {
            return;
        }
        const channels = this._filter([
            ["id", "in", this.map((channel) => channel.id)],
            ["channel_type", "=", "unimsg"],
        ]);
        for (const channel of channels) {
            store._add_record_fields(this.browse(channel.id), {
                unimsg_channel_valid_until: channel.unimsg_channel_valid_until || false,
                unimsg_platform: channel.unimsg_platform || false,
                unimsg_account_id: channel.unimsg_account_id || false,
                unimsg_window_enforced: Boolean(channel.unimsg_window_enforced),
                unimsg_partner_id: mailDataHelpers.Store.one(
                    ResPartner.browse(channel.unimsg_partner_id),
                    makeKwArgs({ only_id: true })
                ),
            });
        }
    }

    /**
     * @override
     * @type {typeof mailModels.DiscussChannel["prototype"]["_types_allowing_seen_infos"]}
     */
    _types_allowing_seen_infos() {
        return super._types_allowing_seen_infos(...arguments).concat(["unimsg"]);
    }
}
