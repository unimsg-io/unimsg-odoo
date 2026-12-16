import { ImStatus, imStatusDataRegistry } from "@mail/core/common/im_status";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

// Fallback data (icon font, title) of the contact of a unimsg conversation.
// The brand image of the platform is rendered by the ``unimsg.ImStatus`` template.
imStatusDataRegistry.add(
    "unimsg",
    {
        condition: ({ member }) => Boolean(member?.eq(member.channel_id?.unimsgMember)),
        icon: "forum",
        iconClass: "text-success",
        title: _t("Unimsg User"),
    },
    { sequence: 30 }
);

patch(ImStatus.prototype, {
    /** Platform of the contact of a unimsg channel, nothing for other members. */
    get unimsgPlatform() {
        const member = this.member();
        return member?.eq(member.channel_id?.unimsgMember)
            ? member.channel_id.unimsgPlatform
            : undefined;
    },
});
