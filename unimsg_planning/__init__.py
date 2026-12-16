from . import models
from . import wizard


def _post_init_hook(env):
    """Bind the demo templates that are on no account to every company."""
    companies = env["res.company"].search([])
    for field_name, xmlid in [
        (
            "unimsg_template_schedule_published",
            "unimsg_planning.unimsg_template_planning_schedule_published",
        ),
        (
            "unimsg_template_open_shift_available",
            "unimsg_planning.unimsg_template_planning_open_shift_available",
        ),
        (
            "unimsg_template_assigned_shift",
            "unimsg_planning.unimsg_template_planning_assigned_shift",
        ),
        (
            "unimsg_template_shift_reassigned",
            "unimsg_planning.unimsg_template_planning_shift_reassigned",
        ),
    ]:
        template = env.ref(xmlid)
        companies.filtered(
            lambda company: not template.account_id
            or company in template.account_id.allowed_company_ids
        ).write({field_name: template.id})
