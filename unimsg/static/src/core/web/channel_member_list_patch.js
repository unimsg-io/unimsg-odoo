import { ChannelMemberList } from "@mail/discuss/core/common/channel_member_list";
import { patch } from "@web/core/utils/patch";

patch(ChannelMemberList.prototype, {
    canOpenChatWith(member) {
        return (
            super.canOpenChatWith(member) && member.persona.notEq(member.thread.unimsg_partner_id)
        );
    },
});
