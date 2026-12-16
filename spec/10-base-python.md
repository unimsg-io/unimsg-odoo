# 10 — Base module, Python: every file, every function

Reference = `src/enterprise/whatsapp` (read in full 2026-12-16). "Port" = reimplement the behaviour in `unimsg/` (never copy: OEEL-1).
Names follow the map in `technical-spec.md` §1. **Δ** = deliberate difference from the reference; **[VERIFY]** = needs P0 evidence.

Legend for the *Δ* column: `=` identical behaviour · `+` extended · `≠` changed because unimsg differs · `−` dropped · `⚑` reference defect, do not copy.

---

## 10.1 `tools/` (pure Python, no ORM)

### `tools/whatsapp_api.py` → `unimsg/tools/unimsg_api.py` (`class UnimsgApi`)

Constants: `DEFAULT_ENDPOINT = https://graph.facebook.com/v23.0` → **per-account** `account.graph_base_url` (+ optional `/vNN.N` that core ignores). `MAX_RESPONSE_SIZE = 10 MiB` kept.
Transport: `requests.request(..., timeout=(10, 30))` kept; `threading.current_thread().testing` guard (raises `UnimsgError("API requests disabled in testing.")`) kept — the test mock replaces methods, not `requests`.
Auth: `Authorization: Bearer <token>` only. The reference's `oauth` auth type (used for `/uploads` sessions) is dropped; `access_token` never goes in a query string.

| Reference method | Wire call | unimsg port | Δ |
|---|---|---|---|
| `__init__(wa_account_id)` | reads `phone_uid`, `token` (sudo) | same + `base_url`, `account`; `is_shared_account` dropped | − |
| `__api_requests(type, url, auth_type, params, headers, data, files, endpoint_include)` | `requests.request`; `RequestException` → `WhatsAppError(failure_type='network')`; oversize body → network unless ok; JSON with `error` → `WhatsAppError(*_prepare_error_response)`; non-JSON and not ok → network; missing token/phone → `RedirectWarning` to account action | `_request(method, path_or_url, *, params, json_body, data, files, headers, absolute=False)`; same error ladder; adds: https-only check on `graph_base_url`; `Retry-After` parsed into `UnimsgError.retry_after`; `X-Unimsg-Degraded` returned to caller; `error.error_data.details` kept in `UnimsgError.details`; never logs bodies (customer text) | + |
| `_prepare_error_response(response)` | builds `message[ - error_user_title][\n\n error_user_msg]`, `code = error.code or 'odoo'` | same string building; `code` int when numeric; returns `(message, code, details)` | + |
| `_get_all_template(fetch_all)` | `GET /{waba}/message_templates?fields=name,components,language,status,category,id,quality_score&limit=200`, follows `paging.next` (absolute URL) | `list_templates(fetch_all=True)`; loop guard (max 50 pages); `paging.next` is built by core from `GRAPH_PUBLIC_URL` — host must equal `graph_base_url`, else rewrite path onto our base **[VERIFY P0-7]** | = |
| `_get_template_data(uid)` | `GET /{uid}?fields=…` | `get_template(uid)` | = |
| `_upload_demo_document(attachment)` | `POST /{app_uid}/uploads` + `POST /{session}` (resumable upload, returns `h`) | **`upload_template_sample(attachment)`** = `upload_media()` → returns media id used as `example.header_handle[0]` **[VERIFY P0-6]**; the app-id/uploads route does not exist on unimsg | ≠ |
| `_submit_template_new(json)` | `POST /{waba}/message_templates` → `{id,status}` | `create_template(payload)` → `{id,status,category}` | = |
| `_submit_template_update(json, uid)` | `POST /{uid}` → `{success:true}` | `update_template(uid, payload)` (only APPROVED/REJECTED; 10 edits/24 h) | = |
| *(none)* | `DELETE /{waba}/message_templates?name=` / `DELETE /{uid}` | `delete_template(...)` (for `unlink` of an approved template; optional) | + |
| `_send_whatsapp(number, type, vals, parent)` | wrapper | `send(...)` thin wrapper | = |
| `_send_whatsapp_to_identifier(bsuid, number, type, vals, parent)` | `POST /{phone}/messages`, body `{messaging_product, recipient_type, to|recipient, [context], type, <type>:vals}` for `template text document image audio video reaction`; returns `{msg_uid, wa_id}` from `messages[0].id`, `contacts[0].wa_id` | `send_message(to, message_type, send_vals, parent_wamid=None, idempotency_key=None, callback_data=None)`; supports **`location`, `contacts`, `sticker`, `interactive`** too; `recipient`/BSUID branch dropped (core answers `100`); returns `{msg_uid, wa_id, degraded, degraded_note}`; sends `biz_opaque_callback_data` | + |
| *(none)* | `POST /{phone}/messages {"status":"read","message_id", ["typing_indicator":{"type":"text"}]}` | `mark_read(wamid, typing=False)` | + |
| `_get_header_data_from_handle(url)` | `GET url` (absolute) + `HEAD` for content-type | `download_sample(handle_or_url)` — with unimsg the handle is a media id → `get_media()`; keep absolute-URL branch for templates imported from Meta-style responses | ≠ |
| `_get_whatsapp_document(id)` | `GET /{id}` → `url`, then `GET url` with bearer | `get_media(media_id)` → `(bytes, mime_type, filename?)`; fetch immediately (URL valid 5 min); **also read `mime_type`/`file_size` from the first call** (reference ignores them and relies on the webhook's `mime_type`) | + |
| `_upload_whatsapp_document(attachment)` | `POST /{phone}/media` multipart (`messaging_product`, `file`) → `id` | `upload_media(attachment)` ; pre-check mimetype/size against the Graph limits (5/16/16/100 MB) to fail with `failure_type='media'` before any call | + |
| `_test_connection()` | `GET /{waba}/phone_numbers` must contain `phone_uid`; then `POST /{app_uid}/uploads` to validate app id + token | `test_connection()` = `GET /{waba}/phone_numbers` ∋ `phone_uid`, then `GET /{phone}?fields=verified_name,display_phone_number,quality_rating,status,messaging_limit_tier`, then `GET /{waba}/subscribed_apps`; returns a dict used to fill the health fields | ≠ |
| *(none)* | `POST /{waba}/subscribed_apps`, `GET`, `DELETE` | `register_webhook(callback_url, verify_token, fields)`, `list_subscriptions()`, `unregister_webhook()` | + |
| *(none)* | `GET /{phone}`, `GET /{waba}` | `get_phone_node()`, `get_waba_node()` (health) | + |

### `tools/whatsapp_exception.py` → `unimsg_exception.py`
`WhatsAppError(message='', error_code=False, failure_type=False)`: stores the three, builds `"{code}: {message}"`, else a fixed text for `account` / `network` / unknown. Port as `UnimsgError` with extra `details`, `retry_after`, `http_status`. Messages use `LazyTranslate`.

### `tools/retryable_codes.py` / `bounced_codes.py`
Reference sets (verbatim semantic):
- `RETRYABLE = {0,1,2,3,4,10,33,190,200,299,368,80007,130429,131000,131005,131008,131009,131016,131042,131045,131048,131052,131053,131056,132000,132001,132012,132015,132016,133004,133006,133010}`
- `BOUNCED = {131026,131045,131049,131051,131052,131053,131030}`

**⚑ Two reference problems for unimsg:** (1) `131026` ∈ BOUNCED, but unimsg emits `131026` for *every* webhook `failed` status (`expired`, `cold_cap_reached`, `channel_restricted`, `recipient_unreachable`, `channel_unavailable`, `media_blocked`) — a naive port bounces rate limits and window expiry, which burns marketing traces (`whatsapp_bounced` cancels children). (2) `131008/131009/132000/132001/132012` are *retryable* in the reference although they are request-shape errors.
Port: `tools/error_codes.py` with `classify(code, details) -> (failure_type, state, retry)` implementing the table in `plan.md` §7.6 **plus** a `details` switch for `131026`:

| `error_data.details` | state | failure_type | retry |
|---|---|---|---|
| `recipient_unreachable` | `bounced` | `phone_invalid` | no |
| `expired` | `cancel` | `outdated_channel` | no |
| `cold_cap_reached` | `outgoing` (+`retry_after` next day) or `error` | `rate_limited` | yes |
| `channel_restricted` | `error` | `channel_restricted` (+account banner) | after admin |
| `channel_unavailable` | `error` | `account` | yes |
| `media_blocked` | `error` | `media` | no |
| other / missing | `error` | `unknown` | manual |

### `tools/phone_validation.py` → `unimsg/tools/phone_validation.py`
- `wa_phone_format(record, fname, number, country, force_format, raise_exception)` → `unimsg_phone_format`. Behaviour: pick number (`fname` on singleton, or given); country = given → `record._phone_get_country()` → company country; call `phone_validation.phone_format(number, country.code, country.phone_code, force_format='E164' if WHATSAPP else …, raise_exception=True)`; on exception raise or return False; for `WHATSAPP` re-parse and return `f"{country_code}{zeros}{national_number}"` where `zeros` preserves Italian/other leading zeros (`number_of_leading_zeros`). Port unchanged. **Δ +**: pre-normalise Persian/Arabic-Indic digits to ASCII (core normalises on send but our uniqueness keys must match).
- `wa_phone_format_for_blacklist(number)`: prepend `+` unless present; falsy → False. Port unchanged (`unimsg_phone_format_for_blacklist`).
- New `identifier_kind(platform, raw) -> 'phone'|'user_id'|'username'`.

### `tools/lang_list.py` (118 lines) → `unimsg/tools/lang_list.py`
Selection of Meta template language codes (`en`, `en_US`, `ar`, `fa`, …). Port the list **and verify `fa`, `ar`, `en` are accepted by unimsg's `internal/watemplate` validator [VERIFY P0-8]**; keep `('ar','he','fa','ur')` as RTL set for previews.

---

## 10.2 `models/`

### `whatsapp_account.py` → `unimsg_account.py` (`unimsg.account`, `_inherit mail.thread`)

Fields: see `plan.md` §6.3 (reference fields `name, active, app_uid, app_secret, account_uid, phone_uid, token, webhook_verify_token, callback_url, allowed_company_ids, notify_user_ids, templates_count` + our additions).
SQL: reference `unique(phone_uid)`; ours `unique(phone_uid, graph_base_url)`.

| Reference function | Behaviour | Port | Δ |
|---|---|---|---|
| `_check_notify_user_ids` (constrains) | at least one user | same | = |
| `_compute_callback_url` | `get_base_url() + '/whatsapp/webhook'` | `+ '/unimsg/webhook'`; warn when not https or host is loopback/private (core refuses to register) | + |
| `_compute_verify_token` (depends `account_uid`) | once, when `rec.id` and empty: 8 chars `secrets.choice(letters+digits)` | 24 chars (unique constraint) | + |
| `_compute_templates_count` | `search_count` | `_read_group` | = |
| `button_sync_whatsapp_account_templates` | fetch all templates; map existing by `wa_template_uid`; `_update_template_from_response` for existing, collect `_create_template_from_response` vals for new, one `create`; notification "%s were created, %s were updated"; `WhatsAppError` → `ValidationError` | same; also archives nothing; `quality` ignored (always UNKNOWN); sets `last_template_sync_at` | = |
| `button_test_connection` | `_test_connection`; error → `UserError`; success toast "Credentials look good!" | `test_connection` fills `display_identifier`, `connection_state`, `quality_rating`, `messaging_limit_tier`, `last_health_at`; if `public_api_key` present also `GET /apps` → `platform` | ≠ |
| `action_open_templates` | act_window templates of the account with `default_wa_account_id` | same | = |
| `_find_active_channel_from_whatsapp_message_values(msg, contacts, create)` | sender name = `contacts[0].profile.name`; number from `from`; → `_find_active_channel` | `_find_active_channel_from_message_values` builds `identifiers = {'identifier': from, 'wa_id': contacts[0].wa_id}` and calls the identity resolver (`plan.md` §6.4). Enterprise's `whatsapp_identifiers` override additionally passes `bsuid=from_user_id` | ≠ |
| `_find_active_channel(number, sender_name, create)` | wraps identifiers `{'number':…}` | kept as thin wrapper for bridge modules | = |
| `_get_message_identifiers_domain(identifiers)` | `[('mobile_number_formatted','=',number)]` | `[('recipient_formatted','=',identifier)]` OR `[('identity_id','=',…)]` | + |
| `_find_active_channel_from_identifiers(identifiers, sender_name, create)` | search latest **template** message (`wa_template_id != False`, state not in outgoing/error/cancel) for this account+identifiers; get/create channel via `discuss.channel._get_whatsapp_channel_from_identifiers(..., related_message=that.mail_message_id)`; sync identifiers on the partner | same; `related_message` is what routes a reply to the *document* that sent the template (members = document responsibles) | = |
| `_process_messages(value)` | see flow **F3** (`30-flows.md`); handles `text, button, document/image/audio/video/sticker, location, contacts, reaction`, else warns; uses `context.id` to find parent message & channel; downloads media via API; posts with `message_type='whatsapp_message'`, `whatsapp_inbound_msg_uid` and `parent_msg_id` kwargs | port; **+** `interactive` (`button_reply`/`list_reply`), `unsupported`, `order`→skip, `context.forwarded` flag, media failure keeps the message; **− ** no `whatsapp_business_api_data` envelope (coexistence-mode wrapper) | ≠ |
| `_format_incoming_from_number(from)` | strip to digits with leading `+`, format as WHATSAPP number, else cleaned number | platform-aware: only for `identifier_kind == 'phone'` | ≠ |

### `whatsapp_message.py` → `unimsg_message.py` (`unimsg.message`)

Constants kept: `_SUPPORTED_ATTACHMENT_TYPE` (audio aac/mp4/mpeg/amr/ogg; document txt/pdf/ppt/doc/xls/docx/pptx/xlsx; image jpeg/png; video mp4) — **+ `image/webp` (core accepts), `video/3gpp`**; `_ACTIVE_THRESHOLD_DAYS = 15`.
State machine fields kept (`outgoing, sent, delivered, read, replied, received, error, bounced, cancel`), `failure_type` extended (`plan.md` §6.3). `UNIQUE(msg_uid)`.

| Reference function | Behaviour (source) | Port | Δ |
|---|---|---|---|
| `_compute_mobile_number_formatted` (depends `mobile_number`) | country = first recipient partner's country else company's; `wa_phone_format(..., 'WHATSAPP', raise_exception=False)` | `_compute_recipient_formatted`: phone platforms as reference; non-phone platforms = trimmed identifier | ≠ |
| `create` (override) | for inbound messages with a formatted number: `re.findall('[a-zA-Z]+')` over `html2plaintext(body)`, lower-joined; if ∈ `_get_opt_out_message()` → `phone.blacklist.add(number, "User has been opt out…")` **else → `phone.blacklist.remove(...)` (any inbound message opts the number back in)**; `UserError` from bad numbers is swallowed with a warning | port with `_get_opt_out_message()` reading `unimsg.optout_keywords` (default `stop, unsubscribe, stop promotions, لغو, توقف`); keyword match is on Unicode word characters (reference regex `[a-zA-Z]+` cannot see Persian); blacklist only for phone identities, identity `opted_out` otherwise | + |
| `_gc_whatsapp_messages` (`@api.autovacuum`) | `search(domain).unlink()` where domain = `create_date < now-15d` and `state not in (outgoing, error, cancel)` | same; `_get_gc_domain()` hook kept for marketing automation | = |
| `_get_whatsapp_gc_domain` | the domain above | same | = |
| `_get_formatted_number(sanitized, country_code)` | legacy `+9199…`→`919…`; reference marks "remove in master" | **−** not ported | − |
| `_get_opt_out_message` | `['stop','unsubscribe','stop promotions']` | see above | + |
| `button_resend` | refuses non-`error` messages (`UserError`), calls `_resend_failed` | same | = |
| `button_cancel_send` | refuses non-`outgoing` messages **with a misleading text ("…which is in queue")**; sets `cancel` | same logic, message text fixed | ⚑ |
| `_resend_failed` | retryable = `error` and `failure_type != whatsapp_unrecoverable`; those on `discuss.channel` whose `whatsapp_channel_valid_until` is past are cancelled with `outdated_channel`; the rest back to `outgoing`, failure fields cleared; triggers the send cron | same; window check only for platforms with `window_policy != off`; `rate_limited` always eligible | + |
| `_send_cron` (Δ D20) | chunks of 20, ordered by template, committed one message at a time; stops after 60 s and re-triggers itself; reports progress to `ir.cron` — original: `search([('state','=','outgoing')], order='wa_template_id', limit=500)`; `_send_message(with_commit=not testing)`; re-trigger if 500 hit | same; honours `retry_after` (`retry_not_before > now`) | + |
| `_send(force_send_by_cron)` | ≤1 message and no force → send inline; else trigger the cron | **`_send()` only triggers the cron (D20)**: never an API call in the caller's transaction | ≠ |
| `_assert_recipient_identifier` | returns `mobile_number_formatted` or raises `WhatsAppError(failure_type='phone_invalid')` (`whatsapp_identifiers` falls back to bsuid) | `_assert_recipient()` returns the platform `to` (§7.9 of the plan) | ≠ |
| `_check_number_blacklist` | `phone.blacklist` search by `ilike` of E.164 → `WhatsAppError('blacklisted')` | same for phone identities + identity `opted_out` | + |
| `_get_sent_whatsapp_message_values(resp)` | `{'state':'sent','msg_uid':resp['msg_uid']}` | + `degraded`, `degraded_note`, `recipient_wa_id` | + |
| `_send_with_identifier(wa_api, **kw)` | number-based send | `_dispatch(api, **kw)` | = |
| `_send_message(with_commit)` | **main send loop** — see flow **F1** | port | = |
| `_handle_error(failure_type, code, message)` | code ∈ RETRYABLE → `whatsapp_recoverable`, else `whatsapp_unrecoverable`; code ∈ BOUNCED → state `bounced`; write `failure_type/failure_reason/state` | `classify()` (§10.1) | ≠ |
| `_post_message_in_active_channel` | after a template send: `channel = account._find_active_channel(recipient)`; if the sender is a member → post the template body as a comment; else a notification "A new template was sent on <link>. Future replies will be transferred to a new chat." | same | = |
| `_prepare_attachment_vals(attachment, account)` | mimetype → media type else `WhatsAppError`; `cloud_storage` attachments → direct signed URL (`link`, 7-day expiry — comment cites Meta rate-limit per host ASN); remote-URL attachments → `link`; else **upload → `{'id'}`**; documents get `filename` | `_prepare_media_vals`; **Δ ≠**: **never send `link`** — unimsg's Graph accepts `link` only if reachable by core's fetcher and applies SSRF checks; use `id` upload for all local attachments, `link` only for public https URLs. Evidence: `internal/wacompat/send.go:326-360` (origin/main) accepts either `id` (resolved to stored media) or `link` (passed to the public input validator as `MediaURL`); which URL schemes/hosts that validator allows is **[VERIFY P0-9]** | ≠ |
| `_process_statuses(value)` | maps `failed→error`, `cancelled→cancel`; for each status finds message by `msg_uid` (sudo), writes state, calls `_update_message_fetched_seen`, for `failed` calls `_handle_error(code, "code : title")` using `errors[0]`; returns the processed messages | port; **+** never regress state (`read` after `delivered` arriving late); parse `errors[0].error_data.details`; ignore unknown wamids silently (events for messages sent from unimsg's own inbox are *not* delivered, so unknown ids are rare) | + |
| `_update_message_fetched_seen` | only for `discuss.channel` messages; finds the member whose partner is the channel's customer partner; `read` → `fetched_message_id=max`, `seen_message_id`, `last_seen_dt`, bus `discuss.channel.member/seen`; `delivered` → `fetched_message_id`, bus `…/fetched` | same with `unimsg_partner_id` | = |

Added fields/methods on `unimsg.message` (no reference): `degraded`, `degraded_note`, `error_code`, `error_details`, `retry_after`, `retry_not_before`, `idempotency_key` (= `uuid5(account, id)` so a cron re-run is idempotent), `callback_data` (= `str(id)`), `identity_id`, `platform` (related), `_find_by_callback_data(value)`.

### `whatsapp_template.py` → `unimsg_template.py` (`unimsg.template`, `_inherit mail.thread`)

Module constants: `LATITUDE_LONGITUDE_REGEX` and `COMMON_WHATSAPP_PHONE_SAFE_FIELDS = {mobile, phone, phone_sanitized, partner_id.mobile, partner_id.phone, phone_sanitized.phone(sic), x_studio_*…}` — **⚑ `phone_sanitized.phone` is a typo-grade entry; do not port it**.
SQL: `unique(template_name, lang_code, wa_account_id)`. Default order `sequence asc, id`.

**Constraints**

| Function | Rule | Port |
|---|---|---|
| `_check_header_text` | header text may contain at most the variable `{{1}}` | same |
| `_check_phone_field` | non-system users: need read access on the model, and the field path must be in `model._wa_get_safe_phone_fields()` (AccessError); every user: `model._find_value_from_field_path(path)` must resolve (else ValidationError) | same with `_unimsg_get_safe_phone_fields`; path may also be an `identity` path for non-phone platforms (§10.4) |
| `_check_header_attachment_ids` | ≤1 attachment; only for `image/video/document` headers; mimetype must be in `_SUPPORTED_ATTACHMENT_TYPE[header_type]`; no attachment ⇒ `document` needs `report_id`, `image`/`video` need a file | same |
| `_check_buttons` | ≤10 buttons, ≤2 `url`, ≤1 `phone_number` | same; limits come from a platform table so Telegram/Bale may later allow more |
| `_check_body_variables` | ≤10 free-text body vars; indices must be `1..n` without gaps (error names the first missing) | same |
| `_check_header_variables` | location header ⇔ exactly 4 location variables; ≤1 header text var and it must be `{{1}}` | same |
| `_check_model` | model cannot change while server actions refer to the template | same |

**Computes / onchange**

| Function | Behaviour | Port |
|---|---|---|
| `_compute_phone_field` | keep if still a field of the model; else `mobile`, else `phone` | same |
| `_compute_template_name` | when empty or `draft` without uid: `re.sub(r'\W+','_', slugify(name))` | same; **Δ +** ASCII-only slug (Persian names slug to empty ⇒ fallback `template_<id>`), enforce `^[a-z0-9_]{1,512}$` (core validator) |
| `_compute_model_id`, `_compute_report_id` | reset report if its model differs | same |
| `_compute_variable_ids` | diff header `{{n}}`, location (4 fixed names `name, address, latitude, longitude`), body `{{n}}` against existing variable records; create/remove accordingly (button variables are handled by the button model) | same |
| `_compute_has_invalid_button_number`, `_compute_wa_account_id` (no `@depends`; default account unless the name already exists on it), `_compute_has_action` (is there a `ir.actions.act_window` on `whatsapp.composer` bound to the model), `_compute_messages_count`, `_compute_display_name` (`name [account]`) | | same |
| `_onchange_header_type` | clears attachments/report when not media; clears text when not text | same |
| `_onchange_header_attachment_ids` | sets `res_model/res_id` on attachment | same |
| `_onchange_wa_account_id` | resets `status=draft`, `quality=none`, `uid=False` | same |

**CRUD**: `create` sets `model` from `model_id`, re-checks variable fields, links attachments; `write` same; `copy_data` → name `"<n> (copy)"`, `template_name + "_copy"`, copies header attachments, copies non-button variables. Port unchanged.

**Registration (submit)**

| Function | Behaviour | Port |
|---|---|---|
| `_get_template_head_component(file_handle)` | `{'type':'HEADER','format':HEADER_TYPE}`; text → `text` + `example.header_text`; media → `example.header_handle=[handle]` | same; handle = media id (P0-6) |
| `_get_template_body_component` | `BODY` with `text` + `example.body_text=[[demo values by index]]` | same |
| `_get_template_button_component` / `_get_url_button_data` | `BUTTONS` list: `URL` (dynamic → `url+'{{1}}'` + `example`), `PHONE_NUMBER`, `QUICK_REPLY` | same |
| `_get_template_footer_component` | `FOOTER` | same |
| `_get_sample_record` | first record of the model (for report samples) | same |
| `button_submit_template` | category required; for media headers: report → render sample PDF from a sample record, else the static attachment (ValidationError if none); upload sample → handle; build `components=[BODY, HEADER?, BUTTONS?, FOOTER?]`; JSON `{name, language, category UPPER, components}`; existing uid → update (status→`pending`) else create (`wa_template_uid`, `status.lower()`); `WhatsAppError` → `UserError` | same; after create schedule the **status poller** (`ir.cron` 5 min) because review is rules-based and finishes in seconds/minutes; map core validator errors (`100` + `error_user_msg`) to a readable `error_msg` | + |

**Sync**

| Function | Behaviour | Port |
|---|---|---|
| `button_sync_template` | `GET /{uid}` → `_update_template_from_response`; client `reload` | same |
| `_create_template_from_response(remote, account)` (api model) | maps response to create-commands incl. variables/buttons/attachments | same |
| `_get_additional_button_values(button)` | hook for bridges (returns `{}`) | same (marketing automation overrides to keep `tracked` URL type) |
| `_update_template_from_response(remote)` | updates `body, header_type, header_text, footer_text, lang_code, template_type, status, quality`; **preserves existing variables** (Odoo-specific field mappings) by diffing `(name, line_type)`; buttons are cleared and recreated; header attachment recreated only when empty or header type changed | same |
| `_get_template_vals_from_response(remote, account)` | `name = remote.name.replace('_',' ').title()`; `quality` from `quality_score.score` (`unknown→none`); `wa_template_uid = int(id)` (core's template ids match `^[1-9]\d{15}$` — `internal/wacompat/templates_graph.go:33` — so the cast works today, but keep it a `str`: the Char field and the `unique` lookups compare strings; **P0-10 resolved**); parses `HEADER` (TEXT + `example.header_text`; LOCATION → 4 vars; IMAGE/VIDEO/DOCUMENT → downloads `header_handle` or a placeholder `AAAA` file by format), `BODY` (+`example.body_text[0]`), `FOOTER`, `BUTTONS` (URL/PHONE_NUMBER/QUICK_REPLY; dynamic = has `example`) | same; `quality_score` missing → `none` (don't `KeyError`); sample download failure → placeholder | + |

**Sending**

| Function | Behaviour | Port |
|---|---|---|
| `_get_header_component(free_text_json, vars, attachment)` | text header with `{{1}}` → text param (`free_text_json.header_text` else value else `' '`); media → `_prepare_attachment_vals(attachment)`; location → `_prepare_location_vals` | same |
| `_prepare_location_vals` | validates lat/long with the regex, returns `{type:location, location:{name,address,latitude,longitude}}` | same (core accepts location header on WhatsApp; other channels get text — preview shows it) |
| `_get_body_component` | body vars ordered by `{{n}}` index; free-text values come from `free_text_json['free_text_i']` in order, else the evaluated value, else `' '` (**blank placeholder**) | same |
| `_get_button_components` | dynamic buttons (`url_type='dynamic'`) → `{type:'button', sub_type:'url', index:<position among ALL buttons>, parameters:[{text: value minus website_url prefix, lstripped '/'}]}` | same |
| `_get_send_template_vals(record, message)` | evaluates variables, resolves attachment (existing mail attachment → report render → static header), assembles `{name, language:{code}, components}` and returns `(vals, attachment)` | same |

**Misc**: `button_reset_to_draft`, `action_open_messages`, `button_create_action` / `button_delete_action` (create/delete the `ir.actions.act_window` bound to the model that opens the composer — the "Allow Multi" feature), `_generate_attachment_from_report(record)` (render qweb PDF, name from `print_report_name` via `safe_eval`), `_check_location_latitude_longitude`, `_format_markup_to_html` (`*b*`, `_i_` word-bounded, `~s~`, ```` ```code``` ````), `_get_formatted_body(demo_fallback, variable_values)` (header in bold + body with variable substitution), `_can_use_whatsapp(model)` (read access and (admin or a default template exists)), `_find_default_for_model(model)` (first approved template for the model that the user may use). All ported 1:1. **Δ +** `_get_formatted_body_for_platform(platform)` returns the degraded text (strips markup on platforms with `formatting = none`, renders buttons as lines) — used by the preview and the composer.

### `whatsapp_template_button.py` → `unimsg_template_button.py`
Fields `sequence, name (size 25), wa_template_id, button_type (url|phone_number|quick_reply), url_type (static|dynamic), website_url, call_number, has_invalid_number, variable_ids`; SQL `unique(name, template)`.
| Function | Behaviour | Port |
|---|---|---|
| `_compute_has_invalid_number` | phone parse without country, then with user/company country | same |
| `_get_button_variable_vals(button)` | `{demo_value: url+'???', line_type:'button', name: button.name, wa_template_id}` | same |
| `_filter_dynamic_buttons` | `url` buttons with `url_type='dynamic'` | same (marketing automation adds `tracked`) |
| `_compute_variable_ids` | dynamic URL buttons own exactly one variable (update or create), others none | same |
| `check_variable_ids` | ≤1 placeholder; only dynamic URLs have one; it must be `{{1}}` (⚑ public method name without leading underscore, never called by a constraint — dead code; port as a real `@constrains`) | ⚑ |
| `_onchange_website_url` | prefixes `https://` when scheme/host missing | same |

### `whatsapp_template_variable.py` → `unimsg_template_variable.py`
Fields `name, button_id, wa_template_id, model (related), line_type (button|header|location|body), field_type (user_name|user_mobile|free_text|portal_url|field), field_name, demo_value (required, default "Sample Value")`; SQL `unique(name, line_type, template, button)`.
| Function | Behaviour | Port |
|---|---|---|
| `_check_demo_values` | free-text needs demo value | same |
| `_check_field_name` | `field` type needs `field_name`; non-system users: model read access **and** `field_name ∈ model._get_whatsapp_safe_fields()` (empty if the model does not define it ⇒ non-admins can use no model field unless a bridge module declares them); path must resolve | same, hook `_get_unimsg_safe_fields` (**separate from the phone hook** — keep both, document in README) |
| `_check_name` | location names fixed; button variable name = button name; header/body must parse `{{n}}` | same |
| `_check_button_id` | button variables need a button | same |
| `_compute_display_name`, `_onchange_model_id`, `_onchange_field_type` | | same |
| `_get_variables_value(record)` | per variable: `user_name`→`env.user.name`; `user_mobile`→`user.mobile`; `field`→`record.sudo(False)._find_value_from_field_path(field_name)`; `portal_url`→`url_join(base_url, record._whatsapp_get_portal_url() or '')`; else `demo_value`. Keys: `button-<button name>` or `<line_type>-<name>` (`body-{{1}}`, `header-{{1}}`, `location-name`…) | same; `user_mobile` falls back to `partner_id.phone` for non-WhatsApp platforms; Persian digits kept as typed |
| `_find_value_from_field_chain`, `_extract_variable_index` | `int(name.lstrip('{{').rstrip('}}'))`, `None` on error | same |

### `discuss_channel.py` → `discuss_channel.py` (`_inherit discuss.channel`)

Reference adds `channel_type='whatsapp'` + fields `whatsapp_number, whatsapp_channel_valid_until (computed), last_wa_mail_message_id, whatsapp_partner_id, wa_account_id, whatsapp_channel_active (computed)`; SQL `group_public_id_check` allowing `channel` and `whatsapp`.

| Function | Behaviour | Port |
|---|---|---|
| `_check_whatsapp_number` / `_check_whatsapp_number_contains_fields` | constraint on `[channel_type, whatsapp_number]`: WA channels need a number; hook allows the identifiers module to swap the trigger fields | `_check_unimsg_identifier` : channel needs `unimsg_identifier` **or** an identity; no hook needed (no BSUID) |
| `_constraint_group_id_channel` | skips the core constraint for WA channels | same for `unimsg` |
| `_compute_whatsapp_channel_valid_until` | `last_wa_mail_message_id.create_date + 24h` for WA channels | `+ account.window_hours` and only when `window_policy != 'off'`; `False` ⇒ never expires |
| `_compute_whatsapp_channel_active` | `valid_until > now` | `True` when policy `off`; list views keep `decoration-muted="not unimsg_channel_active"` |
| `_compute_group_public_id` | WA channels default to `base.group_user` | same |
| `_get_notify_valid_parameters` | adds `whatsapp_inbound_msg_uid` | adds `unimsg_inbound_msg_uid` |
| `_notify_thread(message, msg_vals, **kw)` | pops `parent_msg_id`; for inbound posts creates the inbound `whatsapp.message` **before** notifying (so notifications include it) | same |
| `_get_inbound_whatsapp_message_values_from_mail_message` | `{mail_message_id, message_type:'inbound', msg_uid, parent_id, state:'received', wa_account_id, mobile_number:'+'+number}` | same + `identity_id` |
| `message_post(*a, body, attachment_ids, message_type, parent_id, **kw)` | (1) valid parent: reply allowed only to an *outbound* WA message to the *same recipient*; (2) non-`whatsapp_message` or non-WA channel → plain super (+ parent fix-up); (3) outbound with audio **and** text → split into two posts (text without audio, audio alone) because one WA message carries one media; (4) creates one `whatsapp.message` per new mail message that has none; (5) if author is the customer partner → `last_wa_mail_message_id = new_msg` + bus `whatsapp_channel_valid_until`; (6) sends created messages inline via `_send_message()`; returns the first message | same. **Δ ≠** step 6 goes through `_send()` which only queues (D20): the post returns at once and the thread gets the state from the cron. **Δ +** platform capability: when the platform allows `max_attachments > 1` do not split |
| `_get_outbound_whatsapp_message_values_from_mail_message` | `{body, mail_message_id, message_type:'outbound', wa_account_id, mobile_number: '+number' or partner.phone_sanitized}` | same + identity/recipient |
| `_get_whatsapp_channel_domain(identifiers)` | `[('whatsapp_number','=',formatted)]` | `[('unimsg_identifier','=', identifier)]` (`OR` identity) |
| `_get_whatsapp_channel_create_values` | name = sender name / formatted phone / wa_id / bsuid; partner = `_find_or_create_from_whatsapp_identifiers`; `{name, channel_type:'whatsapp', wa_account_id, whatsapp_partner_id, whatsapp_number}` | same |
| `_get_whatsapp_channel_format_number` | `+`-normalise; format as WHATSAPP number or digits | only for phone identifiers |
| `_get_whatsapp_channel(...)` | backward-compat wrapper | **−** |
| `_get_whatsapp_channel_from_identifiers(account, identifiers, sender_name, create, related_message)` | **channel resolution** — see flow **F3-b** (responsible partners from the related record; reuse a channel only if it already has all responsible partners; create with members = responsible ∪ customer ∪ account notify users (when responsible == customer only); post "Related <Model>: <link>" in the channel and a note with `o_whatsapp_channel_redirect` link on the document; `_broadcast`) | same |
| `whatsapp_channel_join_and_pin` | agent joins/pins a WA channel (from the sidebar "search" box); non-WA ⇒ ValidationError; posts "joined the channel" | same |
| `_action_unfollow` | the *first internal member* cannot leave (transient bus message "can only delete") | same |
| `_to_store` | pushes `whatsapp_channel_valid_until` and `whatsapp_partner_id` (only id) | same + `unimsg_platform`, `unimsg_account_id` (id), `unimsg_identifier_kind` |
| `_types_allowing_seen_infos` | + `whatsapp` | + `unimsg` |
| `execute_command_leave` | WA → `action_unfollow()` | same |

### `discuss_channel_member.py`
`_gc_unpin_whatsapp_channels` (`@api.autovacuum`, `limit=1000`): pinned members of WA channels whose `last_seen_dt < now-1d`, or never seen and channel older than 5 d; unpin those with no unread, or never seen & >5 d, or seen >5 d ago; bus `discuss.channel/unpin`. Port as `_gc_unpin_unimsg_channels`; ⚑ uses naive `datetime.now()`, use `fields.Datetime.now()`.

### `mail_message.py`
- `message_type` selection add `whatsapp_message` (ondelete → `comment`) → `unimsg_message`.
- `wa_message_ids` one2many → `unimsg_message_ids`.
- `_message_reaction(content, action, partner, guest, store)`: for WA messages with a linked WA message: on **add**, remove the partner's previous reaction (one emoji only; no-op if the same), then send `reaction` to `wa_msg.mobile_number` with `{message_id: wa_msg.msg_uid, emoji}` (`""` for remove); API error → `UserError`; then super. Port with the **platform gate**: only when `platform.reactions_send` (Eitaa, webchat: no) — otherwise fall through to a local-only reaction. ⚑ reference sends to the raw `mobile_number`, not the formatted one; use `_assert_recipient()`.
- `_post_whatsapp_reaction(content, partner)`: replace the partner's reaction, bus `_bus_send_reaction_group`. Port.
- `_to_store`: adds `whatsappStatus` (state) to each WA mail message via a sudo search → `unimsgStatus` (+ `unimsgDegraded`).

### `mail_thread.py`
`_thread_to_store(store, request_list)`: when `request_list`, adds `canSendWhatsapp = whatsapp.template._can_use_whatsapp(model)` to the thread → `canSendUnimsg`.

### `ir_actions_server.py`
`state` selection adds `whatsapp` before `followers`; `wa_template_id` computed/stored m2o with domain `[('model_id','=',model_id), ('status','=','approved')]` (reset when state or model changes); `_run_action_whatsapp_multi(eval_context)`: needs template and not recompute; `records = eval_context['records'] or ['record']`; creates a composer with `res_ids, res_model, wa_template_id` and calls `_send_whatsapp_template(force_send_by_cron=True)`; returns False. Port as `unimsg` state / `_run_action_unimsg_multi`.

### `models.py` (`_inherit base`)
- `_whatsapp_phone_format(fpath, number, raise_on_format_error)`: on a singleton, formats a number from a field path or given string using the country of the phone-record (or `_phone_get_country`). Port `_unimsg_phone_format`.
- `_whatsapp_get_portal_url`: `get_portal_url()` for `sale.order, account.move, project.project, project.task, purchase.order, helpdesk.ticket`, else the website contact-us URL. Port; bridge modules extend (event registration → event website URL).
- `_whatsapp_get_responsible(related_message, related_record, whatsapp_account)`: heuristic — `user_id`/`user_ids` field; plus the **author of the original message**; else record creator → last editor → account `notify_user_ids`; all filtered to *active, internal, non-superuser*. Port `_unimsg_get_responsible` (hook for bridges).
- `_wa_get_safe_phone_fields`: list of the safe set. Port `_unimsg_get_safe_phone_fields`.

### `res_partner.py`
| Function | Port notes |
|---|---|
| `_compute_wa_channel_count` | `_read_group` of members of WA channels → `unimsg_channel_count` |
| `_creation_message` | context `partner_from_whatsapp` ⇒ "Partner created by incoming WhatsApp message." → context `partner_from_unimsg` |
| `_find_or_create_from_whatsapp_identifiers(identifiers, name, account)` | find by identifiers; else (number) `_find_or_create_from_number`; else create from `_get_create_values…`; then `_update_from_…`. Replaced by identity resolver (plan §6.4) but **keep the method names as the extension seam** |
| `_find_from_whatsapp_identifiers` | number → E.164 → region data → search `=` on the full number, then `=like` on the national number across `mobile`,`phone` |
| `_update_from_whatsapp_identifiers` | sets `mobile` when empty |
| `_get_create_values_from_whatsapp_identifiers` | `{country_id (unique match by phone code, disambiguated by region code), mobile}` |
| `_format_wa_phone(number)` | E.164 or False (never raises) |
| `_find_or_create_from_number` | legacy hook kept alive for existing overrides |
| `_search_on_phone_mobile(op, number)` | raw SQL `REGEXP_REPLACE(mobile/phone, '[\s\\./\(\)\-]', '', 'g')` with `=`/`LIKE`; `+`/`00` equivalence; min length 3 (UserError) — "temporary hackish solution" copied from `mail.thread.phone`. **Port as `_unimsg_search_phone_mobile`** (do **not** override `_search_on_phone_mobile`: the `whatsapp` module does, see coexistence) |
| `action_open_partner_wa_channels` | list of the partner's WA channels |

### `res_users_settings.py`
Reference adds the boolean `is_discuss_sidebar_category_whatsapp_open` (default True) to `res.users.settings` — consulted by `serverStateKey` of the sidebar category. Port `is_discuss_sidebar_category_unimsg_open`.

### Controller `controller/main.py` → `controllers/main.py`
| Function | Reference behaviour | Port |
|---|---|---|
| `webhookpost` (`/whatsapp/webhook/`, POST, `type="json"`, `auth="public"`) | parse body; per `entry`: find account by WABA only (`limit=1`), `_check_signature(account)` else `Forbidden`; per `change`: take `metadata.phone_number_id` (or inside `whatsapp_business_api_data`), find the account by *(phone_uid, account_uid)*; for `field == 'messages'`: `_process_statuses` then `_process_messages` **inline**; template fields via `message_template_id`: `message_template_status_update` → `status = event.lower()` (+ chatter note with `other_info.description` or `reason` on REJECTED), `message_template_quality_update` → `quality`, `template_category_update` → `template_type` | `type='http'`, `csrf=False`; resolves **(waba, phone)** account first and verifies HMAC with *that* account's secret(s) (⚑ the reference verifies with whichever account shares the WABA); stores `unimsg.webhook.event` and returns `200 {}`; processing moves to the cron (D5) |
| `webhookget` | `hub.verify_token/mode/challenge`; token → `webhook_verify_token` search; subscribe ⇒ 200 challenge else 403 | same; constant-time compare; also accepts the token in `unimsg.account` for archived accounts? **no** (active only) |
| `_check_signature(account)` | header `X-Hub-Signature-256` must be `sha256=` + 64 hex (len 71); HMAC-SHA256 of the raw body with `app_secret`; `consteq` | same; tries `app_secret` then `app_secret_previous` |

---

## 10.3 `wizard/`

### `whatsapp_composer.py` → `unimsg_composer.py` (transient `unimsg.composer`)
Fields: `attachment_id, res_ids (Char), res_model, batch_mode, phone (computed stored, readonly False), invalid_phone_number_count (computed), wa_template_id, preview_whatsapp (Html computed), number_of_free_text(+_button), is_header_free_text, is_button_dynamic, header_text_1, free_text_1..10, button_dynamic_url_1..2`.

| Function | Behaviour | Port |
|---|---|---|
| `default_get` | from context: `res_model=active_model`; default template = `_find_default_for_model`; none → admin gets `RedirectWarning` to the templates action ("Configure Templates", `search_default_model`), others `ValidationError`; `res_ids` from `active_ids`/`active_id`; `batch_mode` when >1 | same |
| `_check_dynamic_button_placeholders` | for `dynamic` URL buttons with `free_text` variables: the typed URL must start with the button's base URL and the placeholder (`???`) must be replaced; errors aggregated | same (public action only, "for stable compatibility") |
| `_compute_number` (depends `wa_template_id`, context `default_phone`) | numbers of the first 12 records via `record._find_value_from_field_path(template.phone_field)` (UserError → ValidationError "template holds a wrong configuration for 'phone field'"); single mode: `default_phone` ctx else first number else existing; batch: comma-joined digits + "(N Others)" | same; recipient label per platform |
| `_compute_invalid_phone_number_count` | batch: count records whose formatted number is empty; single: 1 if the typed phone does not format | same; for non-phone platforms counts records without a resolvable identity |
| `_compute_preview_whatsapp` | QWeb `whatsapp.template_message_preview` with the rendered body of the first record, buttons, header type, footer, text direction | same template `unimsg.template_message_preview` + platform variant |
| `_compute_number_of_free_text(_button)`, `_compute_is_header_free_text`, `_compute_is_button_dynamic`, `_compute_button_dynamic_url`, `_compute_free_text` | count/flag free-text vars; seed free-text fields with demo values only when the saved value is empty ("hack to work on stable") | same, with the **same fixed fields** `header_text_1`, `free_text_1..10`, `button_dynamic_url_1..2` (parity rule; no lines model); `free_text_json` unchanged: `{header_text, free_text_1..n, button_dynamic_url_1..2}` |
| `_extract_digits`, `_get_free_text_fields` | helpers | same |
| `action_send_whatsapp_template` | template required, checks placeholders, `_send_whatsapp_template()` | same |
| `_create_whatsapp_messages(force_create)` | rejects `user_mobile` variables when the sender has no mobile; per record: formats number (`fpath` in batch, typed phone otherwise; raises when `not (batch or force_create)`), builds `state='error'/failure_type='phone_invalid'` vals for bad numbers, renders the body (`_get_html_preview_whatsapp`), **logs it as a mail message** (`_message_log` when the record is a thread, else raw `mail.message` with `mt_note`) typed `whatsapp_message`, partners = `_mail_get_partners` or responsible; creates all `whatsapp.message` in one `create` | same; returns recordset (used by marketing automation) |
| `_send_whatsapp_template(force_send_by_cron)` | create messages then `messages._send(force_send_by_cron)` | same |
| `_get_text_free_json` | collects non-empty header/free-text/button inputs | same |
| `_get_html_preview_whatsapp(rec)` | variable values for the record, overridden by typed free text (by sorted index) and header text | same |
| `_get_active_records` | `browse(literal_eval(res_ids))` | same (⚑ `literal_eval` on a char field — acceptable, field is not user-writable via RPC? it is; use `json.loads`) |

### `whatsapp_preview.py` → `unimsg_preview.py`
Transient with `wa_template_id`, computed `preview_whatsapp` from `_get_formatted_body(demo_fallback=True)` and the template buttons; RTL set `('ar','he','fa','ur')`. Port; **+** `platform` selection (default = the template's account platform) to show the degraded variant.

---

## 10.4 New in unimsg (no reference)

| Model / function | Purpose |
|---|---|
| `unimsg.contact.identity` (+ `unimsg.account._resolve_identity(identifiers, name)`) | replaces `whatsapp_identifiers.whatsapp.partner.bsuid` (partner × account × identifier) |
| `unimsg.webhook.event` + `unimsg.account._process_webhook_event(event)` + cron `_cron_process_webhook_events` (D5) | async inbound |
| `unimsg.account.action_register_webhook`, `_cron_refresh_health`, `_cron_poll_pending_templates`, `_cron_gc_previous_secret`, `_cron_gc_webhook_events` | operations |
| `unimsg.platform` (data) + `platform.supports(feature)` | capability table |
| `unimsg.message._mark_read(thread)` | read receipts when an agent opens the thread |
| `res.partner._unimsg_find_or_create(identifiers, name, account)` | identity-aware partner resolution (`partner_from_unimsg` ctx) |
| `discuss.channel._unimsg_send_typing()` | optional |
