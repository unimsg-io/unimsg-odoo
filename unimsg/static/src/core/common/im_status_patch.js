import { ImStatus } from "@mail/core/common/im_status";
import { patch } from "@web/core/utils/patch";

patch(ImStatus.prototype, {
    /** Platform of the contact of a unimsg channel, nothing for other members. */
    get unimsgPlatform() {
        const member = this.member();
        return member?.eq(member.channel_id?.unimsgMember)
            ? member.channel_id.unimsgPlatform
            : undefined;
    },
});
