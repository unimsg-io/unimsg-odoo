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
import {
    defineUnimsgModels,
    unimsgChannelValues,
    unimsgTabId,
} from "@unimsg/../tests/unimsg_test_helpers";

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
    await insertText(".o-mail-Composer-input", "Hello");
    await contains(".o-mail-Composer button[title='Send']:enabled");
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
        ".o-mail-Message-header [data-icon='warning'][title='Delivered as plain text on this channel'][aria-label='Delivered as plain text on this channel']",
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

test("Thread icons follow the platform", async () => {
    const pyEnv = await startServer();
    pyEnv["discuss.channel"].create([
        { name: "Telegram 1", ...unimsgChannelValues("telegram") },
        { name: "Eitaa 1", ...unimsgChannelValues("eitaa") },
    ]);
    await start();
    await openDiscuss(unimsgTabId("telegram"));
    await contains(
        ".o-mail-NotificationItem:has(:text('Telegram 1')) img.o-unimsg-platformIcon[title='Telegram'][data-src$='/unimsg/static/img/platforms/small/telegram.svg']",
    );
    await click(".o-mail-MessagingMenu-tab[aria-label='Eitaa']");
    await contains(
        ".o-mail-NotificationItem:has(:text('Eitaa 1')) img.o-unimsg-platformIcon[title='Eitaa'][data-src$='/unimsg/static/img/platforms/eitaa.svg']",
    );
});

test("The sidebar has one tab per platform the user has, and none for the others", async () => {
    const pyEnv = await startServer();
    pyEnv["discuss.channel"].create([
        { name: "Telegram 1", ...unimsgChannelValues("telegram") },
        { name: "Telegram 2", ...unimsgChannelValues("telegram") },
        { name: "Eitaa 1", ...unimsgChannelValues("eitaa") },
    ]);
    await start();
    await openDiscuss(unimsgTabId("telegram"));
    await contains(".o-mail-MessagingMenu-tab[aria-label='Telegram'] .o-unimsg-platform-telegram");
    await contains(".o-mail-MessagingMenu-tab[aria-label='Eitaa'] .o-unimsg-platform-eitaa");
    await contains(".o-mail-MessagingMenu-tab[aria-label='WhatsApp']", { count: 0 });
    await contains(".o-mail-MessagingMenu-tab[aria-label='Instagram']", { count: 0 });
    await contains(".o-mail-MessagingMenu-tab[aria-label='Unimsg']", { count: 0 });
    await contains(".o-mail-NotificationItem", { count: 2 });
    await contains(".o-mail-NotificationItem:has(:text('Eitaa 1'))", { count: 0 });
});

test("The sidebar has no platform tab when the user has no unimsg channel", async () => {
    await startServer();
    await start();
    await openDiscuss();
    await contains(".o-mail-MessagingMenu-tab[aria-label='Chats']");
    await contains(".o-mail-MessagingMenu-tab[aria-label='WhatsApp']", { count: 0 });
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
    expect(icon.dataset.src).toBe("/unimsg/static/img/platforms/small/telegram.svg");
});
