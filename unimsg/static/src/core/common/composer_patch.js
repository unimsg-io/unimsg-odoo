import { Composer } from "@mail/core/common/composer";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

import { onWillDestroy, useEffect } from "@odoo/owl";

patch(Composer.prototype, {
    setup() {
        super.setup();
        this.composerDisableCheckTimeout = null;
        useEffect(() => {
            clearTimeout(this.composerDisableCheckTimeout);
            this.checkComposerDisabled();
        });
        onWillDestroy(() => clearTimeout(this.composerDisableCheckTimeout));
    },

    get isUnimsgThread() {
        return this.thread?.channel?.channel_type === "unimsg";
    },

    get isUnimsgInactive() {
        return this.isUnimsgThread && !this.state.active;
    },

    get placeholder() {
        if (this.isUnimsgInactive && this.props.composer.threadExpired) {
            return _t(
                "Can't send message as it has been %s hours since the last message of the User.",
                this.thread.channel.window_hours || 24
            );
        }
        return super.placeholder;
    },

    checkComposerDisabled() {
        if (!this.isUnimsgThread) {
            return;
        }
        if (!this.thread.channel.unimsgWindowActive) {
            // No reply window on this platform: never disable.
            this.state.active = true;
            this.props.composer.threadExpired = false;
            return;
        }
        const delta = this.thread.channel.unimsg_channel_valid_until.ts - Date.now();
        if (delta <= 0) {
            this.state.active = false;
            this.props.composer.threadExpired = true;
        } else {
            this.state.active = true;
            this.props.composer.threadExpired = false;
            // setTimeout overflows above 2^31-1 ms; re-check at most every 24 days.
            this.composerDisableCheckTimeout = setTimeout(
                () => this.checkComposerDisabled(),
                Math.min(delta, 2 ** 31 - 1)
            );
        }
    },

    get areAllActionsDisabled() {
        return (
            super.areAllActionsDisabled || (this.isUnimsgInactive && !this.isRevivingUnimsg)
        );
    },

    /** Overridden where the revive wizard can be opened (backend). */
    get isRevivingUnimsg() {
        return false;
    },

    get allowUpload() {
        return (
            super.allowUpload &&
            !(
                this.isUnimsgThread &&
                this.props.composer.attachments.length >= this.unimsgMaxAttachments
            )
        );
    },

    get isMultiUpload() {
        return super.isMultiUpload && !(this.isUnimsgThread && this.unimsgMaxAttachments === 1);
    },

    /** @override */
    get isSendButtonDisabled() {
        return super.isSendButtonDisabled || this.isUnimsgInactive;
    },

    get unimsgMaxAttachments() {
        return this.thread?.channel?.unimsgPlatform.maxAttachments ?? 1;
    },

    onDropFile(ev) {
        this.processFileUploading(ev, super.onDropFile.bind(this));
    },

    onPaste(ev) {
        if (ev.clipboardData.files.length === 0) {
            return super.onPaste(ev);
        }
        this.processFileUploading(ev, super.onPaste.bind(this));
    },

    processFileUploading(ev, superCb) {
        if (this.isUnimsgThread) {
            const files = ev.dataTransfer?.files || ev.clipboardData?.files || [];
            const max = this.unimsgMaxAttachments;
            if (this.props.composer.attachments.length + files.length > max) {
                ev.preventDefault();
                this.env.services.notification.add(
                    _t("Only one attachment is allowed for each message"),
                    { type: "warning" }
                );
                return;
            }
        }
        superCb(ev);
    },
});
