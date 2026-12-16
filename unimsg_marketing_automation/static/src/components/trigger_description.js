import { _t } from "@web/core/l10n/translation";

/**
 * @param {string} triggerType
 * @param {string} message name of the template of the triggering activity
 * @returns {string|undefined} undefined when it is not a unimsg trigger
 */
export function getUnimsgTriggerDescription(triggerType, message) {
    switch (triggerType) {
        case "unimsg_click":
            return _t('Clicked in "%(message)s"', { message });
        case "unimsg_not_click":
            return _t('Didn\'t click in "%(message)s"', { message });
        case "unimsg_open":
            return _t('Read "%(message)s"', { message });
        case "unimsg_not_open":
            return _t('Didn\'t read "%(message)s"', { message });
        case "unimsg_reply":
            return _t('Replied to "%(message)s"', { message });
        case "unimsg_not_reply":
            return _t('Didn\'t reply to "%(message)s"', { message });
        case "unimsg_bounce":
            return _t('"%(message)s" bounced', { message });
    }
}
