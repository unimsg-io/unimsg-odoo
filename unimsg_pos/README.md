# Unimsg - Point of Sale

Bridge between `unimsg` and `point_of_sale`.

- POS settings: enable unimsg, receipt template (image header + phone field),
  optional invoice template (must have a phone field).
- Receipt screen: a button sends the receipt image to the typed phone number;
  invoiced orders also queue the invoice template by cron.
- POS order form: button to send a marketing template to the order's mobile.

## Follow-up
Decision D15 (send the receipt image as a separate media message on platforms
that degrade template media headers) is **not implemented**: core exposes only
the `degraded` flag on the message after sending, not a hook to react to it.
