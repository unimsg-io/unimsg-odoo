import { CampaignFlowView } from "@marketing_automation/components/campaign_flow_view/campaign_flow_view";
import { patch } from "@web/core/utils/patch";
import { getUnimsgTriggerDescription } from "./trigger_description";

patch(CampaignFlowView.prototype, {
    /** @override */
    getActivityTriggerDescription(activity) {
        const trigger = this.getTriggeringMarketingActivity(activity);
        return (
            getUnimsgTriggerDescription(
                activity.data.trigger_type,
                trigger?.data.unimsg_template_id?.display_name
            ) ?? super.getActivityTriggerDescription(activity)
        );
    },
});
