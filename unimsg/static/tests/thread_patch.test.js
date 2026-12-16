import { Composer } from "@mail/core/common/composer";
import { contains, openDiscuss, start, startServer } from "@mail/../tests/mail_test_helpers";
import { Store } from "@mail/../tests/mock_server/store";

import { beforeEach, describe, test } from "@odoo/hoot";
import { serializeDateTime } from "@web/core/l10n/dates";
import { patchWithCleanup } from "@web/../tests/web_test_helpers";
import { defineUnimsgModels } from "@unimsg/../tests/unimsg_test_helpers";

const { DateTime } = luxon;

describe.current.tags("desktop");
defineUnimsgModels();

beforeEach(() => {
    patchWithCleanup(Composer.prototype, {
        isEventTrusted() {
            return true;
        },
    });
});

test("'Conversation Closed' banner is visible only in expired unimsg channels", async () => {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({
        name: "WhatsApp",
        channel_type: "unimsg",
        unimsg_channel_valid_until: serializeDateTime(DateTime.local().minus({ minutes: 1 })),
    });
    await start();
    await openDiscuss(channelId);
    await contains(".o-mail-Thread-banner", {
        text: "This conversation has been closed as the reply window has expired. Send a template to reopen it.",
    });

    // Reopened conversation has no banner
    const [channel] = pyEnv["discuss.channel"].search_read([["id", "=", channelId]]);
    pyEnv["bus.bus"]._sendone(
        channel,
        "mail.record/insert",
        new Store()
            .add(pyEnv["discuss.channel"].browse(channelId), (res) =>
                res.attr("unimsg_channel_valid_until", DateTime.utc().plus({ days: 1 }).toSQL())
            )
            .as_dict()
    );
    await contains(".o-mail-Thread-banner", { count: 0 });
});

test("No banner in an active unimsg channel", async () => {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({
        name: "WhatsApp",
        channel_type: "unimsg",
    });
    await start();
    await openDiscuss(channelId);
    await contains(".o-mail-Composer");
    await contains(".o-mail-Thread-banner", { count: 0 });
});

test("Revive action is only offered when the reply window is closed", async () => {
    const pyEnv = await startServer();
    const closedId = pyEnv["discuss.channel"].create({
        name: "Closed",
        channel_type: "unimsg",
        unimsg_channel_valid_until: serializeDateTime(DateTime.local().minus({ minutes: 1 })),
    });
    const openId = pyEnv["discuss.channel"].create({
        name: "Open",
        channel_type: "unimsg",
    });
    await start();
    await openDiscuss(closedId);
    await contains(".o-mail-Composer button[title='Revive Unimsg Conversation']:not(:disabled)");
    await openDiscuss(openId);
    await contains(".o-mail-Composer");
    await contains(".o-mail-Composer button[title='Revive Unimsg Conversation']", { count: 0 });
});
