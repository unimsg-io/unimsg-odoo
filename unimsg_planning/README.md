# Unimsg Planning

Send employees their schedule, open shifts, assigned shifts and reassignment
notices through unimsg templates (port of Odoo Enterprise `whatsapp_planning`).

- Adds *Unimsg* to the company's `planning_medium` ("Send Planning"), four
  templates per company and a wizard to bind/submit them.
- Recipients are the employees' related partners (work phone).
- Demo templates ship without an account; run the
  *Unimsg: set up unimsg_planning demo templates* action on an account to bind them.

## Compatibility

Enterprise `whatsapp_planning` defines the same `res.company.planning_medium`
field itself (the base `planning` module does not), so the field is defined
plainly here and **this module cannot be installed together with enterprise
`whatsapp_planning`** (Odoo manifests have no `excludes` key).
