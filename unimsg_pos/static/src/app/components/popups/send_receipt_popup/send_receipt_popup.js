import { patch } from "@web/core/utils/patch";
import { SendReceiptPopup } from "@point_of_sale/app/components/popups/send_receipt_popup/send_receipt_popup";

patch(SendReceiptPopup.prototype, {
    showPhoneInput() {
        return super.showPhoneInput() || this.pos.config.unimsg_enabled;
    },
    actionSendReceiptOnUnimsg() {
        this.sendReceipt.call({
            action: "action_sent_receipt_on_unimsg",
            destination: this.state.phone,
            name: "Unimsg",
        });
    },
    get sendList() {
        const list = super.sendList;
        if (this.pos.config.unimsg_enabled) {
            list.find((item) => item.model === "phone").buttons.push({
                click: () => this.actionSendReceiptOnUnimsg(),
                status:
                    this.sendReceipt.lastArgs?.[0]?.name === "Unimsg" && this.sendReceipt.status,
                icon: "forum",
                iconClass: "oi-lg",
                disabled: () => !this.isValidPhone,
            });
        }
        return list;
    },
});
