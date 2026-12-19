# unimsg for Odoo — technical specification

Companion to [`plan.md`](plan.md) (revision 2: *why*, platform facts, decisions, phases). This document is the *how*: it was written after reading **every file** of the reference modules in `src/enterprise/` (Python, XML, CSV, SQL, JS, SCSS, d.ts, hoot tests, test helpers) and re-checking the behaviours that matter against `origin/main` of the unimsg platform.
Nothing has been run. Claims about unimsg's live behaviour are marked **[VERIFY P0-n]** (§4).

| Doc | Content |
|---|---|
| [`spec/10-base-python.md`](spec/10-base-python.md) | `tools/`, every model, controller and wizard of `whatsapp`: function-by-function behaviour → unimsg port → delta |
| [`spec/20-base-xml-data-security.md`](spec/20-base-xml-data-security.md) | manifest/assets, every view/menu/data/cron/ACL/record rule |
| [`spec/30-flows.md`](spec/30-flows.md) | F1–F15 step-by-step flows (send, composer, inbound, channel resolution, statuses, templates, webhooks, opt-out, reactions, window, housekeeping, health) |
| [`spec/40-frontend.md`](spec/40-frontend.md) | every JS/XML/SCSS patch, store fields, RPC contract, hoot tests, platform icon table |
| [`spec/50-satellites.md`](spec/50-satellites.md) | `whatsapp_identifiers` and the 8 bridges, `marketing_automation_whatsapp`, `test_whatsapp` |
| [`spec/60-tests.md`](spec/60-tests.md) | test harness port, 140 reference tests → unimsg tests, new tests |

## 0.1 Parity rule (decided by you)

`unimsg` **does not depend on any `whatsapp*` module** and must behave **the same as them**: same models and fields, same form/list/kanban/search layouts and labels, same menus, buttons and wizards, same flows (send, composer, inbound → Discuss channel, statuses, templates, server action, bulk action, bridges), same security matrix, same crons. The reference is the acceptance oracle: a user of enterprise WhatsApp must find every screen and action in the same place.
Allowed differences are only those unimsg forces (listed as **Δ** in `spec/10`–`50`): the platform dimension, the Graph base URL, *Register webhook* instead of the manual Meta step, rules-based template review, no BSUID, degraded-preview, error classification. Each Δ is additive where possible (extra field/button next to the original, never replacing it). Standalone also means the optional `unimsg_whatsapp_compat` is *not* a dependency: it only resolves the DB-constraint clash when both families are installed.
Confirmed decisions: **D3** standalone, **D5** Odoo publicly reachable over HTTPS, **D9** LGPL-3, **D17** keep inbound re-opt-in.

## 0. Coverage (what was read)

| Area | Files read |
|---|---|
| `whatsapp` Python | `models/` (13 files), `tools/` (6; `lang_list.py` only skimmed), `controller/main.py`, `wizard/*.py`, `__manifest__.py` |
| `whatsapp` XML/data | 10 views, 2 wizard views, 6 data files (incl. preview QWeb, demo, neutralize.sql), 3 security files |
| `whatsapp` JS | 20 JS files + 12 XML templates + 3 SCSS + 3 d.ts; hoot: 7 test files' titles, 7 mock models, helper (test bodies not read) |
| Satellites | `whatsapp_identifiers` (6 py), `_sale`, `_account`, `_payment`, `_delivery`, `_website_sale`, `_hr_referral`, `_event`, `_pos` (py, xml, js, demo data), `marketing_automation_whatsapp` (8 models + 1 controller, 5 views + 1 security xml; `marketing_activity_data_templates.xml` and `marketing_campaign_views.xml` not read), `test_whatsapp` models |
| Tests | names of all 140 tests; full source of `tests/common.py` (mock harness) |
Not read line-by-line (low value for porting): remaining body of `tests/common.py` after line 345 (assertion helpers), the long test bodies, `i18n/*.po`, `tools/lang_list.py` contents, template body strings of demo data.

## 1. Naming map (apply mechanically)

| Reference | unimsg | Note |
|---|---|---|
| module `whatsapp` | `unimsg` | satellites `whatsapp_X` → `unimsg_X`; `marketing_automation_whatsapp` → `unimsg_marketing_automation` |
| `whatsapp.account/.message/.template/.template.button/.template.variable/.composer/.preview` | `unimsg.account/.message/.template/.template.button/.template.variable/.composer/.preview` | + `unimsg.contact.identity`, `.webhook.event`, `.platform` |
| `wa_account_id` / `wa_template_id` / `wa_template_uid` / `wa_message_ids` | `account_id` / `template_id` / `template_uid` / `unimsg_message_ids` | on `unimsg.message`; on foreign models keep the `unimsg_` prefix |
| `mobile_number`, `mobile_number_formatted` | `recipient`, `recipient_formatted` | not always a phone |
| `whatsapp_number`, `whatsapp_partner_id`, `last_wa_mail_message_id`, `whatsapp_channel_valid_until/_active` | `unimsg_identifier`, `unimsg_partner_id`, `last_unimsg_mail_message_id`, `unimsg_channel_valid_until/_active` | on `discuss.channel` |
| `channel_type 'whatsapp'`, `message_type 'whatsapp_message'`, server-action state `whatsapp` | `'unimsg'`, `'unimsg_message'`, `'unimsg'` | |
| `group_whatsapp_admin`, category `module_category_marketing_whatsapp` | `group_unimsg_admin`, `module_category_marketing_unimsg` | |
| `_whatsapp_phone_format`, `_whatsapp_get_portal_url`, `_whatsapp_get_responsible`, `_wa_get_safe_phone_fields`, `_get_whatsapp_safe_fields`, `_find_default_for_model`, `_can_use_whatsapp` | `_unimsg_phone_format`, `_unimsg_get_portal_url`, `_unimsg_get_responsible`, `_unimsg_get_safe_phone_fields`, `_get_unimsg_safe_fields`, same, `_can_use_unimsg` | two *different* safe-field hooks (phone path vs variable fields) — keep both |
| `_get_whatsapp_channel_from_identifiers`, `_find_or_create_from_whatsapp_identifiers`, `_find_from_/_update_from_/_get_create_values_from_whatsapp_identifiers` | `_get_unimsg_channel_from_identifiers`, `_find_or_create_from_unimsg_identifiers`, … | extension seams kept (bridges and tests use them) |
| bus/store: `whatsappStatus`, `canSendWhatsapp`, `whatsapp_channel_valid_until`, `whatsapp_partner_id`, `is_discuss_sidebar_category_whatsapp_open` | `unimsgStatus`, `canSendUnimsg`, `unimsg_channel_valid_until`, `unimsg_partner_id`, `is_discuss_sidebar_category_unimsg_open` | |
| CSS `o_whatsapp_*`, `.o-mail-whatsapp-threadIcon`; route `/whatsapp/webhook/`; ir.cron xmlids | `o_unimsg_*`, `.o-mail-unimsg-threadIcon`; `/unimsg/webhook`; `unimsg.*` | must differ from `whatsapp` so both can be installed |

## 2. Reference defects and quirks found while reading (do **not** copy these)

| # | Where | Finding | Our action |
|---|---|---|---|
| 1 | `tools/bounced_codes.py` vs unimsg | `131026` ∈ BOUNCED, but unimsg emits `131026` for **every** failed status; real reason in `error_data.details` | `classify()` switch (`10-base-python.md` §10.1) |
| 2 | `tools/retryable_codes.py` | request-shape errors (`131008`, `131009`, `132000`, `132001`, `132012`) are "retryable" | not auto-retried |
| 3 | `controller/main.py` | signature verified with whichever account first matches the **WABA** (`limit=1`), though several accounts can share a WABA (a test exists for it) | resolve account by (WABA, phone id) first |
| 4 | `controller/main.py` | `webhookget` *returns* `Forbidden()` instead of raising; POST is `type="json"` and does inline processing | `type='http'`, explicit responses, queue |
| 5 | `whatsapp_account._process_messages` | a `reaction` to an unknown wamid falls through and posts an **empty** message | skip |
| 6 | `mail_message._message_reaction` | sends to raw `mobile_number`, not the formatted number | use `_assert_recipient()` |
| 7 | `whatsapp_message.button_cancel_send` | wrong error text ("which is in queue"); list button visible for state `draft` which does not exist | fix text, use `outgoing` |
| 8 | `whatsapp_message._get_formatted_number` | dead legacy ("remove in master") | dropped |
| 9 | `whatsapp_template_button.check_variable_ids` | public method never wired to a constraint (dead) | real `@constrains` |
| 10 | `whatsapp_template.COMMON_WHATSAPP_PHONE_SAFE_FIELDS` | contains `phone_sanitized.phone` (typo-grade) | dropped |
| 11 | `discuss_channel_member._gc_unpin_whatsapp_channels` | naive `datetime.now()` | `fields.Datetime.now()` |
| 12 | `composer_model_patch.js` | `Object.assign(proto, "string", {...})` instead of `patch` | `patch()` |
| 13 | `wizard/whatsapp_composer._get_active_records` | `literal_eval` on a user-writable Char | `json.loads` |
| 14 | `whatsapp_template._compute_wa_account_id` | no `@api.depends` (only computed at create) — behaviour relied upon | keep, document |
| 15 | `whatsapp_template._get_template_vals_from_response` | `quality_score` assumed present; `int(id)` cast | tolerant; id stays `str` |
| 16 | `whatsapp_message.create` | **any** inbound message that is not an opt-out word *removes* the number from the blacklist; keyword regex is `[a-zA-Z]+` (cannot match Persian) | keep the semantic (parity, **D17**), Unicode keywords |
| 17 | `whatsapp_account` safe fields (`whatsapp_account/models/account_move.py`) | lists `amount`; `account.move` has no such field (`amount_total` is used by its own demo template, outside the safe set) | `amount_total`, `amount_residual` |
| 18 | `whatsapp_pos/models/res_config_settings.py` | invoice-template constraint tests `pos_receipt_template_id.phone_field` | test the invoice template |
| 19 | `whatsapp_payment` | `action_send_whatsapp` passes `default_res_id/default_res_model`, composer reads `active_*` | test flow; pass `active_*` |
| 20 | `whatsapp_website_sale.sale_order.action_confirm` | send errors can break order confirmation | savepoint + log |
| 21 | `marketing_automation_whatsapp` | (a) `whatsapp_error` flags quick-reply buttons (`url_type` default `static`); (b) status map key `'send'` ≠ state `'sent'`, and `whatsapp_delivered` is not a declared trigger; (c) GC domain compares a one2many with the string `'False'` | fix (a), drop/declare (b), D16 for (c) |
| 22 | `whatsapp_template_variable` form view | title "Template Button" | fix |
| 23 | `whatsapp_event` / `whatsapp_pos` | rely on context hacks (`filter_template_on_event`, `template_types`) | keep (documented seams) |

## 3. Extension contract (hooks bridge modules and tests rely on — keep names stable)

| Hook | Declared on | Used by |
|---|---|---|
| `_get_unimsg_safe_fields()` → set of field paths | any model | template variables of non-admin authors (every bridge) |
| `_unimsg_get_safe_phone_fields()` | `base` | `phone_field` of templates; `test_unimsg` extends it |
| `_unimsg_get_responsible(related_message, related_record, account)` | `base` | `unimsg_event` (event user); channel resolution (F3-b) |
| `_unimsg_get_portal_url()` | `base` | `portal_url` variables; `unimsg_event` |
| `_find_default_for_model(model)` | `unimsg.template` | composer default, `unimsg_pos` (marketing only) |
| `_get_sample_record()` | `unimsg.template` | submit with a report header (`unimsg_account` for `account.move`) |
| `_get_additional_button_values(button)`, `_filter_dynamic_buttons()`, `_get_url_button_data(button)` | template/button | marketing automation (tracked URLs) |
| `_get_send_template_vals(record, message)` | template | marketing automation (link shortening) |
| `_get_gc_domain()` | `unimsg.message` | marketing automation |
| `_process_statuses(value)` → processed messages | `unimsg.message` | marketing automation (events) |
| `_handle_error(failure_type, code, message)` | `unimsg.message` | marketing automation (cancel traces, bounced) |
| `_create_messages(force_create)` / `_send_template(force_send_by_cron)` | `unimsg.composer` | server action, event, marketing automation, website_sale, POS |
| `_send(force_send_by_cron)` | `unimsg.message` | composer, marketing automation |
| `_find_active_channel(identifier, sender_name, create)` | `unimsg.account` | `_post_message_in_active_channel` |
| `_find_or_create_from_unimsg_identifiers`, `_update_from_unimsg_identifiers` | `res.partner` | identity layer |
| `message_post(unimsg_inbound_msg_uid=…, parent_msg_id=…)` kwargs | `discuss.channel` | inbound pipeline, MA reply detection |
| `unimsg.platform.supports(feature)` | data model | composer, MA triggers, front-end table |

## 4. Verification items (resolve in P0, referenced as `[VERIFY P0-n]`)

Items 1–5 are plan §14 (1 = R1 `to=user_id`, 2 = live host, 3 = `GRAPH_PUBLIC_URL`, 4 = media id as `header_handle`, 5 = quality/account payload shapes).

| ID | Question | State |
|---|---|---|
| P0-6 | media id accepted as `example.header_handle[0]` (= plan §14.4) | open |
| P0-7 | `paging.next` host equals `graph_base_url` (= plan §14.3) | open |
| P0-8 | `fa`, `ar` and the rest of Meta's language list accepted (= plan §14.8) | open |
| P0-9 | which `link` URLs the public input validator accepts for media (core also accepts `id`) | open — evidence in `send.go:326-360` |
| P0-10 | template id format | **resolved**: `^[1-9]\d{15}$` (`templates_graph.go:33`) |
| P0-11 | which adapters emit `delivered` / `read` statuses (drives marketing triggers and seen-indicators) | open |
| P0-12 | does a customer message on non-WhatsApp channels carry `contacts[0].wa_id`? (identity layer) | open (= plan §14.6) |
| P0-13 | FontAwesome icons for Telegram/Instagram in Odoo 18 | **resolved**: `fa-telegram`, `fa-instagram`, `fa-whatsapp`, `fa-comments` are in `odoo/addons/web/static/src/libs/fontawesome/css/font-awesome.css` (FA 4.7) |

## 5. Decisions added by this pass (extend plan §13)

| ID | Question | Default |
|---|---|---|
| D14 | Reactions in Discuss for unimsg threads (reference hoot test hides "Add Reaction" while server supports reactions) | enabled where `platform.reactions == True` |
| D15 | POS receipt image on platforms where a template media header degrades | send the image as a separate media message after the text |
| D16 | Message GC vs marketing traces | GC only messages **without** traces |
| D17 | Inbound non-opt-out message removes the blacklist entry (reference behaviour) | **DECIDED: keep** (parity), plus an explicit note on the partner; setting `unimsg.optin_on_inbound` (default on) |
| D18 | Composer free-text storage: 10 fixed fields (reference) vs lines | **fixed fields, as the reference** (follows the parity rule you set); no `unimsg.composer.line` |
| D19 | Bridge demo templates have no account until the admin runs "Set up demo templates" | yes |
| D20 | Sending never happens in the caller's transaction | **`unimsg.message._send()` only queues** and triggers the send cron (woken at commit, nothing if the transaction rolls back); the cron works in committed chunks with a time budget and pushes every state change to the open Discuss thread. Clicks, automations, schedulers, the POS and marketing runs therefore never wait for unimsg. Replaces the reference's "one message: send inline" |
| D21 | Template media header on a channel that cannot carry it (refines D15) | platform flag `template_media_header` (default on): when off, the template goes without the header and the file follows as a media message; the template form warns, also when the file exceeds the channel's size limit. **[VERIFY]** which seeded channels need the flag off |
| D22 | `Send Unimsg Message` on a deletion automation | refused like the mail/follower/activity actions, by the auto-install bridge `unimsg_base_automation` (the core must not depend on `base_automation`) |
| D23 | Retry of a message that failed after unimsg accepted it | new `Idempotency-Key` (unimsg replays the stored answer of an accepted key for 24 h); the key is kept only after a network timeout |
| D24 | Read receipts and typing | queued on the channel (`unimsg_read_pending_uid`), sent by a cron; only on platforms with `read_receipts`; typing at most every 10 s |

## 6. Build order refinements (plan §9)

- **P1** additionally needs: `UnimsgApi` + `FakeGraphServer` harness (`spec/60`), `unimsg.webhook.event` and the cron (tests depend on it), error `classify()` table-driven tests.
- **P2** gets the identity layer (`spec/50` §50.1) and the front-end `PLATFORMS` table.
- **P4** order inside bridges: `unimsg_sale` → `account` → `payment` → `delivery` → `website_sale` → `hr_referral` → `event` → `pos` → `marketing_automation` (smallest first; MA last because it touches `_process_statuses`, `_handle_error`, `message_post`, GC).
