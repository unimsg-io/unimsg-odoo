import { Record } from "@mail/core/common/record";
import { Thread } from "@mail/core/common/thread_model";
import { patch } from "@web/core/utils/patch";

/** @type {import("models").Thread} */
const threadPatch = {
    setup() {
        super.setup(...arguments);
        this.unimsg_partner_id = Record.one("Persona");
        this.unimsgMember = Record.one("ChannelMember", {
            /** @this {import("models").Thread} */
            compute() {
                return (
                    this.channel_type === "unimsg" &&
                    this.channelMembers.find((member) =>
                        member.persona?.eq(this.unimsg_partner_id)
                    )
                );
            },
        });
    },
    _computeOfflineMembers() {
        const res = super._computeOfflineMembers();
        if (this.channel_type === "unimsg") {
            return res.filter((member) => member.persona?.notEq(this.unimsg_partner_id));
        }
        return res;
    },
    computeCorrespondent() {
        const correspondent = super.computeCorrespondent();
        if (this.channel_type === "unimsg" && !correspondent) {
            return this.unimsgMember;
        }
        return correspondent;
    },
    get hasMemberList() {
        return this.channel_type === "unimsg" || super.hasMemberList;
    },
};

patch(Thread.prototype, threadPatch);
