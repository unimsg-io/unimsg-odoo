# 60 — Test matrix

Reference inventory (counts = `def test_*` found by grep): `whatsapp/tests` 55 tests in 5 files (+`common.py` 933 lines, `template_data.py` 166 lines); `test_whatsapp/tests` 33 tests in 7 files (`test_tour.py` = 1 browser tour); `whatsapp_identifiers/tests` 8; `whatsapp_event/tests` 11; `marketing_automation_whatsapp/tests` 6; hoot (`whatsapp/static/tests`) 27. **Total ≈ 140.**
Plan for unimsg: port every behaviour test, replace BSUID tests with identity tests, add platform/degradation/error-classification tests. Test tags: `/unimsg`, `/unimsg_<bridge>`, `post_install -at_install` for tours.

## 60.1 Test harness (port of `tests/common.py`)

| Reference helper | What it does | Unimsg equivalent |
|---|---|---|
| `MockOutgoingWhatsApp.mockWhatsappGateway(exp_json_data)` | context manager; patches `WhatsAppApi._get_all_template` (returns `template_data`), `_get_template_data`, `_get_whatsapp_document` (document store), `_upload_demo_document` (returns a fixed handle), `_upload_whatsapp_document`, `_send_whatsapp_to_identifier` (fake `msg_uid = test_wa_<time>`, records `send_vals` and recipients), `_submit_template_new` (optionally asserts the JSON, returns `PENDING`), `_get_header_data_from_handle`; wraps `Partner.create` and `WhatsAppMessage.create` to remember records created | `mockUnimsgGateway()` patching `UnimsgApi.{list_templates,get_template,get_media,upload_media,upload_template_sample,send_message,create_template,update_template,download_sample,mark_read,test_connection,register_webhook}`; the fake `send_message` can be programmed with **responses/exceptions per call** (`UnimsgError(code=131047,…)`, `degraded=True`) |
| `patchWhatsappCronTrigger()` | makes `ir.cron._trigger` run the send cron immediately for the WA queue | `patchUnimsgCronTrigger()` for the send queue **and** the webhook-event cron |
| `MockIncomingWhatsApp._get_message_signature`, `_receive_message_update`, `_receive_template_update`, `_receive_whatsapp_message(account, body, sender_phone_number, message_type text/audio/image, additional_message_values, content_values, sender_name, sender_bsuid)` | builds Meta envelopes, signs with the account's app secret, `url_open('/whatsapp/webhook/')` | same builders, **+ `platform` and `identifier` args, `interactive`/`reaction`/`location`/`contacts`/`unsupported` types**, **`replay_signature_with_previous_secret`**; because processing is queued (D5) every helper ends with `self.env['unimsg.webhook.event']._cron_process()` (or the patched trigger) before asserting |
| `WhatsAppCase` (`_add_button_to_template`, `_wa_composer_form` — drives a `Form` over the composer incl. free text, `_find_sent_wa_wuid`, `_find_wa_msg_wnumber/_wrecord`, `_assertWAMessage(status, failure_type, …)`, `_find_wa_discuss_channel`, `_assertWADiscussChannel(wa_msg_count, msg_count, …)`) | assertion helpers | same names with `unimsg` |
| `WhatsAppCommon(MailCommon, WhatsAppCase)` (`setUpClass`) | companies, users (portal/internal/WA admin/share users), 2 accounts, partners with numbers per country, base templates from `template_data` | + accounts for each platform (fake ids), identities |
| `template_data.py` | Meta `message_templates` response with 6 templates: `test_simple_text`, `test_dynamic_header_with_dynamic_body`, `test_location_header`, `test_image_header`, `test_dynamic_header_body_button`, `test_red_quality` | rewrite from **real P0 fixtures** (`quality_score.score = "UNKNOWN"` everywhere, no red quality; a *red* test becomes a **paused** test) |
| `test_whatsapp/tests/common.py` | `WhatsAppCommon` + test-model records (`whatsapp.test.base`…) | `test_unimsg` |
| **new** | | `FakeGraphServer` (werkzeug WSGI app implementing the subset of `graph-v1.yaml` we call, validating request bodies against the pinned schemas) used by `HttpCase` integration tests instead of method patches |

## 60.2 Reference tests → unimsg tests

Status column: **P** = port as is, **A** = port with adaptation, **R** = replace, **N** = new.

### `whatsapp/tests` (55)
| File | Tests | Plan |
|---|---|---|
| `test_discuss_channel.py` (6) | `test_gc_whatsapp_inactive` (unpin idle) · `test_post_with_audio_attachment` (split text/audio) · `test_post_with_outbound` · `test_post_with_url_body_cleanup_for_duplicated_urls` · `test_post_with_whatsapp_inbound_msg_uid` · `test_parent_msg_reciever` | **A**: audio split only on platforms with `max_attachments == 1`; URL cleanup for plain-text platforms; add `test_post_on_platform_without_window` |
| `test_phone_format.py` (1) | `test_phone_format` (formats incl. leading zeros, Italian) | **P** + Persian digits case |
| `test_security.py` (10) | `test_account_access`, `test_account_defaults`, `test_signature_verification`, `test_member_creation`, `test_message_signup_token`, `test_tpl_create`, `test_tpl_read_allowed_users`, `test_tpl_phone_field_update`, `test_tpl_safe_field_access`, `test_tpl_update_wa_admin` | **P**; signature test extended: wrong secret, truncated header, previous-secret grace, body > 1 MiB, unknown WABA/phone ⇒ generic 403 |
| `test_whatsapp_composer.py` (13) | internals: `assert_initial_data`, `composer_check_user_number`, `free_text_on_template_change`, `free_text_variables_ordering`, `free_text_with_10_body_variables`, `number_on_template_change`, `number_validation`, `tpl_button`, `tpl_button_placeholder_validation`, `variable_evaluation`; preview: `composer_preview`, `…_with_10_body_variables`; usage: `composer_template_send_user_access` | **P/A**: same fixed free-text fields; `free_text_json` shape asserted unchanged |
| `test_whatsapp_message.py` (2) | `test_gc_whatsapp_messages`, `test_resend_message` | **P** (+ `retry_after` case) |
| `test_whatsapp_template.py` (23) | commons: `button`, `create_existing_name_no_account`, `content_dynamic`, `content_validation`, `format_markup_underscore_handling`, `header_type_attachment`, `header_type_attachment_validation`, `header_type_dynamic_text`, `header_type_location`, `header_variables_update`, `submit_with_10_body_variables`; form: `button_format`, `header_onchange`, `model_update`, `variables_new_mode`; internals: `copy_attachments`, `copy_variables`; preview: `template_preview`; sync: `synchronize_archived`, `…without_existing_template_from_account`, `…with_existing_template_from_account`, `…with_existing_template_from_template_individual`, `update_webhook` | **A**: submit payload asserted against `TemplateInput` schema; media header handle = media id; sync uses fixtures; `update_webhook` covers status/category/quality events; **N**: `test_template_degraded_preview`, `test_template_poll_pending`, `test_template_limit_exceeded` |

### `test_whatsapp/tests` (33)
| File | Tests | Plan |
|---|---|---|
| `test_discuss_channel.py` (5) | `channel_info_link`, `channel_info_link_noname`, `channel_validity_date`, `message_reaction`, `receiving_unformatted_number` | **A** (validity: policy off/warn/enforce; reaction: capability gate; unformatted number: Persian digits, `0912…` without country ⇒ identity kind `phone` but unresolved country) |
| `test_tour.py` (1) | `test_whatsapp_partner_tour` (partner → chats smart button → Discuss) | **A** |
| `test_whatsapp_composer.py` (9) | `assert_initial_data`, `tpl_base`, `tpl_base_rendering`, `…_datetime`, `…_selection`, `tpl_header_attachments`, `tpl_header_report_resend`, `tpl_header_various`, `send_duplicates` | **P** |
| `test_whatsapp_discuss.py` | empty class | skip |
| `test_whatsapp_message.py` (8) | `assert_initial_values`, `blacklist_enforcement_cross_country`, `message_values_from_composer`, `…from_receive_new_number`, `…from_receive_partner`, `…from_forwarded_message`, `receive_attachment`, `send_as_public_user` | **A** (+ opt-out keywords in Persian) |
| `test_whatsapp_server_actions.py` (2) | `action_whatsapp`, `compute_wa_template_id` | **P** |
| `test_whatsapp_template.py` (1) | `template_phone_field_chain` | **P** |
| `test_whatsapp_webhook_flow.py` (7) | `blocklist_message`, `conversation_match`, `conversation_match_multi_user`, `…multi_account`, `…multi_account_same_waba`, `receive_no_document`, `responsible_with_template` | **A**: `multi_account_same_waba` must prove the HMAC is verified against the **right** account (reference verifies with the first account of the WABA); webhook requests become two-step (POST → event cron) |

### `whatsapp_identifiers/tests` (8) → identity tests (**R**)
`bsuid_is_scoped_per_account` → `identity_scoped_per_account`; `channel_found_by_wa_id_when_number_format_mismatches` → `channel_found_by_identity_when_format_differs`; `receive_creates_partner_and_channel`; `receive_reuses_existing_channel`; `receive_updates_partner_bsuid` → `receive_updates_identity`; `reply_uses_correct_recipient` (phone vs user_id vs username per platform); `same_bsuid_on_two_partners_does_not_crash` → `same_identifier_on_two_partners`; `status_associates_bsuid_with_outbound` → `status_associates_wa_id_with_outbound`.

### `whatsapp_event/tests` (11) — **P** for `unimsg_event`
`assert_initial_values`, `event_type`, `whatsapp_schedule`, `…fail_global_composer`, `…fail_global_no_registrations`, `…fail_global_template_draft`, `…fail_global_template_removed`, `…fail_registration_composer`, `…fail_registration_template_draft`, `…fail_registration_template_removed`, `event_employe_no_access_error_unapproved_whatsapp_template`.

### `marketing_automation_whatsapp/tests` (6) — **A**
`test_detect_responses`, `test_tracked_button`, `test_wa_template_button_component_tracking`, `test_process_whatsapp_message_with_multiple_traces`, `test_bounce_status_for_message_with_multiple_traces`, `test_statistics_aggregation`. Add: `test_gc_keeps_traced_messages` (D16), `test_rate_limit_is_not_a_bounce`, `test_read_trigger_hidden_on_unsupported_platform`.

### Other satellites without tests in the reference
`whatsapp_sale/account/payment/delivery/website_sale/hr_referral/pos` have **no** tests. We add one smoke test each: bridge installs, safe-field hook returns the documented set, demo template validates (`_check_*` constraints), entry point opens the composer (and for POS: `action_sent_receipt_on_whatsapp` creates the message; invoice template constraint uses the invoice template — regression test for the reference defect).

### Hoot (27) — see `40-frontend.md` §40.5.

## 60.3 New tests (no reference)

| Area | Test |
|---|---|
| Transport | request payload for every message type validates against the pinned `graph-v1.yaml` schemas; `Authorization` header only; no token in logs/URLs; `Idempotency-Key` stable across retries; `X-Unimsg-Degraded` sets `degraded`; `Retry-After` honoured; `testing` guard raises |
| Errors | table-driven `classify(code, details)` over every code in `plan.md` §7.6 and every `131026` detail |
| Webhook | duplicate body ⇒ one event; ordering (`delivered` before `sent` ignored); event for another account ignored; 7-day retry replay is idempotent; oversized body; invalid JSON; `GET` handshake success/failure; secret rotation (current/previous/neither) |
| Inbound types | text, interactive reply, image/audio/video/document/sticker with media failure, location, contacts, reaction (known/unknown target), `unsupported`, forwarded |
| Window | policy `off/warn/enforce` × platform × expired/valid; template re-opens conversation after customer reply only |
| Identity | phone / `user_id` / username on the 7 platforms; Persian digits; two platforms same partner; opt-out per identity |
| Templates | rules-based review: submit → poll → approved; edit limit message; deletion; `fa` language |
| Security | non-admin cannot read `token/app_secret/public_api_key`; company rule; webhook cannot create records without valid HMAC; SSRF: `graph_base_url` must be https and not a private address (configurable allow-list) |
| Coexistence | module loaded together with enterprise `whatsapp` ⇒ both channel types can be created (`group_public_id_check`); no duplicate `ir.model.data`/route clashes |
| Performance | webhook handler < 50 ms (no processing inline); 500-message cron batch; GC of 100 k rows |
| Contract (P0) | `FakeGraphServer` vs real dev App: same fixtures pass against both |
