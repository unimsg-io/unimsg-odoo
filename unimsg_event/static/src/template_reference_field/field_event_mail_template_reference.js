import { patch } from "@web/core/utils/patch";
import { EventMailTemplateReferenceField } from "@event/template_reference_field/field_event_mail_template_reference";

patch(EventMailTemplateReferenceField.prototype, {
    get m2oProps() {
        const props = super.m2oProps;
        // Unimsg templates go through a review flow: never create or edit
        // them from here, pick an approved one instead.
        if (props.relation === "unimsg.template") {
            props.canCreate = false;
            props.canQuickCreate = false;
            props.canCreateEdit = false;
        }
        return props;
    },
});
