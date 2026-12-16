import { ComposerAction, registerComposerAction } from "@mail/core/common/composer_actions";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

registerComposerAction("revive-unimsg-conversation", {
    condition: ({ composer, owner }) =>
        composer.thread?.channel?.channel_type === "unimsg" && owner.isUnimsgInactive,
    icon: "forum",
    name: _t("Revive Unimsg Conversation"),
    onSelected: ({ owner }) => owner.onClickReviveUnimsg(),
    sequenceQuick: 10,
});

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
        if (owner.isUnimsgInactive && this.id !== "revive-unimsg-conversation") {
            return true;
        }
        return super._disabledCondition(...arguments);
    },
});
