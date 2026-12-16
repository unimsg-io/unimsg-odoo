# Changelog

## 20.0.1.2.0

- Port enterprise 20.0 changes: `action_sent_receipt_on_unimsg(phone, template=None)` with `_get_unimsg_receipt_template()`; demo template uses `header_attachment_id` and the default recipient; demo invoice template wired to unimsg_account; settings accept default-recipient templates.

## 18.0.1.0.0
- Initial release: send POS receipts (image header template) and invoices
  through unimsg, POS settings, order form button, marketing-only defaults.
- Fixes the reference defect where the invoice template constraint checked the
  receipt template's phone field.
