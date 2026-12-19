# Changelog

## Unreleased

- Getting started: new users are told where to begin. The Accounts and Templates empty states,
  a banner on the account form (shown until the account is connected) and the Unimsg block of the
  settings explain the steps and link to https://app.unimsg.io (create the unimsg account) and
  https://unimsg.io/docs (connect channels and create an App). The settings help text now lists the
  global channels only.
- Author: the modules are now published by Unicore Technologies LTD.
- License: every module is now `LGPL-3` (was `AGPL-3`). The Odoo Apps scan refuses an AGPL-3 module
  that depends on an Enterprise module, and the bridges depend on `unimsg`, so the suite moves together.
- Webhook: `smb_message_echoes` is handled. Messages the business sent from elsewhere
  (the unimsg inbox, a workflow, another App or key, the phone) show in the Discuss
  channel of the contact as already sent outbound messages; they are never sent again,
  are deduplicated by message id (so an Odoo send is not shown twice), keep their reply
  context, and are skipped when the contact has no channel yet. Echoed reactions are
  ignored. Before, the field was logged as unknown and the message was lost.
- The Graph API URL of a new account has no default: the administrator types the host
  of the App (the field stays required and must be https).

## 20.0.1.3.0

- Templates: new *Default Recipient* option (`use_default_recipient`, on by default). The
  composer then resolves the number with `_phone_get_recipients_info()`; otherwise the
  explicit `phone_field` is used (default `phone`, the `mobile` fallback is gone, no longer
  required). `phone_sanitized.phone` is a safe phone field. Existing templates with a phone
  field keep it (pre-migration).
- Templates: variable type `user_mobile` is now `user_phone` (migrated).
- Templates: `header_attachment_ids` (many2many) became `header_attachment_id` (many2one;
  a template owns its attachment, one owned elsewhere is copied). Pre-migration keeps the
  first attachment; the old relation table is left in place.
- Templates: named variables (`variable_type` Number | Name, `{{customer_name}}`): format
  checks, sync parsing of `*_named_params`, `parameter_name` in the send components, header
  variable no longer hard-coded `{{1}}`, composer free texts follow the order of the body.
  The submit payload adds `parameter_format: "named"` only for named templates (positional
  payloads are unchanged); the unimsg Graph facade contract for it is not documented, so
  named templates are unverified against a live channel.
- Templates: `warning_message` (relative URL button + invalid call number) replaces
  `has_invalid_button_number`; relative button URLs are completed with the base URL when
  submitting; button text is limited to 25 characters by a constraint; URL onchange completes
  `/path` and scheme-less URLs; display name gets `(Archived)` / `(Draft)`; report reset
  when the header is not a document; order `sequence, write_date desc, id`; unnamed copy
  is named `Unnamed (copy)`; `get_template_demo_values()`; `format_markup_to_html` moved to
  `tools/text_formatting.py`; composer `_raise_no_template_error`.
- Frontend: the unimsg contact status registers in `imStatusDataRegistry` (Odoo 20); patches
  are also loaded in `mail.assets_public`, `im_livechat.assets_embed_core` and
  `portal.assets_chatter_helpers`.
- Frontend: "Revive Unimsg Conversation" composer action (opens the template wizard on the
  conversation once the reply window is closed), closed-conversation thread banner,
  renamable unimsg channels, translatable messages and `advanced-settings` thread action
  for backend users.
- Account/Discuss: `_get_message_identifiers_domain` and `_get_unimsg_channel_domain`
  return `odoo.fields.Domain` (`Domain.FALSE` when there is no identifier).
- Discuss: `display_name` of unimsg channels is `partner (identifier)` without duplicate;
  new channels are named `recipient_name (identifier)` and no longer get a
  ` (record_name)` suffix (the related-document notes are kept);
  `_phone_get_number_fields` is `['unimsg_identifier']`; the store sends the account
  name (sudo) so multi-company users can read it.
- Partner: `_unimsg_search_phone_mobile` uses the core `phone_mobile_search`.
- Account: `debug_logging` with Debug buttons (ERP managers) logging API requests and
  responses in `ir.logging` through a new cursor; "Sync templates" also refreshes the
  phone health; an inbound `list_reply` keeps its description.
- Webhook verification routes are `readonly=True`.
- Views: server action form re-anchored for Odoo 20, partner view priority 19, message
  filters bounded by today, `icon_class="oi-filled"` on cancel, server actions bound to
  list and kanban; platform `icon_url` label no longer duplicates `icon`.

## 18.0.1.0.0

- Sending is asynchronous: `unimsg.message._send()` only queues the message and wakes
  the send cron, so a click, an automation, a scheduler, the POS or a marketing run never
  waits for unimsg. The cron works in committed chunks with a time budget, isolates every
  message in a savepoint (one broken message no longer blocks the queue) and pushes each
  state change to the open Discuss thread.
- A retry of a message that failed after unimsg accepted it (failed status, Resend) now
  uses a new `Idempotency-Key`; before, unimsg replayed the old answer and nothing was
  sent again.
- A `131050` answer (contact opted out at unimsg) is learned: identity flag and phone
  blacklist.
- Webhook: every entry of a body is stored (the dedupe hash includes the entry), and
  unimsg admins can use the Retry button (write access on webhook events).
- Template states or categories unknown to the module (Meta's `FLAGGED`, `REINSTATED`,
  anything new) are mapped or ignored instead of failing the webhook, the poll or an import;
  the pending-template poll isolates each template.
- API client: responses are streamed and refused beyond the limit (10 MB for JSON, the
  channel media limits for downloads) instead of being read in full first.
- Inbound media that could not be downloaded is retried by a cron (1 min to 6 h; the
  media id lives 7 days) and attached to the message when it arrives.
- Read receipts and the typing indicator (queued, sent by a cron; only on channels with
  read receipts; typing at most every 10 s).
- "Forwarded" badge on forwarded inbound messages.
- Per-user setting *Open Unimsg Chats Automatically* (user preferences).
- Template header: the form warns when the channel cannot carry a media header or the
  file exceeds its size limit; platform flag `template_media_header` sends the file as a
  media message after the text where the channel cannot carry it (D21).
- Tests: `FakeGraphServer` (an in-process unimsg Graph facade; the real `UnimsgApi` runs
  against it), async-send, hardening and integration tests.

- Translations: `.pot` files for every module and `.po` files for ar, de, es, fa, fr, he,
  id, it, ja, nl, pl, pt, pt_BR, ru, tr, uk, vi and zh_CN. Persian, French and Arabic are
  complete; the other languages reuse the terms Odoo already translates.

- Sender ids: the sender id unimsg reports (`from`/`wa_id`) is the customer's phone in
  digits, so it is stored as a phone and replies are addressed to it.
- Error `131026` with `recipient_not_on_platform` (number has no account on the
  channel) is classified as a bounce to an invalid number.

- Message previews (template Preview and the sending form) follow the selected channel:
  background, bubble shape/tail, colours and button style for WhatsApp, Telegram,
  Instagram and live chat, with dark-mode variants. In the sending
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

- Use the real unimsg logo and channel icons (WhatsApp, Telegram, Instagram,
  live chat) in Discuss, the account views and the app icon.

- Initial release of `unimsg`: accounts, platforms, templates, messages,
  Discuss channels, webhook intake, composer, preview and front-end patches.
