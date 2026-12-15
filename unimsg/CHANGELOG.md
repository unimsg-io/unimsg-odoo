# Changelog

## 18.0.1.0.0

- Translations: `.pot` files for every module and `.po` files for ar, de, es, fa, fr, he,
  id, it, ja, nl, pl, pt, pt_BR, ru, tr, uk, vi and zh_CN. Persian, French and Arabic are
  complete; the other languages reuse the terms Odoo already translates.

- Bale: the sender id unimsg reports (`from`/`wa_id`) is the customer's phone in
  digits, so it is stored as a phone and replies are addressed to it.
- Error `131026` with `recipient_not_on_platform` (number has no account on the
  channel) is classified as a bounce to an invalid number.

- Message previews (template Preview and the sending form) follow the selected channel:
  background, bubble shape/tail, colours and button style for WhatsApp, Telegram,
  Instagram, Bale, Rubika, Eitaa and live chat, with dark-mode variants. In the sending
  form the preview changes with the chosen account.

- Chatter/Discuss: text direction (`dir="auto"`) is set on the message text only, not on
  the row holding the bubble and its buttons, so bubble indentation no longer depends
  on the language of each message.

- Chatter: the channel glyph and delivery status now sit in Odoo's own delivery-icon
  slot (after the author, before the date), like the email envelope.

- Compact flat glyphs (Simple Icons, CC0) for WhatsApp, Telegram and Instagram in
  the chatter, thread lists and forms; smaller icons in forms and smart buttons.
- Chatter messages show the channel glyph plus a separate delivery-status mark.

- Composer: choose the sending account (limited to accounts the user can use
  for the document type); the template list follows the account.
- The unimsg vector logo replaces the generic speech bubble in Discuss, the
  messaging menu, the chatter button and the partner smart button.
- Chat messages show the icon of the channel they were sent/received on, also
  in the chatter of a record.

- Use the real unimsg logo and channel icons (WhatsApp, Telegram, Instagram, Bale,
  Rubika, Eitaa, live chat) in Discuss, the account views and the app icon.

- Initial release of `unimsg`: accounts, platforms, templates, messages,
  Discuss channels, webhook intake, composer, preview and front-end patches.
