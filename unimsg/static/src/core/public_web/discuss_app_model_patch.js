import { DiscussApp } from "@mail/core/public_web/discuss_app_model";
import { Record } from "@mail/core/common/record";

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(DiscussApp, {
    new(data) {
        const res = super.new(data);
        res.unimsg = {
            extraClass: "o-mail-DiscussSidebarCategory-unimsg",
            icon: "o-unimsg-logoIcon",
            id: "unimsg",
            name: _t("Unimsg"),
            hideWhenEmpty: true,
            canView: false,
            canAdd: true,
            addTitle: _t("Search conversation"),
            serverStateKey: "is_discuss_sidebar_category_unimsg_open",
            sequence: 20,
        };
        return res;
    },
});

patch(DiscussApp.prototype, {
    setup(env) {
        super.setup(env);
        this.unimsg = Record.one("DiscussAppCategory");
    },
});
