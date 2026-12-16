import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { stepUtils } from "@web_tour/tour_service/tour_utils";

registry.category("web_tour.tours").add("unimsg_partner_tour", {
    url: "/web",
    steps: () => [
        ...stepUtils.goToAppSteps("contacts.menu_contacts", "Open the contacts menu"),
        {
            trigger: ".o_kanban_record:contains('32499123456')",
            content: _t("Open the form view of partner 32499123456"),
            run: "click",
        },
        stepUtils.autoExpandMoreButtons(),
        {
            trigger:
                "button[name='action_open_partner_unimsg_channels'] div[name='unimsg_channel_count']:contains(1)",
            content: _t("Click on the Unimsg Chats button"),
            tooltipPosition: "bottom",
            run: "click",
        },
        {
            trigger: ".o_data_cell:contains('32499123456')",
            run: "click",
            content: _t("Open chat in chatwindow"),
        },
        { trigger: ".o-mail-Message-content:contains('Testing message from 32499123456')" },
    ],
});
