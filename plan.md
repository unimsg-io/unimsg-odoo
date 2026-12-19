# unimsg for Odoo — plan

Status: **draft for review, revision 2** (2026-12-16 investigation). Nothing is implemented.

> **Revision 2 — what changed and why.** Revision 1 treated unimsg's WhatsApp-compatible "Graph" API as partly unbuilt and
> recommended the native Public API + Svix instead. That was wrong: I had read the *local* `services/core` checkout
> (`main` @ `1f63e51`), which is **10 commits behind `origin/main` @ `4417457`**. `origin/main` contains the complete
> Graph facade — messages (all rich types), media upload/download, **message templates CRUD + rules-based review + status
> webhooks**, business profile, `subscribed_apps`, mark-as-read/typing, reactions, Meta-signed callbacks — plus a pinned
> OpenAPI document (`services/core/docs/openapi/graph-v1.yaml`, contract-tested both directions). The umbrella docs
> (`docs/guides/whatsapp-compat-support-matrix.md`, dated 2026-12-15) already said so; `docs/design/apps-and-keys.md` is the
> stale one. **Consequence:** the transport decision flips to the Graph API, and the Odoo module family can mirror enterprise
> `whatsapp` almost 1:1, instead of being a generalisation built on a thinner API. Everything below is rewritten accordingly.

- Target repo: `/Users/otahmasebi/PycharmProjects/Odoo/Odoo17/src/unimsg` (branch `18.0`, no commits yet,
  remote `ssh://git@git.owti.ir:2222/odoo/modules/unimsg.git`).
- Reference module: `/Users/otahmasebi/PycharmProjects/Odoo/Odoo17/src/enterprise/whatsapp` (+ satellites).
- Platform: `/Users/otahmasebi/GolandProjects/unimsg`. **Read `services/core` from `origin/main`, not from the working tree**
  (`git -C services/core show origin/main:<path>`); the checked-out tree is stale and carries uncommitted WIP that must not be touched.
- Items I could not confirm are marked **[VERIFY]** and collected in §14 (+ `technical-spec.md` §4).
- **Function-level detail lives in [`technical-spec.md`](technical-spec.md)** (index) and `spec/10…60-*.md`: per-file/per-function port tables, flows F1–F15, view/JS/test specs, reference defects (§2 there) and the extension contract (§3 there). This plan stays the decision record.

---

## 0. Executive summary

1. **Goal.** An Odoo module family `unimsg*` that does for *every unimsg channel* (WhatsApp, Telegram, Instagram DM,
   Bale, Rubika, Eitaa, website live chat) what enterprise `whatsapp*` does for WhatsApp: accounts, templates, outbound
   messages with delivery state, inbound messages into Discuss, composer on any record, server actions, bridges to
   sale / accounting / POS / events / delivery / HR referral / website sale / marketing automation.
2. **Odoo version.** `Odoo17/` is only a directory name; `src/odoo/odoo/release.py` is `(18, 0, 0, FINAL, 0, '')`, enterprise
   and the target repo are `18.0`. **We build for Odoo 18.0.**
3. **Transport (D1, now settled by evidence): unimsg's Graph-compatible API (an "App").** One unimsg **App** = one channel
   account = one Odoo `unimsg.account`, carrying exactly the seven enterprise fields (App ID, App Secret, WABA ID, Phone Number
   ID, access token + callback URL + verify token). "All channels" = *one App per connected channel account*, in any
   number, of any `channel_type`. The wire protocol is Meta's, so `UnimsgApi` is a near copy of `WhatsAppApi` with a
   configurable base URL (`https://graph.<domain>`), and the webhook controller is a near copy of enterprise's
   (`X-Hub-Signature-256`, `hub.challenge` handshake, one change per POST).
4. **What is genuinely different from enterprise** (all verified in `origin/main`, §3.4): (a) **no `/{app-id}/uploads`**
   (resumable upload) → connection test and template media-header samples need a different path; (b) review of
   templates is **rules-based and asynchronous**, quality is always `UNKNOWN`; (c) templates are **rendered by core into the
   channel's message types** — non-WhatsApp channels get text / interactive fall-backs (`X-Unimsg-Degraded` header);
   (d) the webhook payload **does not say which channel** it is from (planned additive `metadata.channel_type` is *not*
   in `origin/main`) → the platform is configured on the Odoo account; (e) **non-phone identities**: for Telegram/Bale/Rubika
   inbound identities are usually `user_id`, not phone, and the Graph `to` validation for phone-typed channels may refuse a
   `user_id` on reply — **the single biggest open risk (R1, §11)**; (f) messages sent from the unimsg inbox by agents and group
   messages are **not** delivered to an App's callback; (g) no Flows/catalog/payments/groups/BSUID (none are needed to match
   enterprise `whatsapp`, which uses none of them).
5. **Public API v1 stays as an *optional* companion** (global key `umk_live_…`): `GET /apps` (gives `channel_type`!),
   `GET /channel-accounts`, `GET /conversations[/{id}/messages]` + `GET /messages` for back-fill and reconciliation,
   opt-out/opt-in. Not required for the core flow.
6. **Delivery order.** P0 live contract probe (incl. patching the enterprise module's base URL as a throw-away smoke test) →
   P1 `unimsg` base at full `whatsapp` parity for one WhatsApp App → P2 multi-platform generalisation (platform capabilities,
   identities, icons, window policy) → P3 composer/actions/templates polish → P4 bridges + marketing automation →
   P5 optional Public-API companion → P6 hardening/i18n/release.
7. **Licence.** Reference code is `OEEL-1` (proprietary): we reimplement behaviour, never copy files. Our manifests use `LGPL-3`
   like `op_whatsapp`/`op_sms_gateway` (**decided** D9, confirmed by you).

---

## 1. Environment facts (verified)

| Fact | Evidence |
|---|---|
| Odoo core is 18.0 | `src/odoo/odoo/release.py` → `version_info = (18, 0, 0, FINAL, 0, '')` |
| Enterprise is 18.0 and *newer than* `Odoo18/` | `git -C src/enterprise branch` = `18.0`; contains `whatsapp_identifiers`; Graph `v23.0` in `whatsapp/tools/whatsapp_api.py` |
| Target repo is empty | `git -C src/unimsg log` → "branch '18.0' does not have any commits yet" |
| Sibling repos are multi-module repos | `src/op_sms/{op_sms_gateway,op_mass_mailing_sms}`, `src/op_whatsapp/{op_whatsapp,op_whatsapp_wallmessage,op_mass_mailing_whatsapp}`, each with `CONTRIBUTING.md`, `COPYRIGHT`, `LICENSE`, `.pre-commit-config.yaml`, `.gitignore` |
| Repo conventions | `src/op_sms/CONTRIBUTING.md`: series branch `18.0`; work on `feature/18/<slug>`; Conventional Commits, scope = module dir; manifest `18.0.X.Y.Z`; per-module `CHANGELOG.md`; ruff 88 cols + OCA pre-commit; merge commits, no squash; Google docstrings + type hints |
| Existing add-ons that extend `whatsapp` | `src/op_whatsapp/op_whatsapp` (`_inherit = "whatsapp.account"`, depends `['whatsapp']`) — independent of us; ours must coexist (§6.7) |
| **unimsg core checkout is stale** | `git -C services/core log -1` = `1f63e51`; `origin/main` = `4417457` (+10 commits: slice 4 templates `27e71f7`, Graph hardening + `graph-v1.yaml` `16a0e89`, slice-5 global-key families `e7bf725`, `96ebb6b`, `94dc554`, `4417457`) |
| Umbrella submodule pointers | `git submodule status` shows `+` on `services/core` (checked-out ≠ recorded); `adapters/instagram-dm` is **not checked out** |

---

## 2. Reference anatomy — enterprise `whatsapp` (what we must reproduce)

`whatsapp/__manifest__.py`: `depends: ['mail', 'phone_validation']`, python dep `phonenumbers`, `application: True`,
category `Marketing/WhatsApp`, assets in `web.assets_backend` (+ `web.assets_web_dark`, `web.assets_unit_tests`).

### 2.1 Python

| File | Responsibility | unimsg equivalent / change |
|---|---|---|
| `models/whatsapp_account.py` (`whatsapp.account`) | Credentials (app_uid, app_secret, account_uid, phone_uid, token), `webhook_verify_token`, `callback_url`, `notify_user_ids`, template sync, test connection, **inbound processing** `_process_messages` (text, button, media, location, contacts, reaction), `_find_active_channel*` | `unimsg.account` — **one record = one unimsg App = one channel account**, same seven credential fields. Inbound processing becomes `_process_messages` on the same account model (webhook payloads are the same Meta shapes), writing through `unimsg.webhook.event` (§5.5, §7.3). `whatsapp_identifiers` is folded into `unimsg.contact.identity` (§6.4). |
| `tools/whatsapp_api.py` (`WhatsAppApi`) | All HTTP: templates CRUD, `/{phone}/messages`, media upload/download, test connection; error envelope → `WhatsAppError`; blocks calls under `threading.current_thread().testing`; 10 MB response cap; `(10, 30)` s timeout | `tools/unimsg_api.py` (`UnimsgApi`): same shape, **configurable base URL**, testing guard, `(10, 30)` s timeouts, 10 MB cap, error envelope → `UnimsgError`; drops the two `/uploads` calls (§3.4); adds `mark_read`, `get_phone_node`, `subscribe_app`, `delete_template`, `read X-Unimsg-Degraded`. |
| `tools/whatsapp_exception.py` | `WhatsAppError(message, error_code, failure_type)` | `UnimsgError(message, error_code, failure_type, http_status, retry_after)` |
| `tools/retryable_codes.py`, `tools/bounced_codes.py` | Meta error-code sets → `whatsapp_recoverable` / `bounced` | **Not reused as is**: `131026` is in the reference's BOUNCED set but unimsg emits it for *every* failed status (real reason in `error_data.details`), and request-shape errors are "retryable" there. Replaced by a table-driven `classify(code, details)` (§7.6; `spec/10-base-python.md` §10.1). |
| `tools/phone_validation.py` (`wa_phone_format`, `wa_phone_format_for_blacklist`) | WhatsApp number = `{cc}{national}` with leading-zero handling | Reused logic for **phone-addressed** channels (whatsapp, telegram, bale, rubika per `domain.ChannelIdentifierType`); not applied to username channels. |
| `tools/lang_list.py` | Meta template language list | Port the list; confirm with the unimsg validator that `fa`/`ar` are accepted (`technical-spec.md` P0-8). |
| `models/whatsapp_message.py` (`whatsapp.message`) | Message ledger: state machine (`outgoing, sent, delivered, read, replied, received, error, bounced, cancel`), `failure_type`, `msg_uid` unique, opt-out ("stop") → `phone.blacklist`, `_send_cron` (limit 500, `_trigger`), `_send_message` (template / attachment / text, dedupe, parent reply), `_handle_error`, `_process_statuses`, `_update_message_fetched_seen`, GC > 15 days | `unimsg.message` — same ledger and cron, different transport + wider type set. |
| `models/whatsapp_template.py` (947 lines) | Template ↔ Meta: components (header/body/footer/buttons), variables `{{n}}`, submit/sync, `_get_send_template_vals`, report-as-header, `_can_use_whatsapp`, `_find_default_for_model` | `unimsg.template` — same Graph template API (rules-based review, async), §5.4 / §6.3. |
| `models/whatsapp_template_variable.py` | Variable typing (`user_name`, `user_mobile`, `free_text`, `portal_url`, `field`), safe-field check (`_get_whatsapp_safe_fields`), `_get_variables_value` | Same, renamed `_get_unimsg_safe_fields`. |
| `models/whatsapp_template_button.py` | `url` (static/dynamic), `phone_number`, `quick_reply`; limits 10 / 2 url / 1 call | Same data; mapped to Graph template buttons (identical payload) and degraded per platform by core (§8.3). |
| `models/discuss_channel.py` | `channel_type='whatsapp'`, `whatsapp_number`, `whatsapp_partner_id`, `wa_account_id`, 24 h validity, SQL constraint `group_public_id_check`, `_get_whatsapp_channel_from_identifiers` (find/create channel, add responsible members, post "related document" notes), `message_post` override (split audio, create outbound `whatsapp.message`), `whatsapp_channel_join_and_pin` | `channel_type='unimsg'`, `unimsg_account_id`, `unimsg_identity_id`, `unimsg_partner_id`, `unimsg_identifier`, `unimsg_platform` (related) — §6.5. |
| `models/discuss_channel_member.py` | Autovacuum: unpin read channels after 1 d / 5 d | Port as is for `channel_type='unimsg'`. |
| `models/mail_message.py` | `message_type='whatsapp_message'`, `wa_message_ids`, reaction send/receive, `_to_store` adds `whatsappStatus` | `message_type='unimsg_message'`, `unimsg_message_ids`, `_to_store` adds `unimsgStatus`; reactions when API supports (U4). |
| `models/mail_thread.py` | `canSendWhatsapp` in thread store | `canSendUnimsg`. |
| `models/res_partner.py` | Find/create partner from number, `_search_on_phone_mobile` raw SQL, `wa_channel_count`, `action_open_partner_wa_channels` | Generalised identity resolution (§6.4) + `unimsg_channel_count`. |
| `models/models.py` (`base`) | `_whatsapp_phone_format`, `_whatsapp_get_portal_url`, `_whatsapp_get_responsible` (user_id/user_ids → author → creator → writer → account.notify_user_ids), `_wa_get_safe_phone_fields` | Renamed `_unimsg_*`; same heuristics. |
| `models/ir_actions_server.py` | Server-action state `whatsapp`, runs `whatsapp.composer._send_whatsapp_template(force_send_by_cron=True)` | state `unimsg`. |
| `models/res_users_settings.py` | `is_discuss_sidebar_category_whatsapp_open` | `is_discuss_sidebar_category_unimsg_open`. |
| `wizard/whatsapp_composer.py` | Transient: `res_ids`, `res_model`, `batch_mode`, `phone`, free-text slots (header + 10 body + 2 button URLs), preview, `_create_whatsapp_messages` (logs a `mail.message` per record, then `whatsapp.message`), `_send_whatsapp_template` | `unimsg.composer` + channel-account picker, per-channel preview. |
| `wizard/whatsapp_preview.py` | Template preview | `unimsg.preview` |
| `controller/main.py` | `GET /whatsapp/webhook/` (hub verify), `POST` (X-Hub-Signature-256 HMAC with app secret; routes `messages` → statuses + inbound; template status/quality/category updates) | `GET/POST /unimsg/webhook` — **same contract as enterprise** (hub verify; `X-Hub-Signature-256` HMAC with the App secret; one change per POST; `messages`, template and account fields) but queued into `unimsg.webhook.event` (§5.5, §7.2). |
| `data/ir_cron_data.xml` | `ir_cron_send_whatsapp_queue` hourly (+`_trigger`) | Same pattern. |
| `data/neutralize.sql` | `UPDATE whatsapp_account SET token='dummy_token'` | `token='dummy_token'` + blank `app_secret`, `app_secret_previous`, `public_api_key`; `webhook_state='unknown'`; deactivate unimsg crons. |
| `security/*` | Group `group_whatsapp_admin`; ACL CSV; rules: account per allowed company, message "own" vs admin, template per allowed users/companies, button/variable follow template | Same matrix with `unimsg.*` (§6.6). |
| `views/*`, `data/whatsapp_templates_preview.xml` | Account/template/message/button/variable views, menus, settings block, partner button, discuss channel list view `js_class="whatsapp.discuss_channel_list"`, QWeb preview | Port structure; add platform badge, channel-account views. |

### 2.2 JavaScript (Odoo 18 mail framework; all are `patch(...)` of core classes)

`static/src/core/common`: `thread_model_patch` (importantCounter, autoOpenChatWindow, canLeave/canUnpin, avatar, `isChatChannel`, valid-until),
`composer_patch` (+xml: disable composer after 24 h, one attachment only, hide action buttons), `message_patch`
(+xml: status icon/title, `.o_whatsapp_channel_redirect` click), `message_model_patch` (not editable; reply gating),
`store_service_patch` (`message_type='whatsapp_message'` in post params; `openWhatsAppChannel`), `thread_icon_patch.xml` (`fa-whatsapp`),
`im_status_patch`, `chat_window_patch`. `core/public_web`: `discuss_app_model_patch` (sidebar category), `messaging_menu_patch`
(tab). `core/web`: `channel_selector_patch` (search channels), `discuss_app_category_model_patch` (sort), `messaging_menu_patch.xml/scss`,
`channel_member_list_patch`, `discuss_sidebar_category_item_patch.xml`. `chatter/web/chatter_patch` (`sendWhatsapp`),
`components/phone_field` (+`whatsapp_button`: "send via WhatsApp" next to phone fields, option `enable_whatsapp`),
`components/whatsapp_variables_text_field`, `views/whatsapp_channel_list/*` (list controller opens thread),
`scss/whatsapp_preview(.dark).scss`, tests in `static/tests/*.test.js` + `mock_server/mock_models/*`.

### 2.3 Satellite modules (all `auto_install: True`)

| Enterprise | Depends | Does | Ours |
|---|---|---|---|
| `whatsapp_identifiers` (260 LOC) | `whatsapp` | BSUID model `whatsapp_partner_bsuid`; widens account lookup to `{bsuid, number, wa_id}` | **Folded into core** — generic `unimsg.contact.identity` (§6.4); unimsg has no BSUID. |
| `whatsapp_sale` | `sale` | `sale.order._get_whatsapp_safe_fields` + demo templates | `unimsg_sale` |
| `whatsapp_account` | `account` | `account.move` / `account.payment` safe fields + templates (invoice, payment) | `unimsg_account` |
| `whatsapp_payment` | `payment` | payment-link wizard template | `unimsg_payment` |
| `whatsapp_delivery` | `stock_delivery` | picking tracking template | `unimsg_delivery` |
| `whatsapp_website_sale` | `website_sale` | `website.wa_sale_template_id` + settings block; `sale.order.action_confirm` queues that template for each confirmed web order (no cart/abandoned-cart feature) | `unimsg_website_sale` |
| `whatsapp_hr_referral` | `hr_referral` | share job link | `unimsg_hr_referral` |
| `whatsapp_event` | `event` | event mail scheduler "notification_type=whatsapp", registration responsible | `unimsg_event` |
| `whatsapp_pos` | `point_of_sale` | receipt/invoice via WhatsApp (JS `receipt_screen` override, `action_sent_receipt_on_whatsapp`) | `unimsg_pos` |
| `marketing_automation_whatsapp` (569 LOC) | `marketing_automation` | activity type, traces, link-tracker clicks, statistics | `unimsg_marketing_automation` |
| `test_whatsapp` | — | shared test models | `test_unimsg` |

---

---

## 3. unimsg platform — what an Odoo integration can rely on

Sources (all read): `AGENTS.md`, `docs/overview.md`, `docs/message-flow.md`, `docs/core-entity-design.md`,
`docs/guides/{whatsapp-compat-support-matrix,migrating-from-meta-cloud-api,webhooks}.md`, `docs/adr/0011-*.md`,
`docs/design/apps-and-keys.md` (**stale** on templates), `docs/plans/0070-apps-and-whatsapp-compat-v2.md` (build log, §"Legend"),
`services/core/docs/adapter-protocol.md`, and, from `origin/main`: `docs/openapi/{graph-v1,public-v1}.yaml`,
`internal/wacompat/*`, `internal/wacallback/*`, `internal/watemplate/*`, `internal/wamedia/*`, `internal/domain/app.go`.

### 3.1 Domain model (unchanged)

`Workspace` → `ChannelAccount` (connected phone/bot/page) → `Conversation`; `Contact` ↔ `ContactChannelIdentity`
(`identifier_type` `phone|email|username|user_id|lid|group_id|…`); `Message` (inbound/outbound, `pending|sent|delivered|read|failed`).
**`App`** (ADR 0011, `internal/domain/app.go`): a one-channel Cloud-API-compatible integration with `app_id`, `phone_number_id`,
`waba_id` (random numeric strings), an App secret (signs callbacks), one access token (`umk_…`, kind `app`, permissions
`whatsapp_business_messaging` and/or `whatsapp_business_management`), `callback_url`, `callback_fields[]`, `verify_token`,
`service_window` (`enforce|off`; **default enforce for WhatsApp, off otherwise**), `on_limit` (`reject|queue`), `status`
(`active|paused|disabled`). **Apps are created in the unimsg UI** (admin cookie routes `/api/v1/workspaces/{id}/apps`, owner/admin);
there is **no** public-API route to create one (`apps:read` only).

### 3.2 The Graph surface (authoritative: `graph-v1.yaml`, pinned to the router by `internal/wacompat/openapi_contract_test.go`)

Base `https://graph.<domain>/<vNN.N>` (version optional/ignored). Auth `Authorization: Bearer umk_…` (or `?access_token=`; we use the header).
A workspace/global key answers `190`. Routes (`internal/wacompat/router.go` @ `origin/main`):

| Route | Perm | Notes |
|---|---|---|
| `POST /{phone_number_id}/messages` | messaging | `text, image, video, audio, document, sticker, location, contacts(1), interactive(button,list,cta_url), reaction, template`; `status:"read"` + `message_id` (+ `typing_indicator`); `context.message_id` reply; `biz_opaque_callback_data` (≤512); optional `Idempotency-Key`; else identical (token,to,body) within 10 s are collapsed |
| `POST /{phone_number_id}/media` | messaging | multipart; image jpeg/png/webp 5 MB, audio 16 MB, video mp4/3gpp 16 MB, document 100 MB; ids live 30 d |
| `GET /{media_id}` → `{url, mime_type, sha256, file_size, id}`; `GET /media/{signed}` | either | URL valid 5 min, bearer required; inbound ids valid 7 d; `DELETE /{media_id}` uploads only |
| `GET /{waba_id}/phone_numbers`, `GET /{phone_number_id}?fields=`, `GET /{waba_id}` | mgmt | derived nodes: `verified_name`=account name, `display_phone_number`=channel identifier, `quality_rating` GREEN/YELLOW/RED from channel health, `status` CONNECTED/DISCONNECTED, `messaging_limit_tier`, `throughput.level=STANDARD`, `platform_type=CLOUD_API` |
| `GET/POST/DELETE /{waba_id}/subscribed_apps` | mgmt | POST `{override_callback_uri, verify_token, subscribed_fields}` runs the `hub.challenge` handshake first and stores nothing on failure |
| `GET/POST/DELETE /{waba_id}/message_templates`, `GET/POST/DELETE /{template_id}` | mgmt | create/list(`fields`, `status`, `category`, `limit`, `after`, `paging.next`)/edit/delete; **rules-based review**, limits 250 templates, 100 creations/h, 10 edits/24 h; only APPROVED/REJECTED editable |
| `GET/POST /{phone_number_id}/whatsapp_business_profile` | mgmt | stored only |
| *absent* | | `/{app_id}/uploads` (resumable upload), `/{app_id}/subscriptions`, register/deregister, 2-step PIN, flows, catalogs, payments, groups, BSUID `recipient` (answers `100`) |

Callbacks (`internal/wacallback`): Meta envelope `{"object":"whatsapp_business_account","entry":[{"id":<waba_id>,"changes":[{"field","value"}]}]}`,
**one change per POST**, `X-Hub-Signature-256: sha256=<HMAC-SHA256(active App secret, exact body)>`; retries immediately, 10 s, 1 m, 5 m, 30 m, 2 h, 6 h, then
every 12 h until 7 days; HTTPS only, 10 s timeout, no redirects, SSRF-checked dial; **an App only receives events of its own channel account, only for subscribed fields,
only while `callback_verified_at` is set; status events only for messages sent by this App's tokens; group messages and agent-sent echoes are not emitted.**
Fields: `messages` (inbound + `statuses[]` sent|delivered|read|failed), `message_template_status_update`, `template_category_update`,
`message_template_quality_update`, `account_update`, `phone_number_quality_update` (last four: payload shapes tagged *(verify)* in core).
Admin routes for ops (cookie auth, not for Odoo): `GET /apps/{id}/deliveries`, `POST …/deliveries/{id}/resend`, `POST …/callback/test|verify`.

Error envelope: Meta's (`error.code`, `error.message`, `error.error_data.details`). Codes in play: `100, 10, 190, 130429 (Retry-After), 131000, 131008, 131009, 131016,
131021, 131026, 131031 (blocked workspace / restricted channel), 131047 (window), 131048 (cold cap), 131050 (opted out), 131051 (type unsupported on channel),
131052, 131053, 131056, 132000, 132001, 132012, 133010 (channel disconnected), 80008`.

### 3.3 The Public API v1 on `origin/main` (optional companion, global key)

Everything from revision 1 **plus**: `GET /conversations`, `GET /conversations/{id}`, `GET /conversations/{id}/messages` (`conversations:read`),
`/templates*` (a *workspace library* of templates, separate from App templates; `templates:read|write`), `GET /apps`, `GET /apps/{id}`
(`apps:read`; fields `id,name,channel_account_id,channel_type,status,app_id,phone_number_id,waba_id` — **no secrets/tokens**),
stats, audit logs, API request logs, members, broadcasts (read + pause/cancel). Webhooks remain Svix-signed and are **not** needed for the Graph flow.
Use for: platform auto-detection (`GET /apps` → `channel_type`), health (`GET /channel-accounts`, `send-budget` = cold-contact budget), back-fill/reconciliation
(`conversations`, `messages`), opt-out/opt-in sync (`/contacts/{id}/identities/{id}/opt-out|opt-in`).

### 3.4 Enterprise `whatsapp` → Graph call inventory (every outbound HTTP call the reference module makes)

| Enterprise call (`tools/whatsapp_api.py`) | unimsg | Notes for us |
|---|---|---|
| `GET /{waba}/message_templates?fields=name,components,language,status,category,id,quality_score&limit=200` + follow `paging.next` (bearer) | ✔ | `paging.next` is built from `GRAPH_PUBLIC_URL` (must be the Graph host URL, [VERIFY] in P0); `quality_score.score` always `UNKNOWN` (enterprise maps `unknown`→`none`) |
| `GET /{template_id}?fields=…` | ✔ | |
| `POST /{app_uid}/uploads` + `POST /{session}` (template media-header sample) | **✘ absent** | Use `POST /{phone}/media` and put the returned **media id** into `example.header_handle[0]` — core's validator accepts "a media handle or id" (`internal/watemplate/validate.go`), **[VERIFY]** end to end |
| `POST /{waba}/message_templates` (JSON `name, language, category, components`) | ✔ | returns `{id, status, category}`; status usually `PENDING` then flips by webhook/poller |
| `POST /{template_uid}` (edit) | ✔ | only APPROVED/REJECTED; max 10 edits/24 h |
| `POST /{phone}/messages` types `template, text, document, image, audio, video, reaction` | ✔ (+ `location`, `contacts`, `sticker`, `interactive`, read/typing) | response `{"messaging_product","contacts":[{input,wa_id}],"messages":[{id: wamid…}]}`; reaction response carries the **reacted** wamid (differs from Meta) |
| `POST /{phone}/media` (multipart) | ✔ | same limits as Meta |
| `GET /{media_id}` then `GET url` (bearer) | ✔ | URL valid 5 min; fetch immediately |
| `GET /{waba}/phone_numbers` (connection test, step 1) | ✔ | |
| `POST /{app_uid}/uploads` (connection test, step 2) | **✘** | replace by `GET /{phone}?fields=verified_name,display_phone_number,quality_rating,status,messaging_limit_tier` and `GET /{waba}/subscribed_apps` |
| inbound `POST /whatsapp/webhook/` (HMAC with App secret, `entry[].id`=WABA, `value.metadata.phone_number_id`) | ✔ same shapes | one change per POST |
| `GET /whatsapp/webhook/` hub verification | ✔ | handshake is triggered by `POST /{waba}/subscribed_apps` |
| template webhooks `message_template_status_update` (`event`, `reason`/`other_info.description`), `…_quality_update`, `template_category_update` | status + category ✔, quality emitted? **[VERIFY]** | |

### 3.5 Channel matrix (what "all channels" means) — unchanged facts, plus Graph implications

Enabled per environment (`ENABLED_CHANNELS`); `.io`: baileys, telego, livechat; `.ir`: balgo, rubigo, eitago, baileys, telego, livechat (WhatsApp/Telegram via `adapter-bridge`);
`igdm` is seeded **disabled** until its Meta app is approved (migration `000159_add_igdm_channel`); `instagram-instago` deprecated; SMS only a DRAFT plan (`docs/plans/0043-sms-channel.md`) → out of scope but the module must tolerate new `channel_type`s.
Seed capabilities (migrations `000001/000008/000009/000159`; live values come from each adapter's `service.ready` — **[VERIFY]**).

| Odoo platform key | `channel_type` / `channel_id` | Adapter | `to` rule on the Graph host (`recipient()` in `internal/wacompat/send.go`) | Text max | File max | Interactive | Reactions send | Window default |
|---|---|---|---|---|---|---|---|---|
| `whatsapp` | `whatsapp` / `baileys` | `whatsapp-baileys` (Bun/TS, QR/pairing) | phone, normalised (Persian digits ok, **no country guessing**: `0912…` refused) | 65 536 | 64 MB | buttons/list/cta via relay | ✔ | **enforce** |
| `telegram` | `telegram` / `telego` | `telegram-telego` (gotd user session) | `ValidateChannelIdentifier` → **phone** format (`ChannelIdentifierType(telegram)=phone`) | 4 096 | 2 GB | ✘ | ✔ | off |
| `bale` | `bale` / `balgo` | `bale-balgo` | **phone** format | 4 096 | 1 GB | ✘ | ✔ | off |
| `rubika` | `rubika` / `rubigo` | `rubika-rubigo` | **phone** format | 4 200 | 1 GB | ✘ | ✔ | off |
| `eitaa` | `eitaa` / `eitago` | `eitaa-eitago` | username rule (non-empty) **[VERIFY]** | 4 096 | ~2 GB | ✘ | ✘ (seed `send_reaction:false`) | off |
| `instagram` | `instagram` / `igdm` | `instagram-dm` (not checked out) | username rule | 1 000 | 25 MB | ✘ | ✔ | off |
| `webchat` | `webchat` / `livechat` | `livechat-gateway` + widget | username rule | 4 000 | 10 MB | ✘ | ✘ | off |

Graph implications per channel: media/limits above are **Meta's** at upload time (5/16/100 MB) and the channel's at send time (`131053`); `interactive list` is a text menu unless
`NATIVE_INTERACTIVE`; template buttons become interactive buttons only where `channel_message_types` enables `interactive_buttons|cta_url|cta_call`, else text lines;
unsupported types answer `131051`; text formatting is `none` on every seeded channel (WhatsApp `*bold*` markup is **not** rendered); each account has a **cold-contact daily budget**
(`131048`, or queued when `on_limit=queue`) and an anti-ban ramp; opted-out recipients are refused (`131050`) for all message types.

---

## 4. Gap analysis: enterprise WhatsApp feature → unimsg Graph API

| Enterprise feature | Graph API | Verdict / plan |
|---|---|---|
| Send text / media (id upload) / location / contact / reaction | ✔ | parity, P1 |
| Send template (named, components, header media, body vars, URL button var) | ✔ rendered per channel | parity; Odoo previews the channel-specific degradation |
| Template create/submit/sync/edit/delete | ✔ (rules review, async) | parity; no `/uploads` → media id as `header_handle` (§3.4) |
| Template status/quality/category webhooks | status ✔, category ✔, quality [VERIFY] | parity |
| Delivery states sent/delivered/read/failed | ✔ via `statuses[]` (only for this App's own sends) | parity |
| Inbound text, media, location, contacts, reaction, `unsupported` | ✔ | parity (+ interactive replies, below) |
| Inbound `button` (template quick reply) | arrives as `interactive.button_reply` / `list_reply` | handle both (enterprise only handles `button`) |
| Reply threading (`context.id`) | ✔ both directions | parity |
| 24 h window | enforced per App (`131047`) only if `service_window=enforce` | mirror policy on the Odoo account; map `131047` |
| Opt-out ("STOP") → blacklist | core refuses sends (`131050`); no Graph opt-out API | keep enterprise's inbound-STOP → `phone.blacklist`; optional push via Public API `opt-out` |
| Mark as read / typing | ✔ (`status:"read"`) | **new vs enterprise** (enterprise never sends read receipts); do it when an agent opens the thread |
| Connection test | partly (no `/uploads`) | §3.4 |
| Account health | derived phone node + `account_update` / `phone_number_quality_update` webhooks | replaces nothing in enterprise; new nicety |
| Webhook handshake | ✔ | parity |
| Business profile | ✔ | not in enterprise; optional |
| Conversation back-fill / history | Public API v1 `conversations` (companion) | optional P5 |
| Echo of agent messages typed in the unimsg inbox | ✘ not emitted to Apps | accepted limitation; optional back-fill via `GET /messages` |
| Groups | ✘ | out of scope |
| BSUID / `whatsapp_identifiers` | ✘ (`recipient` → `100`) | not needed; our identity model is generic |
| Flows, catalogs, payments, calling | ✘ | not used by enterprise `whatsapp` either |

---

## 5. Architecture decisions

### 5.1 D1 — transport: **Graph API (decided)**

| Option | Verdict |
|---|---|
| **A. Graph API, one App per channel account (chosen)** | Wire-compatible with the reference module; complete (messages, media, templates, callbacks, read/typing, reactions); signed delivery with 7-day retry; no Svix dependency; per-App window/limit policies |
| B. Public API v1 + Svix | Only as the optional companion (§3.3): no App-scoped templates (only a workspace library), media by `media_url` only (core's fetch policy, `docs/plans/0056-media-url-any-public-host.md` draft), no mark-as-read, event type absent from the Svix body |
| C. Reuse enterprise `whatsapp` and change its base URL | Rejected as the product (licence, WhatsApp-only data model, no platform concept) but **used in P0 as a throw-away smoke test** to learn what the API really does |

`UnimsgApi` keeps a narrow interface so a different transport could be slotted in, but we do not build one.

### 5.2 D2 — one Discuss channel type, platform as a field
`discuss.channel.channel_type = 'unimsg'` plus `unimsg_platform` (related to the account) for icon/labels/filters; one sidebar category "Unimsg".

### 5.3 D3 — module boundary
`unimsg` **does not depend on** `whatsapp`; coexists with it and with `op_whatsapp` (§6.7). Depends `mail`, `phone_validation`, `base_setup`. Python dep `phonenumbers` (already Odoo's). No new pip packages (`requests` already used). Webhook HMAC is 6 lines of stdlib.

### 5.4 D4 — templates live in unimsg, Odoo is the editor (as with Meta)
`unimsg.template` mirrors `whatsapp.template` (submit, sync, status, category, quality), because unimsg exposes the same `message_templates` API. Differences handled in Odoo: (a) status `PENDING→APPROVED` is **minutes, rules-based** — poll after submit in addition to the webhook; (b) `quality` stays `none`; (c) per-platform preview shows what the channel will actually receive (text + button lines vs interactive buttons); (d) template limits surfaced (250 / 100 per h / 10 edits per 24 h); (e) media-header handle via media id.

### 5.5 D5 — inbound is queued, not processed inline
Controller verifies HMAC, writes `unimsg.webhook.event` (unique `(account, entry key)` — unimsg gives no event id, so key = SHA-256 of the raw body, **and** `messages[].id`/`statuses[].id+status` for semantic dedupe) and returns `200` quickly; a cron (`_trigger()`ed) processes it. unimsg retries for 7 days on non-200, so we must never fail slow work inline, and must dedupe.

### 5.6 D6 — platform is configured, optionally auto-detected
`unimsg.account.platform` (selection). On "Test connection", if an optional Public API key is present we call `GET /apps` and set it from `channel_type`; otherwise the admin picks it. Capabilities come from a static table (§3.5) until unimsg exposes them (request U5).

---

## 6. Module family and data model

### 6.1 Repo layout (`src/unimsg`, like `op_sms`)

```
unimsg/                          # repo root, branch 18.0
├── CONTRIBUTING.md  COPYRIGHT  LICENSE  README.md  CHANGELOG.md(generated, never edit)
├── .pre-commit-config.yaml  .gitignore
├── plan.md                      # this file (remove at P6)
├── unimsg/                      # base module  (≙ whatsapp + whatsapp_identifiers)
├── unimsg_whatsapp_compat/      # auto_install when unimsg + enterprise whatsapp are both installed (§6.7)
├── unimsg_sale/ unimsg_account/ unimsg_payment/ unimsg_delivery/ unimsg_website_sale/
├── unimsg_hr_referral/ unimsg_event/ unimsg_pos/
├── unimsg_marketing_automation/
└── test_unimsg/
```
Each module: `__manifest__.py` `18.0.1.0.0`, own `CHANGELOG.md`, `i18n/unimsg.pot` + `fa.po`, `static/description/icon.png`.

### 6.2 `unimsg/__manifest__.py` (sketch)

```python
{
    "name": "Unimsg Messaging",
    "category": "Marketing/Unimsg",
    "summary": "One inbox for WhatsApp, Telegram, Instagram, Bale, Rubika, Eitaa and live chat",
    "version": "18.0.1.0.0",
    "depends": ["mail", "phone_validation", "base_setup"],
    "external_dependencies": {"python": ["phonenumbers"]},
    "data": [
        "security/res_groups.xml", "security/ir.model.access.csv", "security/ir_rules.xml",
        "data/ir_module_category_data.xml", "data/ir_cron_data.xml", "data/ir_actions_server_data.xml",
        "data/unimsg_platform_data.xml", "data/unimsg_templates_preview.xml",
        "wizard/unimsg_preview_views.xml", "wizard/unimsg_composer_views.xml",
        "views/unimsg_account_views.xml", "views/unimsg_message_views.xml", "views/unimsg_template_views.xml",
        "views/unimsg_template_button_views.xml", "views/unimsg_template_variable_views.xml",
        "views/unimsg_webhook_event_views.xml", "views/discuss_channel_views.xml",
        "views/ir_actions_server_views.xml", "views/res_partner_views.xml",
        "views/res_config_settings_views.xml", "views/unimsg_menus.xml",
    ],
    "demo": ["data/unimsg_demo.xml"],
    "assets": { ... same bundles as whatsapp, prefixed unimsg/ ... },
    "license": "AGPL-3", "application": True, "installable": True,
}
```

### 6.3 Models (all new, `unimsg_` prefix)

**`unimsg.account`** (≙ `whatsapp.account`; `_inherit mail.thread`) — **one record = one unimsg App = one channel account**

| Field | Notes |
|---|---|
| `name`, `active`, `allowed_company_ids`, `notify_user_ids` (required, internal) | as enterprise |
| `platform` | `whatsapp telegram instagram bale rubika eitaa webchat other`; default `whatsapp`; drives icon, capabilities, window default, recipient kind |
| `graph_base_url` | e.g. `https://graph.unimsg.ir` (`/v27.0` optional); https only, validated; system param `unimsg.allowed_hosts` optional allow-list |
| `app_uid` (App ID), `app_secret` + `app_secret_previous` (admin group), `account_uid` (WABA ID), `phone_uid` (Phone Number ID), `token` (admin group) | **required**, exactly enterprise's fields; copied from the App page in unimsg |
| `webhook_verify_token` (generated 8 chars, admin group, immutable after create like enterprise), `callback_url` (computed `<odoo base>/unimsg/webhook`), `webhook_state` (`unknown|verified|error`), `last_webhook_at`, `subscribed_fields` | |
| `window_policy` (`off|warn|enforce`), `window_hours` (24) | mirror of the App's `service_window` (default `enforce` for whatsapp, `off` otherwise); core is the real enforcer (`131047`) |
| `display_identifier`, `connection_state`, `quality_rating`, `messaging_limit_tier`, `last_health_at`, `connection_error` | from `GET /{phone}?fields=…` |
| `templates_count`, `message_count` | |
| optional companion: `public_api_base_url`, `public_api_key` (admin group), `unimsg_app_uuid`, `unimsg_channel_account_uuid` | for §3.3 features; empty = feature hidden |
| SQL | `UNIQUE(phone_uid, graph_base_url)`; `UNIQUE(webhook_verify_token)` |

Buttons: **Test connection**, **Register webhook** (`POST /{waba}/subscribed_apps` with `override_callback_uri`, `verify_token`, all six fields; commit the account first because the handshake `GET` arrives in another transaction), **Sync templates**, **Refresh health**, **Open templates / messages / conversations**.

**`unimsg.message`** (≙ `whatsapp.message`; same state machine `outgoing, sent, delivered, read, replied, received, error, bounced, cancel`; `failure_type` extended with `blacklisted`, `outdated_channel`, `rate_limited`, `channel_restricted`, `unsupported_type`, `media`)

`mobile_number` → **`recipient`** (raw as typed/received), `recipient_formatted` (phone platforms: enterprise's WhatsApp number format; otherwise the identifier stripped), `msg_uid` (wamid, unique), `wa_account` → `account_id`, `template_id`, `free_text_json`, `mail_message_id`, `parent_id`, `message_type`, plus **`degraded`** (Boolean from `X-Unimsg-Degraded`), `degraded_note`, `error_code` (int), `error_details` (unimsg's frozen code, e.g. `recipient_unreachable`), `retry_after`, `idempotency_key`. All behaviours of §2.1 are kept (`create` STOP/opt-out, GC 15 d, `_send_cron` 500 + `_trigger`, `_send_message`, `_handle_error`, `_resend_failed`, `_process_statuses`, `_update_message_fetched_seen`).

**`unimsg.contact.identity`** (replaces `whatsapp_identifiers`): `account_id`, `partner_id`, `identifier` (as seen in `from`/`wa_id`), `identifier_kind` (`phone|user_id|username|other`, inferred), `display_name`, `last_inbound_at`, `opted_out`. `UNIQUE(account_id, identifier)`. Needed because Telegram/Bale/Rubika/Instagram/webchat senders have no phone.

**`unimsg.template`, `.template.variable`, `.template.button`** — same fields and constraints as the enterprise trio (header none/text/image/video/document/location; body ≤1024 with `{{n}}`; footer ≤60; ≤10 buttons, ≤2 URL, ≤1 call; ≤10 free-text vars; location header needs 4 variables), plus `platform` (derived from account), `degradation_preview`, `submitted_at`, `review_note` (from `reason`/`rejected_reason`). `status` set is Meta's (`draft, pending, approved, in_appeal, paused, disabled, rejected, pending_deletion, deleted, limit_exceeded`) — unimsg produces `PENDING, APPROVED, REJECTED, IN_APPEAL, PAUSED, DISABLED, REINSTATED, DELETED, LIMIT_EXCEEDED`. Language list = unimsg-accepted codes **[VERIFY]**.

**`unimsg.webhook.event`** — raw inbox (§5.5): `account_id`, `body_hash` (unique per account), `field`, `payload` (Json), `state` (`new|done|error|skipped`), `error`, `received_at`; GC 7 days; admin-only.

**`unimsg.platform`** (data) — static capability table from §3.5: `key, name, icon, recipient_kind (phone|username|mixed), max_text, max_file, interactive, reactions, window_default`.

**Transient**: `unimsg.composer` (≙ `whatsapp.composer`; same fixed free-text fields as the reference (parity rule); `phone` kept, labelled per platform), `unimsg.preview`.

**Inherited**: `discuss.channel`, `discuss.channel.member`, `mail.message`, `mail.thread`, `res.partner`, `res.users.settings`, `res.config.settings`, `ir.actions.server`, `base` helpers.

### 6.4 Identity & partner resolution (replaces `whatsapp_identifiers` and `_find_or_create_from_number`)
Inbound `(account, from, wa_id, profile.name)`:
1. `unimsg.contact.identity(account, identifier)` → partner.
2. `identifier_kind == phone` (platform whatsapp, or digits that parse as E.164 on telegram/bale/rubika): enterprise's logic — `_search_on_phone_mobile` (ported raw SQL tolerant of `+`/`00`/spaces/national fallback; **not** `mail.thread.phone`'s `phone_sanitized`), else create partner (`partner_from_unimsg=True` context, country from phone code when unique).
3. Else create a partner named `profile.name or identifier` with no phone; the identity row is the only link.
4. Upsert identity; update `last_inbound_at`.
Persian/Arabic-Indic digits are normalised first (core does the same on send).

### 6.5 Discuss integration (`discuss.channel`)
New selection value `('unimsg', 'Unimsg Conversation')`; fields `unimsg_account_id`, `unimsg_identity_id`, `unimsg_partner_id`, `unimsg_identifier`, `unimsg_platform` (related), `last_unimsg_mail_message_id`, `unimsg_channel_valid_until`, `unimsg_channel_active`.
Behaviour copied from `discuss_channel.py`: `group_public_id` default `base.group_user`; `_get_notify_valid_parameters` adds `unimsg_inbound_msg_uid`; `_notify_thread` creates the inbound `unimsg.message` before notifying; `message_post` override creates the outbound `unimsg.message` and sends (split audio from text; one attachment per message — enterprise's WhatsApp rule, kept because the Graph payload carries one media object); `_get_unimsg_channel_from_identity` (find by `(account, identifier)`, responsible partners from the related document via `_unimsg_get_responsible`, create + "Related <model>" note + reciprocal chatter note with `.o_unimsg_channel_redirect`); `unimsg_channel_join_and_pin`; `_action_unfollow` and `/leave` guards; `_to_store` adds validity/partner; `_types_allowing_seen_infos`.
The window: `valid_until = last inbound + window_hours` **only when `window_policy != off`**; with `off` the composer is never disabled (default for every non-WhatsApp platform).

### 6.6 Security
Group `group_unimsg_admin` (category `base.module_category_marketing_unimsg`); matrix = enterprise with renames, plus:
- `unimsg.account`: internal users read without `app_secret`/`token`/`public_api_key` (field `groups=`); write admin; company rule.
- `unimsg.webhook.event`, `unimsg.contact.identity`: admin / partner-access.
- Webhook controller: `auth='public'`, `csrf=False`; **HMAC before any state change**; `consteq`; body cap 1 MiB (`MAX`); generic `403`/`200` bodies; rate-limit unknown accounts by identical responses; never log payloads (they contain customer text).
- Secrets never in chatter/logs; client uses `Authorization: Bearer` only (never the `?access_token=` form, which could land in proxy logs).
- Safe-field gate for template variables identical to enterprise (`_get_unimsg_safe_fields`).
- Neutralisation SQL: `token='dummy_token'`, blank `public_api_key`, `webhook_state='unknown'`, deactivate crons.

### 6.7 Coexistence with `whatsapp` / `op_whatsapp`
Standalone is decided (D3): `unimsg` and every `unimsg_*` bridge depend only on core/app modules, never on `whatsapp*`. `unimsg_whatsapp_compat` is an optional `auto_install` shim, not a dependency of anything.
`whatsapp` redefines `discuss.channel` SQL constraint `group_public_id_check` with a fixed list (`channel`, `whatsapp`) while core allows only `channel`; two modules defining the same-named constraint means (expected, **[VERIFY]** §14) the last-loaded definition wins and the other module's channel type fails the CHECK. We redefine it once in `unimsg_whatsapp_compat` (`auto_install`, `depends: ['unimsg','whatsapp']`) for `('channel','whatsapp','unimsg')`; base `unimsg` carries its own variant for the standalone case. All other names (`message_type`, server-action state, groups, bus events, CSS `o_unimsg_*`, cron/settings ids, routes `/unimsg/*`) are `unimsg`-prefixed; `res.partner._search_on_phone_mobile` is never overridden (new method added instead).

---

## 7. Flows

### 7.1 Account onboarding (per channel account)
1. In unimsg: connect the channel (QR/phone code/OAuth/snippet), then **Settings → Apps → New App** (owner/admin): pick the channel account, grant both permissions
   (`whatsapp_business_messaging`, `whatsapp_business_management`), choose `service_window` (enforce|off) and `on_limit` (reject|queue). Copy **App ID, App Secret, WABA ID,
   Phone Number ID, Access Token** (shown once; regenerate replaces). `GRAPH_PUBLIC_URL` and `APP_SECRET_ENC_KEY` must be configured on the unimsg deployment (media and
   `paging.next` need the former; App secrets return `503 apps_unavailable` without the latter).
2. In Odoo: *Unimsg → Configuration → Accounts → New*: platform, Graph base URL, the five values. Save (verify token is generated and committed).
3. **Test connection**: `GET /{waba}/phone_numbers` (must contain `phone_uid`), `GET /{phone}?fields=verified_name,display_phone_number,quality_rating,status,messaging_limit_tier`.
4. **Register webhook**: `POST /{waba}/subscribed_apps {override_callback_uri: <odoo>/unimsg/webhook, verify_token, subscribed_fields:[messages, message_template_status_update, template_category_update, message_template_quality_update, account_update, phone_number_quality_update]}` →
   unimsg `GET`s our URL with `hub.mode=subscribe&hub.challenge=…&hub.verify_token=…` and only stores the callback if we answer 200 with the challenge. Odoo must therefore be **publicly reachable over HTTPS**
   (core refuses http, loopback/private/CGNAT ranges, and never follows redirects).
5. **Sync templates** (§7.7). Optional: paste a Public-API global key (`apps:read`, `channel_accounts:read`, `conversations:read`, `messages:read`, `contacts:write`) to auto-detect platform and enable §7.8.

### 7.2 Webhook endpoint (`/unimsg/webhook`)
```
GET  : hub.mode == subscribe and a unimsg.account has webhook_verify_token == hub.verify_token  → 200 body=hub.challenge ; else 403
POST : raw = request.httprequest.get_data()              # exact bytes
       sig = header X-Hub-Signature-256  ("sha256=" + 64 hex)   → reject otherwise
       data = json.loads(raw)  ;  entry = data["entry"][0]  ;  waba = entry["id"] ;  phone_id = change.value.metadata.phone_number_id
       account = sudo search (account_uid == waba and phone_uid == phone_id)      # may also match by waba only for template/account fields
       expected = hmac_sha256(account.app_secret, raw).hexdigest() ; accept iff consteq
       store unimsg.webhook.event(account, body_hash UNIQUE, field, payload) ; ir.cron._trigger() ; return 200 {}
```
Secret rotation: each delivery is signed with the secret **active at attempt time** (`docs/design/apps-and-keys.md`, callbacks), and a retry queued before the rotation is re-signed with the new one; the 24 h `AppSecretRetiredGrace` in `internal/domain/app.go` only covers `appsecret_proof`, which Graph does not support. So the admin must paste the new secret into Odoo right after regenerating it; to make that gap harmless `unimsg.account` keeps an optional `app_secret_previous` and tries `app_secret` then `app_secret_previous` (cleared by a cron after 48 h). Each POST carries one change, so no loop is needed (still tolerate several).

### 7.3 Event processing (cron `_process_webhook_events`, per `field`)

| `field` | Action |
|---|---|
| `messages` with `value.statuses[]` | `_process_statuses` (enterprise logic): `sent|delivered|read|failed` → state; `delivered`→`fetched_message_id`, `read`→`seen_message_id` + bus `discuss.channel.member/fetched|seen`; `failed` → map `errors[0]` (§7.6); never move a state backwards |
| `messages` with `value.messages[]` | `_process_messages` below |
| `message_template_status_update` | `template.status = event.lower()`; on `REJECTED` post `reason`/`other_info.description` in the template chatter (enterprise behaviour) |
| `template_category_update` | `template_type = new_category.lower()` |
| `message_template_quality_update` | `quality = new_quality_score` (`unknown`→`none`) — **[VERIFY]** it is ever emitted |
| `account_update`, `phone_number_quality_update` | refresh `connection_state` / `quality_rating`; post to account chatter; bus-notify admins on disconnect/restriction |
| anything else | `skipped` + warning |

`_process_messages` (port of the enterprise method, per `messages[]`): resolve channel via `context.id` (parent wamid → same channel) or identity (§6.4); then by `type`:

| `type` | Discuss body / action |
|---|---|
| `text` | `plaintext2html(text.body)` |
| `image video audio document sticker` | `GET /{media.id}` → `url` → `GET url` with bearer (**immediately**, URL lives 5 min) → `ir.attachment`; caption → body; `voice` flag preserved; failure ≠ lost message: post text + "attachment unavailable" and queue a retry (id valid 7 d) |
| `location` | maps link + name/address (enterprise markup) |
| `contacts` | name + phones |
| `reaction` | `_post_unimsg_reaction` on the target (`reaction.message_id` = wamid) |
| `interactive` (`button_reply` / `list_reply`) | body = `title`, keep `id` in metadata (enterprise lacks this — its `button` handler only covers template quick replies) |
| `unsupported` (+ `errors[]` 131051) | visible placeholder "unsupported message type" |
| other | `skipped` + warning (core's own payload builder emits `unsupported` for anything it cannot render) |

Then `channel.message_post(unimsg_inbound_msg_uid=messages[].id, message_type='unimsg_message', …)`, update `last_unimsg_mail_message_id`, send **read receipt** (§7.5) if the thread is open.

### 7.4 Outbound (`unimsg.message._send_message`)
Port of the enterprise method; per message: guard `state=='outgoing'` → recipient valid (§7.9) → opt-out/blacklist check → window policy (`enforce` and expired and not a template → `outdated_channel`) → build payload:
- text → `{"type":"text","text":{"body":…,"preview_url":true}}` (plain text; **strip WhatsApp markup for non-WhatsApp platforms** because formatting is `none`);
- attachment → `POST /{phone}/media` (multipart; mimetype ∩ Graph limits; platform limit) then `{"type":image|video|audio|document, <type>:{"id":…,"caption":…}}`; unsupported mimetype → `WhatsAppError`-style failure before any call;
- template → `{"type":"template","template":{name, language:{code}, components:[header|body|button …]}}` built exactly like `_get_send_template_vals` (body parameters positional `{{n}}` order, URL-button suffix, header text/media/location);
- interactive (reply buttons ≤3, list, cta_url) only where the platform table says so; otherwise text;
- reply → `context.message_id` = parent `msg_uid`;
- headers `Authorization: Bearer`, `Idempotency-Key: <idempotency_key>` (optional on unimsg but honoured when configured; without it identical sends within 10 s collapse to the same wamid — harmless);
- `biz_opaque_callback_data` = `unimsg.message` id (echoed in status callbacks; lets us match statuses without relying on wamid only).
Response → `msg_uid = messages[0].id`; `X-Unimsg-Degraded` → `degraded=True`, `degraded_note`; state `sent` (the first status callback follows). Send cron every 15 min (not hourly) because `on_limit=queue` and `Retry-After` are normal; `_trigger()` on create.

### 7.5 Read receipts / typing (new vs enterprise)
When an agent opens the thread: `POST /{phone}/messages {"messaging_product":"whatsapp","status":"read","message_id":<last inbound wamid>}` (+ `typing_indicator:{"type":"text"}` while composing, optional). Answer `{"success":true}`; a no-op on channels whose adapter ignores `mark_read`. Foreign/outbound wamid → `100`.

### 7.6 Error mapping (Graph codes, from `internal/wacompat/errors.go` + the matrix)

| Code / signal | `failure_type` | `state` | Retry |
|---|---|---|---|
| `190`, `10` | `account` | error; mark account `connection_state=error`, notify admins | no |
| `131031` (blocked workspace / restricted channel / paused or disabled App) | `account` | error | after admin action |
| `133010` (channel not connected) | `account` | error (recoverable) | yes |
| `131016`, network, 5xx | `network` / `whatsapp_recoverable` | outgoing ≤3 tries | yes |
| `130429`, `131048`, `131056` (+ `Retry-After`) | `rate_limited` | outgoing + `retry_after` | yes |
| `131047` | `outdated_channel` | cancel | no |
| `131050` | `blacklisted` (also write `phone.blacklist` / identity `opted_out`) | error | no |
| `131026` (`error_data.details` = unimsg frozen code, e.g. `recipient_unreachable`) | `phone_invalid` or bounced | **bounced** | no |
| `131051` | `unsupported_type` | error | no |
| `131052`, `131053` | `media` | error | after fix |
| `131008`, `131009`, `100` | `phone_invalid` / `unknown` | error | no |
| `132000`, `132001`, `132012` | `template` | error | after template fix |
| `131021` (to = own number) | `phone_invalid` | error | no |
| `131000` | `unknown` | error | manual |
Enterprise's `retryable_codes.py` / `bounced_codes.py` sets are reused and extended with the unimsg codes above. For a **webhook** `failed` status unimsg always emits `131026` and puts the real reason in `errors[0].error_data.details` — parse that string (`message_failed` reasons in core: `expired`, `cold_cap_reached`, `channel_restricted`, `recipient_unreachable`, `channel_unavailable`, `media_blocked`).

### 7.7 Templates
Create/edit in Odoo → `POST /{waba}/message_templates` (name lowercase `[a-z0-9_]`, `language`, `category`, `components`); media header: upload sample via `/{phone}/media`, send the id as `example.header_handle[0]` **[VERIFY]**. Result `PENDING` → review is automatic and usually seconds-to-a-day; Odoo polls `GET /{template_id}` for pending ones (cron, 5 min) **and** accepts `message_template_status_update`. Appeal = re-submit with a sample. Sync = enterprise `button_sync_whatsapp_account_templates` unchanged (limit 200, follow `paging.next`). Rendering for the customer is done by core per channel; Odoo's preview shows both the WhatsApp look and the **degraded text** for non-WhatsApp platforms.

### 7.8 Optional Public-API companion (needs the global key on the account)
- `GET /apps` → set `platform`, `unimsg_app_uuid`, `unimsg_channel_account_uuid`.
- `GET /channel-accounts/{id}` + `/send-budget` → show cold-contact budget and restriction banner on the account form and in the composer.
- **Back-fill** (button + nightly cron): `GET /conversations?channel_account_id=…` → `GET /conversations/{id}/messages` for messages missed while Odoo was unreachable beyond the 7-day retry window, or sent by agents inside unimsg — imported as `note`-style messages ("sent from unimsg inbox"), never re-sent.
- Opt-out/opt-in push: `POST /contacts/{id}/identities/{id}/opt-out|opt-in` when Odoo's STOP detection or a manual blacklist change happens.

### 7.9 Recipient resolution (platform-aware) — see risk R1
`phone` platforms: normalise with enterprise `wa_phone_format` (WhatsApp format, **core does no country guessing**). Telegram/Bale/Rubika: if the partner has a phone → send to the E.164 phone; if the only known identity is a `user_id` (inbound-created) → **send `to=<user_id>` and handle `131009/100`** — whether core accepts this is the top P0 check. Instagram/webchat/Eitaa: `to=<identifier>`. A UUID-shaped `to` is refused by design.

---

## 8. UX behaviour

### 8.1 Menus (Unimsg app, group-gated like WhatsApp)
Unimsg → Conversations (list of `discuss.channel` type unimsg, `js_class="unimsg.discuss_channel_list"`), Messages, Templates; Configuration → Accounts, Webhook events (debug).

### 8.2 Entry points (parity)
Chatter "Send Unimsg" button, phone-field button (`enable_unimsg` option), server action "Send Unimsg message", bulk Action menu (`button_create_action`), partner smart button, composer wizard. **Account selection:** a template belongs to one account (as in enterprise), so choosing a template chooses the platform; the composer also lets the user pick among the accounts the template/model allows.

### 8.3 Rich message mapping
Template buttons are sent as Graph template components; core degrades them: ≤3 quick replies → `interactive_buttons`, one URL → `cta_url`, one phone → `cta_call`, else text lines (`degraded=True`). Free-form interactive from Odoo is limited to `button`, `list` (text menu unless native), `cta_url`; other subtypes answer `131051`.

### 8.4 Window policy
Per account. `enforce` (default for whatsapp): composer disabled after `window_hours` since last inbound with the enterprise message; templates reopen. `warn`: banner only. `off` (default elsewhere): never disabled. Core is authoritative (`131047` when `service_window=enforce`), so Odoo's policy must be kept equal to the App's (`GET /apps` does not return it — **[VERIFY]**, request U7).

### 8.5 Frontend work list (Odoo 18, `static/src`)
Port every file in §2.2 with `whatsapp→unimsg` and: per-platform thread icon (`fa-whatsapp`, `fa-telegram`, `fa-instagram`; inline SVG for Bale, Rubika, Eitaa; `fa-comments` webchat); composer rules read the platform's capabilities (attachments count, window); message bubble status classes incl. `degraded`; sidebar category id `unimsg` with `serverStateKey: "is_discuss_sidebar_category_unimsg_open"`; `store_service_patch` posts `message_type: "unimsg_message"`; RTL per message (`dir=auto`) and Persian digits (skill `rtl-i18n`); `*.dark.scss`; Hoot tests + mock models copied from `static/tests/mock_server/mock_models/*`.

### 8.6 Opt-out/opt-in
Inbound STOP-like words (configurable list; default `stop, unsubscribe, لغو, توقف` — D10) → `phone.blacklist` (+ identity `opted_out`, + Public-API push when available). Core also refuses (`131050`) so both sides agree.

---

## 9. Phases, deliverables, acceptance

| Phase | Scope | Exit criteria |
|---|---|---|
| **P0 Live contract probe (2–4 d)** | A real App on a dev workspace per environment (`.ir`, `.io`). (1) Throw-away smoke test: run the **unmodified enterprise `whatsapp` module** in a scratch DB with `DEFAULT_ENDPOINT` pointed at the Graph host (monkey-patch in a scratch addon, not committed) — see what breaks (`/uploads` expected). (2) Script (outside the module) that sends text/image/template to each connected channel, registers the callback on a tunnel, and records real bodies (text, image, voice, reaction, interactive reply, statuses incl. `failed`, template events, account updates) into `tests/fixtures/`. (3) Answer every **[VERIFY]** in §14, esp. **R1** (`to` = user_id on Telegram/Bale/Rubika) and `GRAPH_PUBLIC_URL`/`paging.next`. (4) Settle D1–D12; file U-requests. | Fixtures captured; §14 answered or ticketed |
| **P1 `unimsg` base at WhatsApp parity** | scaffolding (pre-commit, licence), manifest, `unimsg.account` (+ test/register/sync buttons), `UnimsgApi`, `unimsg.message` (text + media), webhook controller + event inbox + cron, statuses, templates trio + variables + preview + submit/sync + status poll, composer wizard, server action, security, settings, neutralisation, demo, mock gateway + tests mirroring `test_whatsapp_*` | `odoo-bin -i unimsg --test-tags /unimsg` green; for ONE WhatsApp App: send template, receive reply, statuses, media both ways, reaction both ways |
| **P2 Discuss + multi-platform** | `discuss.channel` type, inbound → channel creation with responsible users, `unimsg.contact.identity`, platform table + capabilities, window policy, per-platform icons/limits, read receipts, hoot tests, RTL/dark | Fixtures of all 7 platforms create/reuse the right channel; non-phone identities work; replies to `user_id` identities work **or** the documented fallback is in place |
| **P3 Composer & actions polish** | chatter/phone-field buttons, bulk action, `degraded` surfacing, partner smart button, GC and unpin crons, delivery/health banners | Parity checklist of §2.2 complete |
| **P4 Bridges** | `unimsg_sale/account/payment/delivery/website_sale/hr_referral/event/pos`, `unimsg_marketing_automation` (activity + traces + link-tracker; per-platform template filter), `test_unimsg` | each bridge auto-installs only with its dependency; demo templates validate |
| **P5 Public-API companion (optional)** | §7.8: auto-detect platform, send budget, conversation back-fill, opt-out push | works with a key; invisible without |
| **P6 Hardening & release** | `unimsg_whatsapp_compat`, i18n (`fa.po`), docs, performance (indexes, 10 k msg/day), webhook load test, security review, remove `plan.md` | `pre-commit run --all-files` clean; coverage ≥80 % on models; release job tags `18.0.1.0.0` |

### 9.1 Module test plan (mirror `enterprise/whatsapp/tests`)
Detailed matrix (≈140 reference tests → port/adapt/replace/new, harness design incl. a `FakeGraphServer`, webhook tests becoming two-step because of D5): `spec/60-tests.md`.
`tests/common.py` → `MockUnimsgGateway` context manager patching `UnimsgApi` like `MockOutgoingWhatsApp` (records sent payloads, fake wamids, raises if real HTTP is attempted under `threading.current_thread().testing`). Suites: `test_account` (test/register/sync, secrets hidden from non-admins), `test_webhook` (signature valid/invalid/replay, retired-secret grace, duplicate body, ordering), `test_message` (state machine, retries, bounced, opt-out, degraded flag), `test_discuss_channel`, `test_composer`, `test_template` (variables, safe fields, buttons limits, status flow, degradation preview), `test_security` (port `test_security.py`), `test_identity` (phone / user_id / username / Persian digits), `test_phone_format`, hoot tests. Fixtures from P0 are the contract: a copy of `graph-v1.yaml` is pinned under `tests/fixtures/` and a test validates our request payloads against its `SendRequest`/`TemplateInput` schemas.

---

## 10. Requests for the unimsg side (not done here; dispatch per `AGENTS.md`, `services/core` carries WIP)

Revision-1 requests U1–U4 and U6 are **withdrawn** (event type irrelevant with Graph; media, reactions, read receipts, conversations all exist on `origin/main`). Remaining/new:

| # | Request | Why | Priority |
|---|---|---|---|
| U1 | **Graph `to` must accept the stored identity value of a reply target** on phone-typed channels (telegram, bale, rubika) when the identity is a `user_id` (or accept a contact/identity id) | Replying to inbound-created Telegram/Bale/Rubika contacts (R1) | **blocker if R1 reproduces** |
| U2 | Add `channel_type` (and `service_window`) to `GET /{phone_number_id}` node and/or `value.metadata` of callbacks (plan 0070 §3 promised an additive `channel_type`; absent in `origin/main`) | Auto-detect platform and window policy | medium |
| U3 | Support `POST /{app_id}/uploads` (resumable upload; returns a `h` handle) | Enterprise-identical template media headers and connection test; otherwise our workaround (§3.4) | low |
| U4 | Emit **message echoes** of agent messages typed in the unimsg inbox (optional per-App flag) | Odoo sees the whole conversation | low |
| U5 | Capabilities + limits per channel in `GET /apps` / phone node | Replace our static table | low |
| U6 | Real error code on `failed` statuses (today always `131026` with the frozen code in `details`) | Cleaner failure mapping | low |
| U7 | `service_window`, `on_limit` readable via `GET /apps/{id}` (Public API) | Keep Odoo policy equal to the App | low |
| U8 | Public-API route to create/rotate an App (`apps:write`) | Zero-click onboarding from Odoo | optional |
| U9 | Refresh `docs/design/apps-and-keys.md` header ("Apps (slice 3) not built") | Stale docs misled this investigation | trivial |

---

## 11. Risks

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| **R1** | Telegram/Bale/Rubika inbound identities are `user_id` (adapters stamp `identifier_type: user_id`; `ChannelIdentifierType` maps these channels to *phone* so `ValidateChannelIdentifier` in `wacompat.recipient()` may reject a numeric user id/guid) | Cannot reply to non-phone contacts through Graph | P0 test; fallback A: send to the partner's phone when known; fallback B: use Public API `POST /messages` with the contact UUID from the optional companion (needs `contacts` lookup) ; ask U1 |
| R2 | Unofficial channels (Baileys, user sessions) can be restricted/banned | Outages | surface `quality_rating`/`status`/`account_update`; honour `Retry-After`; cold-contact budget banner; warn on first-contact sends |
| R3 | Public HTTPS Odoo URL required for callbacks | on-prem installs blocked | document; companion back-fill covers gaps; unimsg retries 7 days |
| R4 | Graph hosts only just deployed; first live test unchecked in plan 0070 ("Operator: first live test per environment") | P0 may find defects | smoke-test with enterprise module first; report via U-list |
| R5 | Template review is rules-based/async and Persian/Arabic/English keyword lists can reject legitimate text; edits limited to 10/24 h | UX friction | show review `reason`, appeal flow, local pre-check mirroring documented rules |
| R6 | Payload shapes for `template_category_update`, `message_template_quality_update`, `account_update`, `phone_number_quality_update` are "from memory (verify)" in core | parsing errors | tolerant handlers; unknown → `skipped` |
| R7 | `unimsg` and `whatsapp` constraint clash | install failure | §6.7 compat module; test in P6 |
| R8 | Dedupe window (10 s) collapses identical sends | bulk composer to many records with same text is per-recipient so fine; resend within 10 s returns old wamid | no action; document |
| R9 | Licence contamination | legal | clean-room, reviewed in P6 |
| R10 | Odoo 18 `Store`/bus APIs differ from older notes | JS breaks | port from the *current* `enterprise/whatsapp/static/src` and run hoot tests early |
| R11 | Local unimsg checkout stale | wrong conclusions (happened in rev 1) | always read `origin/main`; pin `graph-v1.yaml` copy in tests |
| R12 | Naively porting enterprise's `BOUNCED_ERROR_CODES` (contains `131026`) marks rate limits / window expiry as *bounced* because unimsg reports every failed status as `131026` | marketing traces cancelled, wrong retry behaviour | `classify(code, details)` + tests (`technical-spec.md` §2 #1) |
| R13 | Enterprise verifies the webhook HMAC with the first account of the WABA (it has a test for several accounts on one WABA); unimsg gives each App its own random WABA id so collisions are unlikely, but the lookup by (WABA, phone id) is free | wrong-secret rejects or cross-account acceptance | resolve account by (WABA, phone id) before HMAC (`technical-spec.md` §2 #3) |
| R14 | Reference defects copied by accident (23 listed) | bugs inherited | `technical-spec.md` §2 is a review checklist |

---

## 12. File-by-file build list for `unimsg/` (P1–P3)

```
unimsg/
├── __init__.py  __manifest__.py  CHANGELOG.md  README.md
├── controllers/{__init__,main}.py            # GET verify + POST webhook (queued)
├── data/{ir_cron_data,ir_module_category_data,ir_actions_server_data,unimsg_platform_data,unimsg_templates_preview,unimsg_demo}.xml  + neutralize.sql
├── models/{unimsg_account,unimsg_message,unimsg_template,unimsg_template_variable,unimsg_template_button,
│            unimsg_contact_identity,unimsg_webhook_event,unimsg_platform,
│            discuss_channel,discuss_channel_member,mail_message,mail_thread,res_partner,res_users_settings,
│            res_config_settings,ir_actions_server,models}.py
├── tools/{unimsg_api,unimsg_exception,identifiers,phone_validation,platform_caps,error_codes,retryable_codes,bounced_codes}.py
├── wizard/{unimsg_composer,unimsg_preview}.py + views
├── security/{res_groups.xml,ir_rules.xml,ir.model.access.csv}
├── views/*.xml
├── static/src/{core,chatter,components,views,scss}/…   (port list §2.2/§8.5)
├── static/tests/…                                      (hoot + mock models)
├── i18n/{unimsg.pot,fa.po}
└── tests/{__init__,common,fixtures/{graph-v1.yaml,*.json},test_*.py}
```
Key signatures (docstring + type hints per CONTRIBUTING):
```python
class UnimsgApi:
    def __init__(self, account: "unimsg.account") -> None: ...
    def get_phone_node(self, fields: str = "") -> dict: ...
    def list_phone_numbers(self) -> list[dict]: ...
    def subscribe_app(self, callback_url: str, verify_token: str, fields: list[str]) -> dict: ...
    def send_message(self, message_type: str, send_vals: dict, *, to: str, reply_to: str = "",
                     idempotency_key: str = "", opaque: str = "") -> SendResult: ...   # SendResult(msg_uid, wa_id, degraded)
    def mark_read(self, msg_uid: str, typing: bool = False) -> None: ...
    def upload_media(self, attachment) -> str: ...
    def get_media(self, media_id: str) -> tuple[bytes, str]: ...                       # GET /{id} then GET url
    def list_templates(self) -> Iterator[dict]: ...                                    # follows paging.next
    def get_template(self, uid: str) -> dict: ...
    def submit_template(self, payload: dict) -> dict: ...
    def edit_template(self, uid: str, payload: dict) -> bool: ...
    def delete_template(self, name: str = "", uid: str = "") -> bool: ...
```

---

## 13. Decisions needed from you

| ID | Question | Default if you say nothing |
|---|---|---|
| D1 | Transport | **Graph API (decided by evidence)**; Public API only as optional companion |
| D2 | One "Unimsg" sidebar category vs one per platform | one |
| D3 | Standalone vs depending on enterprise `whatsapp` | **DECIDED: standalone** — no dependency on `whatsapp*` modules; behaviour, forms and flows replicate them (parity rule, `technical-spec.md` §0.1) |
| D5 | Target environments (`.ir`, `.io`, `.tech`) and is Odoo publicly reachable over HTTPS? | **DECIDED: Odoo is publicly reachable over HTTPS** (Register webhook works as designed). Environment list still defaults to `.ir`; say if `.io` is needed. |
| D6 | Groups | out of scope |
| D7 | Back-fill of agent messages sent in the unimsg inbox (needs the optional global key) | yes, optional (P5) |
| D8 | Follow `CONTRIBUTING.md` conventions of `op_*` repos | yes |
| D9 | Licence of the new repo | **DECIDED: LGPL-3** (was AGPL-3; the Odoo Apps scan refuses AGPL-3 modules that depend on Enterprise modules, and LGPL-3 is the licence it recommends) |
| D10 | Opt-out keywords | `stop, unsubscribe, لغو, توقف` |
| D11 | Over-length text (4 096 on Telegram/Bale/Eitaa, 1 000 on Instagram) | split on paragraph ≤3 parts, else error |
| D12 | Who files U1–U9 with the unimsg maintainers | you route them |
| D13 | One Odoo account per App only, or also a "workspace" grouping model that creates accounts from `GET /apps`? | per-App accounts; grouping deferred to P5 |
| D14–D19 | Reactions per platform; POS receipt image fallback; message GC vs marketing traces; inbound re-opt-in semantics; composer free-text storage; bridge demo templates without an account | defaults in `technical-spec.md` §5 |

---

## 14. Things I could not verify (resolve in P0)

1. **R1**: that `to=<user_id>` is accepted on telegram/bale/rubika sends via Graph (code reading says `ValidateChannelIdentifier` applies the phone rule; the adapters' inbound identities are `user_id`).
2. That a live Graph host answers (plan 0070 lists "first live test per environment" as an unchecked operator item; DNS/edge were checked 2026-12-15).
3. `GRAPH_PUBLIC_URL` value and therefore `paging.next` and media `url` hosts on `.ir`/`.io`.
4. That a media id from `POST /{phone}/media` is accepted as `components[].example.header_handle[0]` on template create, and how `GET /{template}` returns `example.header_handle` (URL vs id).
5. Whether `message_template_quality_update` is ever emitted (matrix says "subscribable, not emitted"); real shapes of the four "from memory" payloads.
6. Inbound payload for non-WhatsApp channels: exact `from`, `contacts[0].wa_id`, `profile.name` (code takes `contact_channel_identities.identifier_value` with a leading `+` trimmed and `channel_display_name`).
7. Live capability values per adapter (seed ≠ runtime) and whether `NATIVE_INTERACTIVE` is on.
8. Template `language` codes accepted by core (Meta's list?) and Persian/Arabic review behaviour.
9. `adapters/instagram-dm` behaviour (submodule not checked out; only core's `internal/channel/igdm` and migration `000159` were read) and whether `igdm` is enabled in production.
10. Exact Odoo 18 hoot/mock APIs for `static/tests` — copy from the current enterprise tests when starting P2.
11. That two modules redefining the same `_sql_constraints` name overwrite each other in Odoo 18 (reasoned from code, not run).
12. Whether `X-Unimsg-Degraded` is exposed through the Envoy Graph vhost (header allow-lists).
13. Which `link` URLs core's public validator accepts for media sends, and which adapters emit `delivered`/`read` statuses (`technical-spec.md` P0-9, P0-11).

Resolved since rev 2.0: template ids are `^[1-9]\d{15}$` (`internal/wacompat/templates_graph.go:33`); Odoo 18's bundled FontAwesome 4.7 has `fa-whatsapp`, `fa-telegram`, `fa-instagram`, `fa-comments`.

---

## 15. Source index (what I read)

Odoo: `enterprise/whatsapp/{__manifest__.py,models/*.py,tools/*.py,controller/main.py,wizard/*.py,security/*,data/*,views/*,static/src/**,static/tests/**,tests/common.py (first 345 lines)}`, all satellites' Python/XML/JS (see `technical-spec.md` §0),
`enterprise/whatsapp_identifiers/models/*`, manifests + models of `whatsapp_{sale,account,payment,delivery,website_sale,hr_referral,event,pos}`, `marketing_automation_whatsapp/models/*`,
`odoo/addons/mail/models/discuss/discuss_channel.py` (constraint), `op_whatsapp/*`, `op_sms/CONTRIBUTING.md`.
unimsg (working tree): `AGENTS.md`, `docs/overview.md`, `docs/message-flow.md`, `docs/guides/{webhooks,migrating-from-meta-cloud-api,whatsapp-compat-support-matrix}.md`, `docs/adr/0011-*.md`,
`docs/design/apps-and-keys.md`, `docs/plans/{0043,0056,0070}-*.md`, `services/core/docs/{adapter-protocol,media-signing}.md`, migrations `000001/000008/000009/000159`, adapter docs.
unimsg (**`origin/main` @ `4417457`, read with `git show`**): `docs/openapi/{graph-v1,public-v1}.yaml`, `internal/wacompat/{router,send,interactive,errors,nodes,auth,media,subscribed,template_send,templates_graph,profile}.go`,
`internal/wacallback/{payload,router,router_account,handler,emitter,store}.go`, `internal/watemplate/{validate,review,render,components}.go`, `internal/domain/{app,api_key}.go`, `internal/channel/igdm/handler.go`.
