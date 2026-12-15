import {
    click,
    contains,
    insertText,
    openDiscuss,
    openFormView,
    start,
    startServer,
} from "@mail/../tests/mail_test_helpers";
import { describe, expect, test } from "@odoo/hoot";
import { serializeDateTime } from "@web/core/l10n/dates";
import { defineUnimsgModels, unimsgChannelValues } from "@unimsg/../tests/unimsg_test_helpers";

const { DateTime } = luxon;

describe.current.tags("desktop");
defineUnimsgModels();

test("Platform without reply window never disables the composer", async () => {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({
        name: "Telegram 1",
        ...unimsgChannelValues("telegram", {
            unimsg_channel_valid_until: serializeDateTime(DateTime.local().minus({ days: 3 })),
        }),
    });
    await start();
    await openDiscuss(channelId);
    await contains(".o-mail-Composer-input:not([readonly])");
    await contains(".o-mail-Composer-actions");
    await insertText(".o-mail-Composer-input", "Hello");
    await contains(".o-mail-Composer-send:enabled");
});

test("Degraded messages show a warning icon with an explanatory title", async () => {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({
        name: "Bale 1",
        ...unimsgChannelValues("bale"),
    });
    const messageId = pyEnv["mail.message"].create({
        body: "Plain text",
        model: "discuss.channel",
        res_id: channelId,
        message_type: "unimsg_message",
    });
    pyEnv["unimsg.message"].create({ mail_message_id: messageId, state: "sent", degraded: true });
    await start();
    await openDiscuss(channelId);
    await contains(".o-mail-Message-header .o-unimsg-status.text-success");
    await contains(
        ".o-mail-Message-header .fa-exclamation-triangle[title='Delivered as plain text on this channel'][aria-label='Delivered as plain text on this channel']"
    );
});

test("Persian text of unimsg messages renders with dir=auto", async () => {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({
        name: "Rubika 1",
        ...unimsgChannelValues("rubika"),
    });
    pyEnv["mail.message"].create({
        body: "<p>سلام، حال شما چطور است؟ ۱۲۳</p>",
        model: "discuss.channel",
        res_id: channelId,
        message_type: "unimsg_message",
    });
    await start();
    await openDiscuss(channelId);
    await contains(".o-mail-Message-richBody[dir='auto']", { text: "سلام، حال شما چطور است؟ ۱۲۳" });
});

test("Category label and thread icon follow the platform", async () => {
    const pyEnv = await startServer();
    pyEnv["discuss.channel"].create([
        { name: "Telegram 1", ...unimsgChannelValues("telegram") },
        { name: "Eitaa 1", ...unimsgChannelValues("eitaa") },
    ]);
    await start();
    await openDiscuss();
    await contains(".o-mail-DiscussSidebarCategory-unimsg", { text: "Unimsg" });
    await contains(".o-mail-DiscussSidebarCategory-unimsg .o-unimsg-logoIcon");
    await contains(".o-mail-DiscussSidebarChannel", {
        text: "Telegram 1",
        contains: [".o-mail-ThreadIcon img.o-unimsg-platformIcon[title='Telegram'][src$='/unimsg/static/img/platforms/small/telegram.svg']"],
    });
    await contains(".o-mail-DiscussSidebarChannel", {
        text: "Eitaa 1",
        contains: [".o-mail-ThreadIcon img.o-unimsg-platformIcon[title='Eitaa'][src$='/unimsg/static/img/platforms/eitaa.svg']"],
    });
});

test("A record chatter message shows the icon of the channel it went through", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "Customer" });
    const messageId = pyEnv["mail.message"].create({
        body: "Sent on Telegram",
        model: "res.partner",
        res_id: partnerId,
        message_type: "unimsg_message",
    });
    pyEnv["unimsg.message"].create({
        mail_message_id: messageId,
        state: "sent",
        platform: "telegram",
    });
    await start();
    await openFormView("res.partner", partnerId);
    await contains(".o-mail-Message-header .o-unimsg-status[title='The message has been sent.']");
    // same slot as Odoo's own delivery icon: in the header, just before the date
    await contains(".o-mail-Message-header .o-unimsg-notification + .o-mail-Message-date");
    const icon = document.querySelector(".o-mail-Message-header img.o-unimsg-platformIcon");
    expect(icon.getAttribute("src")).toBe("/unimsg/static/img/platforms/small/telegram.svg");
});
