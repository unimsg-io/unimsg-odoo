import { fields } from "@mail/core/common/record";
import { DiscussApp } from "@mail/core/public_web/discuss_app_model";

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(DiscussApp.prototype, {
    setup(env) {
        super.setup(...arguments);
        this.unimsg = fields.One("DiscussAppCategory", {
            compute() {
                return {
                    addTitle: _t("Search conversation"),
                    extraClass: "o-mail-DiscussSidebarCategory-unimsg",
                    hideWhenEmpty: true,
                    icon: "o-unimsg-logoIcon",
                    id: "unimsg",
                    name: _t("Unimsg"),
                    sequence: 20,
                    serverStateKey: "is_discuss_sidebar_category_unimsg_open",
                };
            },
            eager: true,
        });
    },
});
