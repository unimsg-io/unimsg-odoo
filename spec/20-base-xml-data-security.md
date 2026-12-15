# 20 — Base module: views, wizards, data, security, crons, assets

Source of truth: `enterprise/whatsapp/{views,wizard,data,security}/*` (read in full). Rename per `technical-spec.md` §1. Odoo 18 view syntax (`<list>`, `invisible="expr"`, `<chatter/>`, `<setting>`).

## 20.1 `__manifest__.py` facts to mirror

Reference: `depends ['mail','phone_validation']`, `external_dependencies.python ['phonenumbers']`, `category 'Marketing/WhatsApp'`, `application True`, load order of `data`: server-action data → cron → module category → preview template → groups → rules → access csv → wizards → views → settings → menus → partner view; `demo: data/whatsapp_demo.xml`.
Asset bundles (reference): `web.assets_backend` = `scss/*.scss`, `core/common/**`, `core/web/**`, `core/public_web/**`, `**/common/**`, `**/web/**`, `components/**`, `views/**`, minus `*.dark.scss`; `web.assets_web_dark` = `*.dark.scss`; `web.assets_unit_tests` = `static/tests/**`.
**Gotcha:** the glob `static/src/**/common/**/*` and `**/web/**/*` also pull `chatter/web/*` and `discuss/core/common/*`; a flatter layout would silently drop them. Keep the same folder names.
Ours: identical bundles with `unimsg/` prefix; add `('remove', 'unimsg/static/src/**/*.dark.scss')`; `data` order: groups → category → rules → csv → platform data → crons → server action → preview template → wizards → views → settings → menus.

## 20.2 Views (one row per reference record)

| Reference record (file) | Model | Content (verified) | Unimsg changes |
|---|---|---|---|
| `whatsapp_account_view_tree` | account | name, phone_uid, account_uid, app_uid, companies (multi-company group) | + `platform` (badge with icon), `connection_state`, `webhook_state`; drop nothing |
| `whatsapp_account_view_form` | account | stat button "Templates" (`fa-whatsapp`, `action_open_templates`); archived ribbon; title name; section **Sending Messages** (doc link) with `<setting>` blocks: `app_uid`, `app_secret` (password), `phone_uid` (required), `account_uid` ("WhatsApp Business Account ID"), `token` (password); buttons **Test Credentials**, **Synchronize Templates**; section **Receiving Messages**: `callback_url` (`CopyClipboardURL`), `webhook_verify_token` (`CopyClipboardChar`); section **Notifications**: `notify_user_ids`, `allowed_company_ids`; `<chatter/>` | + header: `platform`, `graph_base_url`; health banner (state/quality/tier/last check); **Register webhook** button + `webhook_state` badge + `last_webhook_at`; window policy block; optional "Public API companion" group (hidden when empty); stat buttons Messages / Conversations; per-platform icon in the title |
| `whatsapp_account_view_search`, `whatsapp_account_action` | | search by the four ids + archived filter; action list/form with a "No Account Configured yet!" help pointing to Meta for Developers | help text → "Create an App in unimsg (Settings → Apps), then connect it here"; link to `docs.<domain>` |
| `whatsapp_message_view_tree` | message | `create="0"`; create_date, create_uid (avatar), `mobile_number` "Sent to", template (optional hidden), body (hidden), `state` badge (info=sent, success=delivered/read, danger=error/cancel), failure_type/reason (hidden); row buttons **Retry** (state in error/cancel → `button_resend`) and **Cancel** (state `draft` — ⚑ the reference tests `draft`, which is not a state; use `outgoing`) | + `platform`, `degraded` icon, `error_code` (hidden) |
| `whatsapp_message_view_graph` | | line graph by `create_date:day` × `state`, sample data | same |
| `whatsapp_message_view_form` | | statusbar; button **Cancel** (state `outgoing`); fields mobile number, body, mail_message, `free_text_json`, failure type/reason, create date, template, `msg_uid` — all read-only | + platform, account, `degraded_note`, `error_details`, `retry_not_before`, `idempotency_key` (debug group) |
| `whatsapp_message_view_search` | | fields create_date, mobile_number, body, state; filters Sent/Delivered/Read/Failed, Last Week/Month/Year (python `context_today() - timedelta`), date filter, group-by recipient/state/template | + platform filter/group-by, Degraded filter |
| `whatsapp_message_action` | | list,graph; default `search_default_last_week` | same |
| `whatsapp_template_view_form` | template | header buttons: **Reset to draft** (rejected/approved, admin), **Submit for Approval** (account set and draft, admin), **Allow Multi / Disallow Multi** (approved; with a `confirm`), **Sync Template** (when uid), **Preview** (opens `whatsapp.preview` with `active_id`); statusbar draft,pending,approved; warning alert when a call-number button looks invalid; stat button Messages; archived ribbon; title; left group: account (admin, readonly unless draft), `model`, `model_id`, `phone_field` (`DynamicModelFieldSelectorChar`), `template_type`, `allowed_user_ids` (avatars); right group: `template_name`, `lang_code`, `header_type`, `header_text` (required for text; placeholder "Invitation for {{1}}"), three variants of `header_attachment_ids` (image: `image/jpeg, image/png`; document: office/pdf/txt and hidden when a report is chosen; video: `video/mp4`; all `number_of_files: 1`), `report_id` (document header without attachment), `footer_text`, `quality` (priority widget, hidden for `none`), hidden `wa_template_uid`; notebook **Body** (`whatsapp_text_variables` widget, required, readonly outside draft), **Buttons** (editable list: sequence handle, type, name, call number / URL / URL type, conditionally required/readonly/invisible), **Variables** (editable, no create/delete: display_name, demo_value (required), field_type, `field_name` (dynamic selector, shown for `field`), hidden model/line_type/name with `force_save`); `<chatter/>` | + `platform` (read-only, from account) and a **Preview** tab with *WhatsApp look* and *what this channel receives* (degraded text); status `in_appeal`, `paused`, `disabled`, `limit_exceeded` visible in the statusbar only when set; `error_msg`/`review_note` alert on rejected; **Submit** disabled while `limit_exceeded`; keep the same accepted file types as the reference (parity); extra types only via the platform table in a later version |
| `whatsapp_template_view_tree` | | handle, name, model, account (admin, hidden), template_name (hidden), header type (hidden), creator avatar, create date (hidden), quality (hidden), status badge (success approved / danger rejected) | + platform |
| `whatsapp_template_view_kanban` | | card: name, model, status label; footer: quality, create date, `fa-whatsapp` + messages count, allowed users avatars | platform icon instead of the fixed `fa-whatsapp` |
| `whatsapp_template_view_search` | | name, body, model; My Templates; Draft/Pending/Approved; Archived; group by model/status/account | + platform |
| `whatsapp_template_action` | | `path="whatsapp"` (URL `/odoo/whatsapp`), list/kanban/form; help links to Meta | `path="unimsg-templates"` |
| `whatsapp_template_button_view_tree/form`, `…variable_view_tree/form` | | plain debug views (the variable form title is copy-pasted "Template Button" ⚑) | port; fix title |
| `discuss_channel_view_form` (inherit `mail.discuss_channel_view_form`, priority 11) | `discuss.channel` | name read-only for WA channels; new group (visible for WA): account, `last_wa_mail_message_id` | for `unimsg` |
| `discuss_channel_view_list_whatsapp` | | list `js_class="whatsapp.discuss_channel_list"`, `decoration-muted="not whatsapp_channel_active"`, `default_order="last_wa_mail_message_id asc"`, columns create date, name, members | `js_class="unimsg.discuss_channel_list"`; + platform, account |
| `ir_actions_server_view_form_whatsapp` | `ir.actions.server` | `wa_template_id` after `link_field_id`, visible/required when `state == 'whatsapp'`, `no_create` | for `unimsg` |
| `res_config_settings_view_form` | settings | `<setting id="module_whatsapp">` before `tenor_api_key` with button "Configure Meta Accounts" | "Configure Accounts" |
| `view_partner_form` (priority 15) | partner | stat button in `button_box` (`fa-whatsapp`, label "Chats", `wa_channel_count`) invisible when 0, → `action_open_partner_wa_channels` | platform-neutral icon (`fa-comments`) + per-platform counts in the tooltip |
| `whatsapp_composer_view_form` | composer | invalid-number alerts (single: danger "make sure to set a country…"; batch: info "N recipients have an invalid number and will be skipped"); fields: template (domain: model, `approved`, `template_type in context.template_types`; no create/edit/open), `phone` (single), conditional header/free text 1..10 and button URL 1..2, preview on the right; footer buttons **Send Message**, **Close** | **same form**: keep the fixed `header_text_1`, `free_text_1..10`, `button_dynamic_url_1..2` fields with the same `invisible`/`required` expressions (parity rule); additive only: recipient label per platform, a platform preview toggle |
| `whatsapp_preview_view_form` + `whatsapp_preview_action_from_template` | preview | read-only preview; action `target=new`, `binding_model_id=False`, context `default_wa_template_id=active_id` | same |

## 20.3 Menus (`whatsapp_menus.xml`)
`whatsapp_menu_main` (icon `static/description/icon.png`, sequence 260, no group on the root) → **Templates** (seq 0, admin), **Messages** (seq 1, admin), **Configuration** (admin) → **WhatsApp Business Accounts**. Ours: root **Unimsg** → Conversations (list of channels, js_class), Templates, Messages, Configuration → Accounts, Webhook events (debug group), Platforms (read-only data). Root icon: a dedicated `icon.png` (no Meta artwork).

## 20.4 Data

| Reference | Content | Unimsg |
|---|---|---|
| `ir_module_category_data.xml` | `base.module_category_marketing_whatsapp` (seq 110) | `base.module_category_marketing_unimsg` |
| `res_groups.xml` | `group_whatsapp_admin`, name "Administrator", `base.user_admin` is a member | `group_unimsg_admin` |
| `ir_cron_data.xml` | `ir_cron_send_whatsapp_queue` — `model._send_cron()` every **1 hour** (also `_trigger()`ed) | every **15 min** |
| `ir_actions_server_data.xml` | "WhatsApp : Resend failed Messages" bound to the message list (`binding_view_types=list`) → `records._resend_failed()` | same |
| `whatsapp_templates_preview.xml` | QWeb `whatsapp.template_message_preview`: bubble with header (icon placeholder for non-text headers `/whatsapp/static/img/<type>.png`; location block shows `{{Location name}}`/`{{Address}}`), body (`direction` from template language), footer, fixed timestamp `06:00`, up to **3 buttons** (or 2 + "See all options" when ≥4), icons phone/external-link/reply | port; header placeholders are our own images; **degraded variant** template (text + `[1] Label` lines) |
| `neutralize.sql` | `UPDATE whatsapp_account SET token='dummy_token'` | + blank `public_api_key`, `app_secret`, `webhook_state='unknown'`; deactivate crons |
| `whatsapp_demo.xml` (noupdate) | a WA `discuss.channel` "Brandon Freeman (demo)" with number `(355)-687-3262`, partner `base.res_partner_address_15`, group `base.group_system`; one welcome mail message of type `whatsapp_message` | demo account (fake ids) + channel per platform, **no** real tokens |
| *(new)* `unimsg_platform_data.xml` | capability rows (plan §3.5) | |

## 20.5 Security (`security/*`)

**Access (`ir.model.access.csv`)** — verbatim matrix:

| Model | `base.group_user` | `group_whatsapp_admin` | `base.group_system` |
|---|---|---|---|
| `ir.model` | — | R | — |
| account | R | RWC (no delete) | RWCD |
| composer (transient) | RWCD | — | — |
| message | RWC | RWCD | — |
| preview (transient) | RWCD | — | — |
| template, button, variable | R | RWCD | — |

Ours: same + `unimsg.contact.identity` (user R, admin RWCD), `unimsg.webhook.event` (admin R only; created via sudo), `unimsg.platform` (all R).

**Record rules (`ir_rules.xml`, noupdate)** — verbatim:
- account: `allowed_company_ids in company_ids`
- composer, preview: `create_uid = user.id`
- message: user → `create_uid = user.id`; admin group → all
- template: company rule (`wa_account_id = False or wa_account_id.allowed_company_ids in company_ids`), user rule (`allowed_user_ids = False or user in allowed_user_ids`), admin all
- button / variable: same two rules through `wa_template_id.*`
Ours: identical, plus identity rule through the account company.

**Field-level groups:** `app_secret`, `token`, `webhook_verify_token`: `groups='whatsapp.group_whatsapp_admin'`; `partner.wa_bsuid*` admin. Ours also: `app_secret_previous`, `public_api_key`.

## 20.6 Crons, autovacuum, server actions (full list)

| Name | Type | Interval | Function |
|---|---|---|---|
| Send queued messages | cron | 15 min (+trigger) | `unimsg.message._send_cron` |
| Process webhook events | cron | trigger-driven + 5 min safety | `unimsg.webhook.event._cron_process` |
| Poll pending templates | cron | 5 min while any `pending` | `unimsg.template._cron_poll_pending` |
| Refresh account health | cron | 1 h | `unimsg.account._cron_refresh_health` |
| Clear previous secret | cron | 1 h | `_cron_gc_previous_secret` (48 h) |
| GC webhook events | autovacuum | daily | keep 7 days of `done`, 30 of `error` |
| GC messages | autovacuum (ref) | daily | `_gc_unimsg_messages` |
| Unpin idle channels | autovacuum (ref) | daily | `_gc_unpin_unimsg_channels` |
| Resend failed | server action | binding | `records._resend_failed()` |
| Back-fill (optional) | cron | nightly | Public-API companion |
| Marketing automation | existing `marketing.activity` cron | | `_execute_unimsg` |

## 20.7 Static assets
Described in `40-frontend.md`. Icons: `static/description/icon.png|svg`; preview placeholder images `static/img/{image,video,document,location}.png`; `static/pdf/test.pdf` and `static/video/test.mp4` are test fixtures used by the hoot/tour/python tests (create our own tiny files).
