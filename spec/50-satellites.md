# 50 — Satellite modules (every file read in `enterprise/`)

All satellites are `auto_install: True`, `license OEEL-1`, depend on `whatsapp` + one app. Ours: `unimsg_<app>` depends on `unimsg` + the app, `auto_install`, `AGPL-3` (D9), version `18.0.1.0.0`, with their own `CHANGELOG.md` and `i18n/`.

Common pattern: (1) a hook that declares which fields a *non-admin template author* may use (`_get_whatsapp_safe_fields` → `_get_unimsg_safe_fields`), (2) demo **templates** (`forcecreate="0"`, noupdate semantics, `status` left to the default `draft` unless stated), (3) a UI entry point calling the composer.
**Demo templates in unimsg:** the reference ships templates in `draft` that the admin submits to Meta. With unimsg the same works *per account*; therefore each bridge ships templates with **no account** (`wa_account_id` computed by `_compute_wa_account_id` only if one exists) and a "Set up demo templates" server action that binds them to the account chosen by the admin. Variable bodies are plain English with `{{n}}`; add `fa` translations as `i18n` records, since Persian templates must be **submitted separately per language** (`lang_code`).

## 50.1 `whatsapp_identifiers` → folded into `unimsg` (not a separate module)

Reference (BSUID support — user-scoped IDs introduced June 2026; manifest says it **must** be installed to reply):
| Piece | Behaviour | In unimsg |
|---|---|---|
| model `whatsapp.partner.bsuid` (`partner_id`, `wa_account_id`, `bsuid`, `unique(account, bsuid, partner)`) | one BSUID per partner per account | `unimsg.contact.identity` (account, partner, identifier, kind) |
| `res.partner.wa_id`, `wa_bsuid_ids`, `wa_bsuid` (context `whatsapp_account_id`, compute + inverse) | | `identity_ids` + helper `partner._unimsg_identity(account)` |
| `res.partner._find_from_whatsapp_identifiers` / `_get_create_values…` / `_update_from…` | lookup by bsuid then wa_id; country from the BSUID prefix (`"US.1234"`); store `wa_id`, bsuid | same extension seam, over identities |
| `discuss.channel._check_whatsapp_number(_contains_fields)` | channels without number must have a partner BSUID | single constraint on `unimsg_identifier` or identity |
| `discuss.channel._get_whatsapp_channel_domain` | OR of number / bsuid / wa_id domains | OR of identifier / identity |
| `whatsapp.message.recipient_wa_id`, `recipient_wa_bsuid` | stored on send/receive; `_process_statuses` links `wa_id`↔`user_id` from `contacts[]` | `recipient_wa_id`, `identity_id` |
| `_assert_recipient_identifier`, `_send_with_identifier` | prefer the number; fall back to `recipient: bsuid` | `_assert_recipient()` per platform |
| `whatsapp.account._find_active_channel_from_whatsapp_message_values` | builds identifiers `{bsuid: from_user_id, number, wa_id}` | `identifiers = {identifier, wa_id}` |
BSUID itself is **not** supported by the unimsg Graph facade (`recipient` → `100`). If Meta-style BSUID inbound ever arrives (`from_user_id`), store it as an identity of kind `bsuid` and refuse to send (U-request).

## 50.2 `whatsapp_sale` → `unimsg_sale`
- `sale.order._get_whatsapp_safe_fields` → `{partner_id.name, name, company_id.name, currency_id.symbol, amount_total, portal_url}`.
- Demo template `whatsapp_template_sale_order`: name "Sale Order", `template_name=sale`, `en`, **utility**, header **document** from `sale.action_report_saleorder`, phone `partner_id.phone`, model `sale.order`; body with partner, order name, company, amount, currency and portal link variables.
- No views: the composer appears via the chatter button (`canSendWhatsapp`) and the bulk "Allow Multi" action.
- Non-WhatsApp degradation: a **document header** is not deliverable on every channel (Eitaa/Rubika/Bale support files, Instagram/webchat limits per §3.5) → preview warns.

## 50.3 `whatsapp_account` → `unimsg_account`
- `account.move._get_whatsapp_safe_fields` `{partner_id.name, name, company_id.name, currency_id.symbol, amount}` ⚑ (`account.move` has no field `amount` — grep of `odoo/addons/account/models/account_move.py`; `amount` lives on `account.payment`. The reference's own invoice demo template uses `amount_total` (`whatsapp_account/data/whatsapp_template_data.xml:113`), which is **not** in its safe set, so only admins can author it. Port with `amount_total`, `amount_residual`, `invoice_date_due`).
- `account.payment._get_whatsapp_safe_fields` `{partner_id.mobile, currency_id.symbol}`.
- `whatsapp.template._get_sample_record`: for `account.move` search `move_type != 'entry'` (a journal entry cannot render the invoice report).
- Demo templates: **Payment Receipt** (`payment_receipt`, utility, document header from `account.action_report_payment_receipt`, phone `partner_id.mobile`, model `account.payment`) and **Invoice** (`invoice`, utility, `account.account_invoices`, `partner_id.mobile`, `account.move`).

## 50.4 `whatsapp_payment` → `unimsg_payment`
- `payment.link.wizard`: `can_send_whatsapp` (compute depends on `res_model`, context `uid`: `template._can_use_whatsapp('payment.link.wizard')`); `action_send_whatsapp()` opens the composer with `default_res_id`/`default_res_model` (**⚑ the composer reads `active_*`, not `default_res_*`; on a transient model the composer relies on `res_ids`/`res_model` defaults — test the flow**); `_get_whatsapp_safe_fields = {partner_id.name, currency_id.symbol, amount, company_id.name, description, link}`.
- View: footer buttons "Send by WhatsApp" (hidden unless `can_send_whatsapp`; a disabled twin while `warning_message`).
- Demo template **Payment Link** (`payment_link`, utility, model `payment.link.wizard`, phone `partner_id.mobile`).
- The payment link is a customer-facing URL: it goes into a **body variable**, and on platforms with `cta_url` only one button/URL is allowed, so never append extra tracked URLs.

## 50.5 `whatsapp_delivery` → `unimsg_delivery`
`stock.picking._get_whatsapp_safe_fields = {partner_id.name, name, company_id.name, carrier_tracking_url}`; demo template **Sale Order Ship** (`sale_order_ship`, utility, document header `stock.action_report_delivery`, phone `partner_id.mobile`).

## 50.6 `whatsapp_website_sale` → `unimsg_website_sale`
- `website.wa_sale_template_id` (domain: model `sale.order`, `approved`); `res.config.settings.wa_sale_template_id` related; settings block "Send order details using WhatsApp" in `website_sale.res_config_settings_view_form` (`block[@id='website_shop_checkout']`).
- `sale.order.action_confirm`: after super, for each order whose website has a template: `composer.with_context(active_id=order.id).create({template, res_model:'sale.order'})` → `composer.sudo()._send_whatsapp_template(force_send_by_cron=True)`. (**⚑** no try/except: a failure here would break order confirmation; wrap in a savepoint and log; messages are queued anyway.)
- Demo: website default → template named `sale` on `sale.order`.

## 50.7 `whatsapp_hr_referral` → `unimsg_hr_referral`
- `hr.job.action_open_whatsapp_composer`: creates `hr.referral.link.to.share(job_id, channel='direct')` and opens the composer on it (`active_model` = wizard).
- `hr.referral.link.to.share.recipient` (Char) + `_get_whatsapp_safe_fields = {job_id.name, job_id.company_id.name, url, recipient}`.
- View: kanban of `hr_referral.view_hr_job_employee_referral_kanban`: inserts a "Send WhatsApp" button (`fa-2x fa-whatsapp`, `w-25`) before `a.o_hr_referral_job_url` and removes the `.flex-shrink-1` block (replaced layout).
- Demo template **Referral Sharing** (`referral_sharing`, **marketing**, phone field `recipient`, `status=draft`).
- Platform nuance: the "recipient" is a free phone number, i.e. a *cold contact* → core's **cold-contact budget** (`131048`) applies; surface it in the wizard.

## 50.8 `whatsapp_event` → `unimsg_event`
Reference (largest bridge):
| Piece | Behaviour |
|---|---|
| `event.mail.notification_type` + `template_ref` | adds `whatsapp` / `whatsapp.template` (Reference field) |
| `_check_whatsapp_template_phone_field` | template must have a phone field |
| `_compute_notification_type` | reference to a WA template ⇒ `whatsapp` |
| `_execute_event_based_for_registrations(regs)` | WA scheduler → `_send_whatsapp(regs)` then super |
| `_filter_template_ref` / `_filter_wa_template_ref` | drops schedulers whose template is not `approved` (warning log with event/template ids) |
| `_template_model_by_notification_type` | map `whatsapp → whatsapp.template` |
| `_send_whatsapp(regs)` | composer with `active_ids`, `res_model='event.registration'`, `_send_whatsapp_template(force_send_by_cron=True)` |
| `event.mail.registration._execute_on_registrations` | per scheduler of type WA: `_send_whatsapp(registrations)`; `mail_sent=True`; super for the rest |
| `event.type.mail` | same selection add + `_compute_notification_type` |
| `event.registration` | `date_tz` related; `_whatsapp_get_portal_url` → `event_id.website_url` when `website_event` is installed (introspected, no extra bridge); `_whatsapp_get_responsible` → `event_user_id`; safe fields `{name, event_id.name, event_id.organizer_id.name, event_date_range, event_id.user_id.name, event_id.user_id.mobile, event_id.address_id.city, …name, …contact_address_complete, …partner_latitude, …partner_longitude}` |
| `whatsapp.template._search` | context `filter_template_on_event` ⇒ adds `[model=event.registration, status=approved]` (emulates a domain on a Reference field); `fetch` strips the context so ACLs are not tightened; `unlink` deletes `event.mail`/`event.type.mail` pointing at the template |
| JS `EventMailTemplateReferenceField` patch | for `whatsapp.template` relation: `canCreate/canQuickCreate/canCreateEdit = false` (approval flow); XML adds a `fa-whatsapp` icon span |
| Demo templates | **Event Ticket** (`event_ticket`, utility, document header, report `event.action_report_event_registration_full_page_ticket`, phone `phone`, model `event.registration`) and **Event Reminder** (`event_reminder`, utility, **location header**, vars `name,address,latitude,longitude`, same report ref, phone `phone`) + demo schedulers on `event.event_3` (after subscription now; 3 days) |
Unimsg: same; `location` header degrades to a text block on non-WhatsApp platforms (core renders a venue line) — the preview must say so; `notification_type` label "Unimsg".

## 50.9 `whatsapp_pos` → `unimsg_pos`
| Piece | Behaviour |
|---|---|
| `pos.config` | `whatsapp_enabled`, `receipt_template_id` (domain pos.order, approved), `invoice_template_id` (account.move, approved) |
| `res.config.settings` | related fields; constraint receipt template: header **image** and phone field set; **⚑ invoice constraint checks `pos_receipt_template_id.phone_field` instead of the invoice template** — fix |
| `pos.order.action_sent_receipt_on_whatsapp(phone, ticket_image, basic_image)` | no-op unless enabled + template + phone; stores the ticket image as `ir.attachment` (`Receipt-<name>.jpg`), composer with that `attachment_id` and the typed `phone`, template = receipt template → `_send_whatsapp_template()`; writes `mobile = phone`; if `to_invoice` and an invoice template exists → second composer on `account_move` sent by cron |
| `pos.order._get_whatsapp_safe_fields = {partner_id.name, name, company_id.name}`; `action_send_whatsapp` opens the composer with `template_types=['marketing']` |
| `whatsapp.composer._send_whatsapp_template` | for `pos.order` returns a success notification action instead of the messages |
| `whatsapp.template._find_default_for_model('pos.order')` | restrict to **marketing** templates; `button_create_action` for `pos.order` stores `template_types=['marketing']` in the action context |
| JS `ReceiptScreen` patch | `showPhoneInput()` also when `pos.config.whatsapp_enabled`; `actionSendReceiptOnWhatsapp()` → `sendReceipt.call({action:'action_sent_receipt_on_whatsapp', destination: state.phone, name:'WhatsApp'})`; XML adds a button (`fa-whatsapp`, spinner when loading, disabled unless `isValidPhone`) to `.sending-receipt-management` |
| Views | `pos.order` form: button `action_send_whatsapp` next to `mobile`; POS settings block inside `pos_bills_and_receipts_section` |
| Demo | `whatsapp_template_pos_attach` (image `receipt.png`), templates **POS Receipt** (image header, utility, phone `partner_id.mobile`) and **Point of Sale: Marketing** (marketing, phone `mobile`); demo config wires `pos_config_main` |
Unimsg: **receipt image header is not guaranteed on every platform**; for platforms where a template media header degrades, send the image as a separate media message after the text (decision D15). The POS front-end calls a server method with the tenant's phone — for non-phone platforms the POS UI keeps the phone input only (customer contact on Telegram etc. is not available at the till).

## 50.10 `marketing_automation_whatsapp` → `unimsg_marketing_automation`
`auto_install` on `marketing_automation` + `unimsg`; adds the implied group `group_unimsg_admin` to `marketing_automation.group_marketing_automation_user`.

| Piece | Behaviour |
|---|---|
| `marketing.activity.activity_type` | + `whatsapp`; `whatsapp_template_id` (computed stored, restrict); `trigger_type` + `whatsapp_click`, `whatsapp_not_click`, `whatsapp_read`, `whatsapp_not_read`, `whatsapp_replied`, `whatsapp_not_replied`, `whatsapp_bounced`; `trigger_category` + `whatsapp` (also for `message_cancel`) |
| `whatsapp_error` (compute/onchange) | **flags any template that has a button whose `url_type != 'tracked'`** ⚑ (includes quick-reply buttons with default `static`; should only consider `url` buttons) → form warning "Make sure you select url tracking under buttons option…" |
| `_compute_mass_mailing_id` | cleared for WA activities |
| `_get_activity_summary_dependencies` | + template |
| `_get_full_statistics` | raw SQL: per activity `total_sent` (sent/delivered/read/replied), `total_open` (read/replied), `total_reply`, `total_click` (`links_click_datetime IS NOT NULL`), `processed`, `rejected` — joins `marketing_trace` ↔ `whatsapp_message`, excludes test participants |
| `_get_reschedule_trigger_types` | + `not_read`, `not_replied`, `not_click` |
| `_execute_whatsapp(traces)` | one composer (`batch_mode`, `res_ids` of all traces) → `_create_whatsapp_messages(force_create=True)` → map message by record id → `trace.whatsapp_message_id`; messages with no number → `error/phone_invalid`; `messages._send()` (cron if >1); **exception ⇒ all traces `error`**; afterwards traces whose message is `cancel` → `canceled`, `error` → `error`, the rest `processed` |
| `action_view_{sent,delivered,read,clicked,replied}_wa` | participant list filtered by the **state ladder** `[sent, delivered, read, replied]` (each includes the later states) |
| `marketing.campaign` | `whatsapp_template_count`, `action_view_whatsapp_templates` |
| `marketing.trace` | `whatsapp_message_id`; `links_click_datetime` from the message; `process_event` cancels dependants: `whatsapp_read` → `not_read` children, `whatsapp_replied` → `not_replied`, `whatsapp_click` → `not_click`, `whatsapp_bounced` → every non-bounce child |
| `whatsapp.message` | `links_click_datetime`, `marketing_trace_ids`; `set_clicked()` (stamp + `whatsapp_click` event); `_process_statuses` → traces get events `whatsapp_delivered`, `whatsapp_read` (**⚑ mapping key is `'send'` but the state is `'sent'` — `whatsapp_send` never fires; and `whatsapp_delivered` is not a declared trigger**); `_get_whatsapp_gc_domain` AND `('marketing_trace_ids','!=','False')` (**⚑ compares a one2many to the *string* `'False'`; the intent is unclear** — it either deletes only messages that have traces or, if the ORM treats the string as a name search, behaves unpredictably. Statistics (`_get_full_statistics`) read `whatsapp_message.state`, so deleting traced messages after 15 days would silently shrink campaign stats. Decision D16: GC only messages **without** traces (`('marketing_trace_ids','=',False)`), covered by a test); `_handle_error` also cancels traces (`state_msg` "WhatsApp canceled") and fires `whatsapp_bounced` for bounced messages |
| `discuss.channel.message_post` | on an inbound message: parent = reply target or **latest template message to that number that has traces and is not `error/replied`**; every parent trace gets `whatsapp_replied`; parent message → `replied` |
| `whatsapp.template` / `.button` | `url_type='tracked'` (button URL goes through the link tracker): registration sends `<base>/{{1}}` with sample `<base>/???`; at send time the link is shortened via `mail.render.mixin._shorten_links_text` with the campaign's UTM, suffixed `/w/<message id>` and the base URL removed; body **variables that look like URLs** are also shortened; `_filter_dynamic_buttons` includes tracked buttons; sync keeps `tracked` type (`_get_additional_button_values`) |
| `link.tracker.click.whatsapp_message_id` + controller `/r/<code>/w/<message_id>` | click logging with geoip, campaign from the trace, 301 redirect (`NotFound` for unknown code); `add_click` calls `set_clicked()` |
| Views | activity form (template field + tracking warning), campaign smart button, participant kanban icons/"Not clicked/opened/replied yet", template action |

Unimsg adaptations:
1. Event naming `unimsg_*`; also keep the generic events (`message_sent`, `message_delivered`) which are the real hooks.
2. **Read/delivered** triggers are only meaningful on platforms where the adapter reports them — the activity form hides unavailable triggers for the chosen template's platform (`platform.supports('read_receipts')` from the table; **[VERIFY P0-11]** which adapters emit `delivered/read`).
3. **Replies** are matched by `context.id` first, else by identity (not only phone).
4. **Tracked URL buttons** depend on template buttons being supported by the platform; on platforms where `cta_url` degrades to text, the tracked short link still works (it is plain text).
5. Bounce: core signals `recipient_unreachable` only (see `classify()`), so the `bounced` trigger will not fire for rate limits.
6. Link tracker route: `/r/<code>/w/<id>` is the reference's; ours is `/r/<code>/um/<message_id>` so both modules can coexist.

## 50.11 `test_whatsapp` → `test_unimsg`
Test-only models (not installable in production; `auto_install` False): `whatsapp.test.base` (mail.thread; `name, country_id, customer_id, guest_ids, phone (computed from customer), user_id, datetime, selection_id, selection_field`; `_mail_get_partner_fields = [customer_id, guest_ids]`; phone-safe fields `customer_id.phone`, `guest_ids.phone`), `.nothread` (no thread, no responsible), `.nothread.noname` (`_rec_name = customer_id`), `.responsible` (+`user_ids`), `.selection`, `.timezone` (`tz`). Access CSV 11 rows. Dependencies `contacts, mail, portal, phone_validation, whatsapp`. Port 1:1 with `unimsg.test.*` names.

## 50.12 Odoo 20.0 parity map (enterprise 20.0 `whatsapp*` → `unimsg*`)

Reference read: enterprise `20.0` @ `7d5b993` (all 17 `whatsapp*` modules) against community `20.0`. Every enterprise module has a unimsg counterpart:

| Enterprise 20.0 module | unimsg module | Status |
|---|---|---|
| `whatsapp` | `unimsg` | 18→20 deltas ported (see below) |
| `whatsapp_identifiers` | `unimsg` (`unimsg.contact.identity`, §50.1) | folded into the base, as before |
| `whatsapp_account` | `unimsg_account` | updated (default recipient) |
| `whatsapp_account_followup` | `unimsg_account_followup` | **new** |
| `whatsapp_calendar` | `unimsg_calendar` | **new** |
| `whatsapp_crm` | `unimsg_crm` | **new** |
| `whatsapp_delivery` | `unimsg_delivery` | updated (default recipient) |
| `whatsapp_event` | `unimsg_event` | updated (default recipient constraint, `@api.private fetch`) |
| `whatsapp_hr_referral` | `unimsg_hr_referral` | updated (`_phone_get_number_fields`) |
| `whatsapp_payment` | `unimsg_payment` | updated (log on the source record) |
| `whatsapp_planning` | `unimsg_planning` | **new** |
| `whatsapp_pos` | `unimsg_pos` | updated (`template` argument, single header attachment) |
| `whatsapp_pos_self_order` | `unimsg_pos_self_order` | **new** |
| `whatsapp_sale` | `unimsg_sale` | updated (default recipient) |
| `whatsapp_sign` | `unimsg_sign` | **new** (own download route so both can be installed) |
| `whatsapp_stock` | `unimsg_stock` | **new** (selection value `unimsg` next to enterprise `whatsapp`) |
| `whatsapp_website_sale` | `unimsg_website_sale` | updated (abandoned-cart recovery) |

### Base changes taken from enterprise 18.0 → 20.0
- `unimsg.template.use_default_recipient` (default on; recipient from core `_phone_get_recipients_info()`); `phone_field` defaults to `phone` only, no longer required. Migration `20.0.1.3.0` keeps explicit phone fields on existing templates.
- `user_mobile` variable type → `user_phone`; `header_attachment_ids` (m2m) → `header_attachment_id` (m2o, template-owned, copied when owned elsewhere); both migrated.
- Named template variables (`variable_type`), `warning_message`, `get_template_demo_values()`, relative button URLs, `Domain`-returning lookups, channel display name, `phone_mobile_search`, account debug logging (`ir.logging`), Odoo-20 server-action form anchor, ImStatus registry, revive action and closed-window banner, public/portal asset bundles.

### Deliberately not ported
- Interactive templates / interactive composer (no unimsg model; the Graph facade has none).
- Meta Embedded Signup / OAuth onboarding, proxy webhook signature, register-phone wizard (unimsg accounts use a per-account callback URL).
- Meta-side blocklist sync (`whatsapp.blocklist`, block/unblock endpoint): opt-out stays on `phone.blacklist` + identity flags.
- `whatsapp.base.template` abstract split (only needed by interactive templates).
- Composer placeholder widgets (`get_template_demo_values` exists server-side; the composer keeps its server-seeded free texts).
- Named variables are implemented but **not verified against the live unimsg Graph facade** (`parameter_format` is only sent for named templates).
