import { describe, test } from "@odoo/hoot";
import {
    MENU_ACTIVE_IDS,
    click,
    contains,
    openMessagingMenu,
    start,
    startServer,
} from "@mail/../tests/mail_test_helpers";
import { Command, serverState } from "@web/../tests/web_test_helpers";
import { defineUnimsgModels } from "@unimsg/../tests/unimsg_test_helpers";

describe.current.tags("desktop");
defineUnimsgModels();

test("WhatsApp channel chat windows should have whatsapp icon", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "WhatsApp User" });
    pyEnv["discuss.channel"].create({
        name: "WhatsApp 1",
        channel_type: "unimsg",
        channel_member_ids: [
            Command.create({ partner_id: serverState.partnerId }),
            Command.create({ partner_id: partnerId }),
        ],
        unimsg_partner_id: partnerId,
    });
    await start();
    await openMessagingMenu(MENU_ACTIVE_IDS.UNIMSG);
    await click(".o-mail-NotificationItem");
    await contains(".o-mail-ChatWindow-header img.o-unimsg-platformIcon");
});
