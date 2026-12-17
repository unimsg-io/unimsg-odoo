import {
    SIZES,
    click,
    contains,
    openDiscuss,
    patchUiSize,
    start,
    startServer,
} from "@mail/../tests/mail_test_helpers";
import { describe, test } from "@odoo/hoot";
import { Command, serverState } from "@web/../tests/web_test_helpers";
import { defineUnimsgModels } from "@unimsg/../tests/unimsg_test_helpers";

describe.current.tags("desktop");
defineUnimsgModels();

test("Basic topbar rendering for whatsapp channels", async () => {
    const pyEnv = await startServer();
    const partner = pyEnv["res.partner"].create({ name: "Branden Freeman" });
    const channelId = pyEnv["discuss.channel"].create({
        channel_member_ids: [
            Command.create({ partner_id: serverState.partnerId }),
            Command.create({ partner_id: partner }),
        ],
        channel_type: "unimsg",
        name: "WhatsApp 1",
        unimsg_partner_id: partner,
    });
    await start();
    await openDiscuss(channelId);
    await contains(
        ".o-mail-DiscussContent-header .o-mail-ThreadIcon img.o-unimsg-platformIcon[title='WhatsApp']"
    );
    await contains(".o-mail-DiscussContent-threadName", { value: "WhatsApp 1" });
    await contains(".o-mail-DiscussContent-header button[title='Invite People']");
    await contains(".o-mail-DiscussContent-header button[title='Members']");
    await contains(".o-mail-DiscussContent-header button[name='call']", { count: 0 });
    await contains(".o-mail-DiscussContent-header button[name='settings']", { count: 0 });
});

test("Invite users into whatsapp channel", async () => {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({
        name: "WhatsApp 1",
        channel_type: "unimsg",
    });
    const partnerId = pyEnv["res.partner"].create({ name: "WhatsApp User" });
    pyEnv["res.users"].create({ partner_id: partnerId });
    await start();
    await openDiscuss(channelId);
    await contains(".o-discuss-ChannelMemberList"); // wait for auto-open of this panel
    await click(".o-mail-DiscussContent-header button[title='Invite People']");
    await click(".o-discuss-ChannelInvitation-selectable");
    await click(".o-discuss-ChannelInvitation [title='Invite']:enabled");
    await contains(".o_mail_notification", { text: "invited WhatsApp User to the channel" });
});

test("Shows whatsapp user in member list", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "WhatsApp Partner" });
    const channelId = pyEnv["discuss.channel"].create({
        name: "WhatsApp 1",
        channel_type: "unimsg",
        channel_member_ids: [
            Command.create({ partner_id: serverState.partnerId }),
            Command.create({ partner_id: partnerId }),
        ],
        unimsg_partner_id: partnerId,
    });
    await start();
    await openDiscuss(channelId);
    await contains(".o-discuss-ChannelMember.cursor-pointer", { text: "Mitchell Admin" });
    await contains(".o-discuss-ChannelMemberList h6", { text: "Contact" });
    await contains(".o-discuss-ChannelMember:not(.cursor-pointer)", {
        text: "WhatsApp Partner",
        contains: [".o-mail-ImStatus [title='WhatsApp User']"],
    });
});

test("Mobile has WhatsApp category", async () => {
    const pyEnv = await startServer();
    patchUiSize({ size: SIZES.SM });
    pyEnv["discuss.channel"].create({ name: "WhatsApp 1", channel_type: "unimsg" });
    await start();
    await openDiscuss();
    await click(".o-mail-MessagingMenu-navbar button", { text: "Unimsg" });
    await contains(".o-mail-NotificationItem", { text: "WhatsApp 1" });
});

test("Can search unimsg conversations on mobile", async () => {
    const pyEnv = await startServer();
    pyEnv["discuss.channel"].create({
        name: "slytherins",
        channel_type: "unimsg",
    });
    patchUiSize({ size: SIZES.SM });
    await start();
    await openDiscuss();
    await click("button", { text: "Unimsg" });
    await click(".o-mail-DiscussSearch-inputContainer");
    await click("a", { text: "slytherins" });
    await contains(".o-mail-ChatWindow-header div[title='slytherins']");
});
