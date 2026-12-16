import { DiscussAvatar } from "@mail/core/common/discuss_avatar";
import { patch } from "@web/core/utils/patch";

patch(DiscussAvatar.prototype, {
    get isUnimsgMember() {
        return Boolean(this.channelMember?.eq(this.channelMember.channel_id?.unimsgMember));
    },
    get showIcon() {
        return super.showIcon || this.isUnimsgMember;
    },
    get imStatusData() {
        // the platform logo is an image: cut a plain rounded shape, not a glyph
        return this.isUnimsgMember ? undefined : super.imStatusData;
    },
});
