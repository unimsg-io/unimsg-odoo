import { MEMBER_CATEGORIES } from "@mail/discuss/core/common/channel_member_list";
import { DiscussChannel } from "@mail/discuss/core/common/discuss_channel_model";
import { fields } from "@mail/model/export";

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

import { getPlatform } from "@unimsg/core/common/platforms";

MEMBER_CATEGORIES.push({
    sequence: 25,
    getMembers: (channel) => (channel.unimsgMember ? [channel.unimsgMember] : []),
    label: _t("Contact"),
    showCount: false,
});

/** @type {import("models").DiscussChannel} */
const discussChannelPatch = {
    setup() {
        super.setup(...arguments);
        /** @type {string|undefined} */
        this.unimsg_platform = undefined;
        /** @type {boolean|undefined} */
        this.unimsg_window_enforced = undefined;
        /** @type {number|undefined} */
        this.window_hours = undefined;
        this.unimsg_channel_valid_until = fields.Datetime();
        this.unimsg_partner_id = fields.One("res.partner");
        this.unimsg_account_id = fields.One("unimsg.account");
        this.unimsgMember = this.computed(() => {
            if (this.channel_type !== "unimsg") {
                return;
            }
            return this.channel_member_ids.find((member) =>
                member.partner_id?.eq(this.unimsg_partner_id)
            );
        });
    },
    get unimsgPlatform() {
        return getPlatform(this.unimsg_platform);
    },
    /** True when the platform enforces a reply window and a deadline is known. */
    get unimsgWindowActive() {
        return Boolean(
            this.channel_type === "unimsg" &&
                this.unimsg_window_enforced &&
                this.unimsg_channel_valid_until
        );
    },
    get importantCounter() {
        if (this.channel_type === "unimsg") {
            return this.self_member_id?.message_unread_counter || this.message_needaction_counter;
        }
        return super.importantCounter;
    },
    get chatChannelTypes() {
        return [...super.chatChannelTypes, "unimsg"];
    },
    get memberListTypes() {
        return [...super.memberListTypes, "unimsg"];
    },
    get allowedToRenameChannelTypes() {
        return [...super.allowedToRenameChannelTypes, "unimsg"];
    },
    get allowedToLeaveChannelTypes() {
        return [...super.allowedToLeaveChannelTypes, "unimsg"];
    },
    get isAllowedToLeave() {
        if (this.channel_type !== "unimsg") {
            return super.isAllowedToLeave;
        }
        const hasOtherAgent = this.channel_member_ids.some(
            (m) => m.notEq(this.unimsgMember) && m.notEq(this.self_member_id)
        );
        return super.isAllowedToLeave && hasOtherAgent;
    },
    async leaveChannel() {
        if (this.channel_type === "unimsg") {
            await this.askLeaveConfirmation(
                _t(
                    "You are about to leave this conversation and will no longer have access to it unless you are invited again. Are you sure you want to continue?"
                )
            );
        }
        return super.leaveChannel();
    },
    computeCorrespondent() {
        const correspondent = super.computeCorrespondent();
        if (this.channel_type === "unimsg" && !correspondent) {
            return this.unimsgMember;
        }
        return correspondent;
    },
    _computeUnknownStatusMembers() {
        const res = super._computeUnknownStatusMembers();
        if (this.channel_type === "unimsg") {
            return res.filter((member) => member.partner_id?.notEq(this.unimsg_partner_id));
        }
        return res;
    },
};
patch(DiscussChannel.prototype, discussChannelPatch);
