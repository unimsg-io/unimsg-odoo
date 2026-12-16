# 30 — Flows (step-by-step, reference behaviour → unimsg behaviour)

Each flow lists the **reference steps** (from source) and the **unimsg deltas**. Message-level error codes live in `plan.md` §7.6 and `10-base-python.md` §10.1.

---

## F1 — Outbound send loop (`whatsapp.message._send_message` → `unimsg.message._send_message`)

Reference algorithm:
1. Group `self` by `wa_account_id`. Messages without an account: `state=error`, `failure_type=unknown`, reason "Missing whatsapp account for message." — removed from the loop. One `WhatsAppApi` per account.
2. Per message: run as `create_uid` if that user is internal (ACLs); skip unless `state == 'outgoing'`.
3. `body = html2plaintext(body, include_references=False)`; recipient = `_assert_recipient_identifier()` (fails `phone_invalid` if no formatted number); `_check_number_blacklist()`.
4. **Template message** (`wa_template_id` set): template must be `approved` and `quality != 'red'` and `mail_message.model == template.model`, else `failure_type='template'`. Re-send of a report header drops the previous attachment so the PDF is regenerated. `send_vals, attachment = template._get_send_template_vals(record, message)` (record loaded `with_user(env.user)`).
   - **Duplicate guard:** unless the template renders a report, key = `(recipient, frozendict(send_vals minus media header))`; the same key twice in one batch ⇒ the second becomes `cancel` (the media id differs on every upload, so it is excluded).
   - The template attachment is **copied** onto the mail message (so the document keeps its own copy).
5. **Attachment, no template:** first attachment only → `_prepare_attachment_vals` (upload) → `type = image|audio|video|document`; `caption = body` if there is text.
6. **Else text:** `{preview_url: True, body}`.
7. **Reply threading:** if the mail message has a `parent_id` whose `wa_message_ids` exist → `parent_message_id = parent.msg_uid` → `context.message_id`.
8. Send (skipped for duplicates). Response `msg_uid`.
9. Exceptions: `WhatsAppError` → `_handle_error(code, message, failure_type)`; `UserError/ValidationError` → `_handle_error('unknown', str(e))`.
10. Success: duplicate → `cancel`; state still `outgoing` → no `msg_uid` ⇒ `unknown` error; else for templates `_post_message_in_active_channel()`, then write `{'state':'sent','msg_uid'}`. Commit after each message when `with_commit` (cron path, not in tests).

Unimsg deltas:
- Step 3 adds **window check**: `account.window_policy == 'enforce'`, the message is not a template and the thread's `unimsg_channel_valid_until` is past ⇒ `cancel`/`outdated_channel` without calling core. Core is still authoritative (`131047` → same outcome).
- Step 3 adds **platform capability checks**: attachment type/size vs platform table ⇒ `unsupported_type` (core would answer `131051`/`131053`).
- Step 4: `quality == 'red'` never occurs (core returns `UNKNOWN`) but the check is kept; also refuse templates with status `paused/disabled/limit_exceeded`.
- Step 5: uses **upload by id**, never `link` (§10.2 `_prepare_media_vals`).
- Step 6: **plain text only on `formatting == none` platforms** — strip `*bold*`, `_italic_`, `~strike~`, backtick markup from outbound text for non-WhatsApp (`html2plaintext` already removes HTML; the WhatsApp markup the *user* typed would otherwise show literally).
- Step 8 passes `Idempotency-Key = message.idempotency_key` and `biz_opaque_callback_data = str(message.id)`; reads `X-Unimsg-Degraded`.
- Step 9: classification via `classify(code, details)`; `Retry-After` ⇒ `outgoing` with `retry_not_before`; **max 3 automatic attempts** counted in `attempt_count`.
- Step 10: after success also writes `recipient_wa_id` from `contacts[0].wa_id`; commit granularity unchanged.


**Unimsg deltas (D20, D21, D23)**
- The loop runs only in the send cron (`_send_cron`), never in the transaction that queued the message. The cron takes chunks of 20 ordered by template, commits after each message, stops after 60 s and triggers itself again.
- Each message runs inside a **savepoint** with a catch-all: whatever raises (a template that cannot render, a missing record, a bug) marks *that* message `error`/`unknown` and the batch goes on. The "channel note" and the "header media apart" steps after a successful send are also isolated: the message is sent whatever they do.
- Every state change (queued, sent, failed, delivered, read) is pushed to the Discuss thread with the `unimsgStatus` of the message.
- A retry after unimsg answered with an error, or after a failed *status*, uses a **new `Idempotency-Key`** (the gateway replays the answer stored for an accepted key); a network timeout keeps the key.
- A `131050` answer (the contact opted out at unimsg) is learned: identity flag and `phone.blacklist`, so the next sends are refused locally.
- Template on a channel with `template_media_header` off: the template is sent without its media header and the file follows as a media message (D21).

## F2 — Composer → messages (template send from any record)

1. Entry points: chatter button, phone-field button (opens composer with `default_phone`), bulk action bound by *Allow Multi*, server action (`force_send_by_cron=True`), bridges (POS/event/website-sale/hr-referral/payment).
2. `default_get` picks the first usable approved template for the model or raises (`RedirectWarning` for admins).
3. User edits free-text values; preview computed from the first record.
4. `action_send_…` → `_check_dynamic_button_placeholders` → `_create_messages(force_create)` (log a mail message per record with the rendered body and **a `unimsg_message` message type**, create `unimsg.message(state=outgoing or error)`) → `_send()`: **always queued** (D20), the cron is triggered and sends from its own worker; `force_send_by_cron` only decides whether an invalid number raises or becomes an error message.
5. Phone invalid: **single mode raises** `ValidationError` (from `phone_format`); batch / forced mode creates the message in `error`/`phone_invalid` and continues.

Unimsg deltas: recipient resolution per platform (`plan.md` §7.9); a template that belongs to account A may only be sent through A (`account_id` copied from the template); the composer warns when the platform degrades the template; batch mode shows "N recipients have no identity on this platform".

## F3 — Inbound message (`whatsapp.account._process_messages` → `unimsg.account._process_inbound`)

Reference steps per `messages[]`:
1. `context.id` present → look up the parent `whatsapp.message` (by `msg_uid`) → `parent_msg_id`, `parent_id` (mail message), and **the channel that holds the parent mail message**.
2. If no channel: `_find_active_channel_from_whatsapp_message_values(msg, contacts, create_if_not_found=True)` (F3-b).
3. Build kwargs: `message_type='whatsapp_message'`, `author_id = channel.whatsapp_partner_id`, `parent_msg_id`, `subtype_xmlid='mail.mt_comment'`, `parent_id`.
4. By type: `text` → `plaintext2html`; `button` → button text; media (`document,image,audio,video,sticker`) → `GET media id` → bytes; filename from payload or `type + guessed extension`; `{'voice': …}` flag preserved; caption → body; `location` → Google Maps link + name/address; `contacts` → name + phones list; `reaction` → `_post_whatsapp_reaction(emoji, partner)` on the target and **`continue`** (no new message); anything else → warn + skip.
5. `channel.message_post(whatsapp_inbound_msg_uid=messages.id, **kwargs)` → `_notify_thread` creates the inbound `whatsapp.message` (`state='received'`) → `create()` evaluates the opt-out words (F9).
6. Message post by the customer partner updates `last_wa_mail_message_id` (window start).

Unimsg deltas:
- Runs from the **webhook event cron**, never inside the HTTP request (D5). Each `messages[]`/`statuses[]` element is deduped by `(account, msg id[, status])` before processing.
- Identity resolution first (`plan.md` §6.4): `from` is a phone on WhatsApp but a `user_id`/username elsewhere; `contacts[0].profile.name` is the display name.
- Types added: `interactive.button_reply|list_reply`, `unsupported` (placeholder), `context.forwarded`/`frequently_forwarded` (small badge).
- Media fetch failure never drops the message: body + "attachment unavailable" note + retry job (media id lives 7 d).
- Reaction to an unknown wamid is ignored (reference silently falls through to `message_post` with no body — ⚑ it posts an empty message when the target is missing; skip instead).
- Read receipt (§7.5 of the plan) when the thread is open for an agent.
- Mark message `replied` for the parent *template* message (needed by marketing automation; reference does it only in `marketing_automation_whatsapp`).

### F3-b — Channel resolution (`_get_whatsapp_channel_from_identifiers`)
1. Find the **latest template message** to this recipient on this account (`wa_template_id != False`, state not in outgoing/error/cancel) → `related_message = that.mail_message_id` (the chatter log on the document).
2. `responsible_partners = related_record._whatsapp_get_responsible(...)` (record user fields + original author; else creator → writer → account `notify_user_ids`).
3. Search an existing channel: same account, same identifier, newest first; **keep it only if all responsible partners are members** (a different salesperson's document gets its own channel).
4. If none and `create_if_not_found`: create `channel_type=whatsapp` with name `"<sender> (<document name>)"`; members = responsible ∪ customer partner (and the account's notify users if the only responsible is the customer); post "Related <Model>: <link>" as OdooBot in the channel and a note with a link carrying class `o_whatsapp_channel_redirect` + `data-oe-id` on the document; `channel._broadcast(partners)`.
5. Existing partner records get new identifiers (`_update_from_whatsapp_identifiers`).

Same in unimsg; the class becomes `o_unimsg_channel_redirect` and the platform is shown in the channel name suffix when the same partner talks on several platforms.

## F4 — Status callbacks (`_process_statuses`)
`statuses[]` entry `{id, status, recipient_id, errors?}`:
1. Find message by `msg_uid` (sudo); unknown → ignore.
2. Map `failed→error`, `cancelled→cancel`; write state; `_update_message_fetched_seen()` (bus `fetched`/`seen` for `delivered`/`read` on discuss threads).
3. `failed` → `errors[0]` → `_handle_error(code, "code : title")`.
Unimsg: status order guard (`sent < delivered < read`); `failed` details switch; match by `biz_opaque_callback_data` when the wamid is unknown; marketing-automation hook receives the processed recordset (reference returns it for the MA override).

## F5 — Template submit / edit
`button_submit_template` (§10.2). Flow: validate → (media sample upload) → components → create/update → status. Unimsg deltas: rules-based review so `pending` → `approved|rejected` within minutes (poll 5 min + webhook); `rejected` posts `rejected_reason`; editing an approved template re-enters review (max 10 edits/24 h); 250-template and 100-creates/h limits surface as `limit_exceeded`/error text; template **deletion** on unlink is optional and confirmed.

## F6 — Template sync
Account button fetches all pages (limit 200, `paging.next`) → upsert by `wa_template_uid` (existing: `_update_template_from_response`, new: `_create_template_from_response`) → toast. Single-template sync via `GET /{uid}`. Unimsg: after each sync mark templates no longer returned as `deleted` (reference leaves them untouched); keep Odoo-only variable mappings.

## F7 — Template webhooks
`message_template_status_update` `{message_template_id, event, reason|other_info.description}` → status; REJECTED ⇒ chatter note. `message_template_quality_update` `{message_template_id, new_quality_score}` → quality (`UNKNOWN`→`none`). `template_category_update` `{message_template_id, new_category}` → `template_type`. Lookup by `wa_template_uid` with `active_test=False`. Unimsg: payload shapes for the last two are tagged "(verify)" in core — handle missing keys defensively and **log the raw event** in `unimsg.webhook.event` for the P0 fixtures.

## F8 — Onboarding / connection
See `plan.md` §7.1; reference equivalent = fill 7 fields, copy callback URL + verify token to Meta, press **Test Credentials**. Unimsg replaces the manual Meta step with **Register webhook** (core's `subscribed_apps` handshake).

## F9 — Opt-out / opt-in (reference `whatsapp.message.create`)
Every inbound message with a formatted number: normalise body letters; keyword ∈ opt-out list ⇒ `phone.blacklist.add`; any other inbound message ⇒ `phone.blacklist.remove("User has opted in…")`; failures to format are logged and swallowed. Outbound `_check_number_blacklist` blocks sending. Unimsg: configurable Unicode keywords; per-identity `opted_out` for non-phone; optional push to the Public API; core independently answers `131050`.

## F10 — Outbound reaction
User adds a reaction in Discuss on a WA message → previous reaction by the same partner removed (single emoji) → `POST messages {type:reaction, reaction:{message_id, emoji}}` (empty emoji removes) → local reaction stored by super. Error ⇒ `UserError` toast. Unimsg: capability-gated; the response carries the **reacted** wamid (not a new one) — do not store it as `msg_uid`.

## F11 — Server action "Send WhatsApp"
`state=whatsapp` → composer `create({res_ids, res_model, wa_template_id})` → `_send_whatsapp_template(force_send_by_cron=True)` (queue; invalid numbers become error messages instead of raising).

## F12 — 24 h window (reference)
`whatsapp_channel_valid_until = last customer mail message + 24 h`; client disables the composer when expired (timer re-checks at the expiry instant); server `_resend_failed` cancels expired messages; sending a **template** re-opens nothing by itself — the customer must reply. Unimsg: per-account policy (§8.4 of the plan).

## F13 — Housekeeping
GC of delivered messages older than 15 days (kept: outgoing/error/cancel; marketing-automation traces extend retention); unpin idle WA channels (daily, 1000 per run); cron send queue 500 per run. Unimsg adds webhook-event GC and secret rotation cleanup.

## F14 — Marketing automation send (see `50-satellites.md` §50.8)

## F15 — New: health & account events
`account_update` / `phone_number_quality_update` webhooks and the hourly poll update `connection_state`, `quality_rating`, `messaging_limit_tier`; transitions to `DISCONNECTED`/`RED`/restricted post a chatter note on the account and notify `notify_user_ids` via bus; new sends from a disconnected account are held in `outgoing` instead of failing (`133010` is recoverable).
