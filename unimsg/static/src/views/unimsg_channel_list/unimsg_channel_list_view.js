import { listView } from "@web/views/list/list_view";
import { registry } from "@web/core/registry";

import { UnimsgChannelListController } from "./unimsg_channel_list_view_controller";

const unimsgChannelListView = {
    ...listView,
    Controller: UnimsgChannelListController,
};

registry.category("views").add("unimsg.discuss_channel_list", unimsgChannelListView);
