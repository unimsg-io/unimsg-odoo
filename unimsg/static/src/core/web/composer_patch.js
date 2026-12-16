import { Composer } from "@mail/core/common/composer";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

patch(Composer.prototype, {
    setup() {
        super.setup();
        this.action = useService("action");
    },

    get isRevivingUnimsg() {
        return this.isUnimsgThread;
    },

    /** Open the template wizard on the conversation to reopen the window. */
    onClickReviveUnimsg() {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Send Unimsg Message"),
                res_model: "unimsg.composer",
                view_mode: "form",
                views: [[false, "form"]],
                target: "new",
                context: {
                    active_model: "discuss.channel",
                    active_id: this.thread.id,
                },
            },
            { onClose: () => this.thread.fetchMessages() }
        );
    },
});
