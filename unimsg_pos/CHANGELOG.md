# Changelog

## 19.0.1.1.1

- Ported to Odoo 19.0: `partner_id.phone` replaces `partner_id.mobile` in the demo template.

## 18.0.1.0.0
- Initial release: send POS receipts (image header template) and invoices
  through unimsg, POS settings, order form button, marketing-only defaults.
- Fixes the reference defect where the invoice template constraint checked the
  receipt template's phone field.
