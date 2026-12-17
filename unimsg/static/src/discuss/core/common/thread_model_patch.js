import { fields } from "@mail/core/common/record";
import { Thread } from "@mail/core/common/thread_model";
import { patch } from "@web/core/utils/patch";

/** @type {import("models").Thread} */
const threadPatch = {
    setup() {
        super.setup(...arguments);
        this.unimsg_partner_id = fields.One("res.partner");
        this.unimsgMember = fields.One("discuss.channel.member", {
            /** @this {import("models").Thread} */
            compute() {
                return (
                    this.channel_type === "unimsg" &&
                    this.channel_member_ids.find((member) =>
                        member.partner_id?.eq(this.unimsg_partner_id)
                    )
                );
            },
        });
    },
    _computeOfflineMembers() {
        const res = super._computeOfflineMembers();
        if (this.channel_type === "unimsg") {
            return res.filter((member) => member.partner_id?.notEq(this.unimsg_partner_id));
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
