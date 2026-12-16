import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";

import { Component, usePlugin } from "@odoo/owl";
import { ActionManagerPlugin } from "@web/webclient/actions/action_plugin";

export class SendUnimsgButton extends Component {
    static template = "unimsg.SendUnimsgButton";
    static props = ["*"];

    setup() {
        this.action = usePlugin(ActionManagerPlugin);
        this.title = _t("Send Unimsg Message");
    }

    async onClick() {
        await this.props.record.save();
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                target: "new",
                name: this.title,
                res_model: "unimsg.composer",
                views: [[false, "form"]],
                context: {
                    ...user.context,
                    active_model: this.props.record.resModel,
                    active_id: this.props.record.resId,
                    default_phone: this.props.record.data[this.props.name],
                },
            },
            {
                onClose: () => {
                    this.props.record.load();
                    this.props.record.model.notify();
                },
            }
        );
    }
}
