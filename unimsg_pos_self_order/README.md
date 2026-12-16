# Unimsg PoS Self Order

Send customers of the POS self order (mobile and kiosk) a unimsg confirmation
with their receipt once the order is paid (port of Odoo Enterprise
`whatsapp_pos_self_order`).

- `pos.preset.unimsg_receipt_template_id`: template sent when a self order of
  that preset is paid; the takeout and delivery presets of `pos_restaurant`
  default to the receipt template of `unimsg_pos`.
- The self order UI asks for a phone number when the preset has a template.
- A failure to send is only logged: it never blocks the payment.
