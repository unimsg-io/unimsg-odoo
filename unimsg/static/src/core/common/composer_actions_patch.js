import { ComposerAction } from "@mail/core/common/composer_actions";
import { patch } from "@web/core/utils/patch";

patch(ComposerAction.prototype, {
    _condition({ composer, owner }) {
        if (
            ["upload-files", "voice-start"].includes(this.id) &&
            owner.isUnimsgThread &&
            (composer.attachments.length >= owner.unimsgMaxAttachments ||
                owner.voiceRecorder?.recording)
        ) {
            return false;
        }
        return super._condition(...arguments);
    },
    _disabledCondition({ composer, owner }) {
        if (
            composer.targetThread?.channel_type === "unimsg" &&
            owner.isUnimsgInactive &&
            this.id !== "more-actions"
        ) {
            return true;
        }
        return super._disabledCondition(...arguments);
    },
});
