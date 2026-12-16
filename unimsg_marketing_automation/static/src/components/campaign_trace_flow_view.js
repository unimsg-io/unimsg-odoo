import { CampaignTraceFlowView } from "@marketing_automation/components/campaign_trace_flow_view/campaign_trace_flow_view";
import { patch } from "@web/core/utils/patch";
import { getUnimsgTriggerDescription } from "./trigger_description";

patch(CampaignTraceFlowView.prototype, {
    /** @override */
    get specification() {
        const spec = super.specification;
        spec.campaign_id.fields.marketing_activity_ids.fields.unimsg_template_id = {
            fields: { display_name: {} },
        };
        return spec;
    },

    /** @override */
    getActivityTriggerDescription(activity) {
        const trigger = this.getTriggeringMarketingActivity(activity);
        return (
            getUnimsgTriggerDescription(
                activity.trigger_type,
                trigger?.unimsg_template_id?.display_name
            ) ?? super.getActivityTriggerDescription(activity)
        );
    },
});
