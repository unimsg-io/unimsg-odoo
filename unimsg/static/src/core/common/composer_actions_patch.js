import { ComposerAction } from "@mail/core/common/composer_actions";
import { patch } from "@web/core/utils/patch";

patch(ComposerAction.prototype, {
    _condition({ composer, owner }) {
        if (
            this.id === "voice-start" &&
            owner.isUnimsgThread &&
            composer.attachments.length >= owner.unimsgMaxAttachments
        ) {
            return false;
        }
        return super._condition(...arguments);
    },
    _disabledCondition({ owner }) {
        return owner.isUnimsgInactive || super._disabledCondition(...arguments);
    },
});
