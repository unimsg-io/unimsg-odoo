import { t } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { PhoneField, phoneField, phoneFieldProps } from "@web/views/fields/phone/phone_field";

phoneFieldProps.enableUnimsgButton = t.boolean().optional(true);

patch(PhoneField.prototype, {
    setup() {
        super.setup();
        this.action = useService("action");
    },
    get actionButtons() {
        if (!this.props.enableUnimsgButton || !this.value) {
            return super.actionButtons;
        }
        return [
            ...super.actionButtons,
            { icon: "forum", name: _t("Unimsg"), onSelected: () => this.openUnimsgComposer() },
        ];
    },
    async openUnimsgComposer() {
        const { record, name } = this.props;
        await record.save();
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                target: "new",
                name: _t("Send Unimsg Message"),
                res_model: "unimsg.composer",
                views: [[false, "form"]],
                context: {
                    ...user.context,
                    active_model: record.resModel,
                    active_id: record.resId,
                    default_phone: record.data[name],
                },
            },
            {
                onClose: () => {
                    record.load();
                    record.model.notify();
                },
            }
        );
    },
});

const patchDescr = {
    extractProps({ options }) {
        const props = super.extractProps(...arguments);
        props.enableUnimsgButton = options.enable_unimsg;
        return props;
    },
    supportedOptions: [
        ...(phoneField.supportedOptions ? phoneField.supportedOptions : []),
        {
            label: _t("Enable Unimsg"),
            name: "enable_unimsg",
            type: "boolean",
            default: true,
        },
    ],
};

patch(phoneField, patchDescr);
