import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { PhoneField, phoneField, formPhoneField } from "@web/views/fields/phone/phone_field";
import { SendUnimsgButton } from "../unimsg_button/unimsg_button";

patch(PhoneField, {
    components: {
        ...PhoneField.components,
        SendUnimsgButton,
    },
    defaultProps: {
        ...PhoneField.defaultProps,
        enableUnimsgButton: true,
    },
    props: {
        ...PhoneField.props,
        enableUnimsgButton: { type: Boolean, optional: true },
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
patch(formPhoneField, patchDescr);
