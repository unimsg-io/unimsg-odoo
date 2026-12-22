import { mailModels } from "@mail/../tests/mail_test_helpers";
import { defineModels } from "@web/../tests/web_test_helpers";

import { DiscussChannel } from "./mock_server/mock_models/discuss_channel";
import { MailMessage } from "./mock_server/mock_models/mail_message";
import { MailThread } from "./mock_server/mock_models/mail_thread";
import { ResUsersSettings } from "./mock_server/mock_models/res_users_settings";
import { UnimsgComposer } from "./mock_server/mock_models/unimsg_composer";
import { UnimsgMessage } from "./mock_server/mock_models/unimsg_message";
import { UnimsgTemplate } from "./mock_server/mock_models/unimsg_template";

export function defineUnimsgModels() {
    return defineModels(unimsgModels);
}

export const unimsgModels = {
    ...mailModels,
    DiscussChannel,
    MailMessage,
    MailThread,
    ResUsersSettings,
    UnimsgComposer,
    UnimsgMessage,
    UnimsgTemplate,
};

/**
 * Default values of a channel of the given platform; the reply window is only
 * enforced on platforms that have one.
 * @param {string} [platform="whatsapp"]
 * @param {object} [extra]
 */
export function unimsgChannelValues(platform = "whatsapp", extra = {}) {
    return {
        channel_type: "unimsg",
        unimsg_platform: platform,
        unimsg_window_enforced: platform === "whatsapp",
        ...extra,
    };
}

/**
 * Id of the Discuss tab listing the conversations of a platform.
 * @param {string} [platform="whatsapp"]
 */
export function unimsgTabId(platform = "whatsapp") {
    return `discuss.tab_unimsg_${platform}`;
}
