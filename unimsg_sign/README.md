# Unimsg Sign

Send Odoo Sign signature requests, completion and refusal notices through
unimsg templates (port of Odoo Enterprise `whatsapp_sign`).

- *Send via Unimsg* button on the sign wizard, `unimsg` send channel on
  `sign.request`, company/settings fields for the three templates.
- Demo templates ship without an account; run the
  *Unimsg: set up unimsg_sign demo templates* action on an account to bind them.
  They address the signer with `partner_id.phone` (sign request items are not
  mail threads, so there is no default recipient).
- Attachments download link: `/sign/unimsg/download/attachments/<request>/<token>[/<attachment>]`
  (a different route from Enterprise `whatsapp_sign`, so both can be installed).
  The route fixes the Enterprise bug where the attachment id in the URL was
  never passed to the handler.
