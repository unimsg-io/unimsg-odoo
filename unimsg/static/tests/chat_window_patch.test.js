import { describe, test } from "@odoo/hoot";
import { click, contains, start, startServer } from "@mail/../tests/mail_test_helpers";
import { Command, serverState } from "@web/../tests/web_test_helpers";
import { defineUnimsgModels } from "@unimsg/../tests/unimsg_test_helpers";

describe.current.tags("desktop");
defineUnimsgModels();

test("WhatsApp channel chat windows should have thread icon", async () => {
    const pyEnv = await startServer();
    const unimsgPartnerId = pyEnv["res.partner"].create({ name: "Unimsg User" });
    pyEnv["discuss.channel"].create({
        name: "WhatsApp 1",
        channel_member_ids: [
            Command.create({ partner_id: serverState.partnerId }),
            Command.create({ partner_id: unimsgPartnerId }),
        ],
        channel_type: "unimsg",
        unimsg_partner_id: unimsgPartnerId,
    });
    await start();
    await click(".o_menu_systray i[aria-label='Messages']");
    await click(".o-mail-NotificationItem");
    await contains(".o-mail-ChatWindow-header .o-unimsg-platformIcon");
});
