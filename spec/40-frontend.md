# 40 — Front-end (Odoo 18 mail/Discuss framework)

Source: `enterprise/whatsapp/static/src/**` + `static/tests/**` (every file read). Rule for every row: **`channel_type === 'whatsapp'` → `channel_type === 'unimsg'`**, and anything WhatsApp-specific (icon, texts, 24 h window, single attachment) becomes **platform-aware** through `thread.unimsg_platform` and a small static table `PLATFORMS` (`static/src/core/common/platforms.js`, same data as `unimsg.platform`).

```js
// static/src/core/common/platforms.js  (mirrors data/unimsg_platform_data.xml)
export const PLATFORMS = {
  whatsapp:  { label: "WhatsApp",  icon: "fa fa-whatsapp",  color: "text-success", maxAttachments: 1, window: true,  reactions: true  },
  telegram:  { label: "Telegram",  icon: "fa fa-telegram",  color: "text-info",    maxAttachments: 1, window: false, reactions: true  }, // verified: fa-telegram/instagram/whatsapp/comments exist in odoo/addons/web/static/src/libs/fontawesome/css/font-awesome.css (FA 4.7)
  instagram: { label: "Instagram", icon: "fa fa-instagram", color: "text-danger",  maxAttachments: 1, window: false, reactions: true  },
  bale:      { label: "Bale",      svg: "unimsg/static/img/bale.svg",   maxAttachments: 1, window: false, reactions: true  },
  rubika:    { label: "Rubika",    svg: "unimsg/static/img/rubika.svg", maxAttachments: 1, window: false, reactions: true  },
  eitaa:     { label: "Eitaa",     svg: "unimsg/static/img/eitaa.svg",  maxAttachments: 1, window: false, reactions: false },
  webchat:   { label: "Live chat", icon: "fa fa-comments",  color: "text-primary", maxAttachments: 1, window: false, reactions: false },
};
```
`maxAttachments: 1` everywhere because each Graph message carries a single media object; revisit per platform later.

## 40.1 JavaScript files

| Reference file | What it does (verified) | Unimsg port |
|---|---|---|
| `chatter/web/chatter_patch.js` (+xml) | `Chatter.sendWhatsapp()`: opens an `ir.actions.act_window` dialog on `whatsapp.composer` with `context {active_model, active_id}`; after close refetches new messages; when the record is unsaved it stores `onThreadCreated` and calls `props.saveRecord()` first. XML adds a `btn btn-secondary` "WhatsApp" button (hotkey `shift+w`) before the activity button when `state.thread.canSendWhatsapp` | `sendUnimsg()`, button label "Unimsg"; hotkey `shift+u`; XML extension target `o-mail-Chatter-activity` |
| `components/phone_field/phone_field.js` (+xml) | patches `PhoneField`, `phoneField`, `formPhoneField`: adds component `SendWhatsAppButton` and prop `enableWhatsAppButton` (default `true`, option `enable_whatsapp`, listed in `supportedOptions`); XML appends the button after the phone link when the value is non-empty (list: after `<a>`, form: inside `.o_phone_content`) | option `enable_unimsg`; button shows the platform icon of the *default* account |
| `components/whatsapp_button/whatsapp_button.js` (+xml) | OWL component: `<a href="whatsapp:<number>" class="o_field_phone_whatsapp">` with `fa-whatsapp`; `onClick` saves the record, then `doAction(act_window composer, target=new, context {…user.context, active_model, active_id, default_phone})`; on close reloads the record | same; `unimsg:` href removed (keep `href="#"`), `default_phone` kept |
| `components/whatsapp_variables_text_field/*` | field widget `whatsapp_text_variables` (extends `TextField`): button "+ variable" appends `{{n+1}}` at the cursor (n = max existing index), max **10** (tooltip "You can set a maximum of 10 variables." closes after 2.6 s), then dispatches `input` + `keydown Enter` to commit and restores the cursor | widget `unimsg_text_variables`; limit read from the platform table |
| `core/common/composer_model_patch.js` | `Object.assign(Composer.prototype, "whatsapp_composer_model", {threadExpired:false})` (**⚑ the second arg is a string; `Object.assign` treats it as a source — the property still lands because of the third argument, but use `patch(Composer.prototype, {...})`**) | `patch` |
| `core/common/composer_patch.js` (+xml) | `setup`: `useEffect` on `thread.whatsapp_channel_valid_until` → `checkComposerDisabled()` and a timeout cleared on destroy; `placeholder`: when thread WA and inactive and `composer.threadExpired` → "Can't send message as it has been 24 hours since the last message of the User."; `checkComposerDisabled`: `delta = validUntil.ts - now` ⇒ `state.active=false/threadExpired=true` or schedule the next check at `delta`; `hasSendButtonNonEditing` false when inactive; `isSendButtonDisabled` OR inactive; `onDropFile`/`onPaste` → `processFileUploading`: for WA, block when the composer already has an attachment or >1 file (warning "Only one attachment is allowed for each message"). XML: replace `root` of `Composer.actions`, `quickActions`, `extraActions` with an empty node when WA & inactive; `Composer.attachFiles`: `multiUpload` false for WA and button disabled when one attachment exists | same, gated by `PLATFORMS[platform].window` and `unimsg_channel_valid_until`; `maxAttachments` from the table; placeholder text uses `window_hours` from the thread |
| `core/common/message_model_patch.js` | `Message.editable` false in WA threads; `canReplyTo(thread)` also requires `!thread.composer.threadExpired` | same |
| `core/common/message_patch.js` (+xml) | `showSeenIndicator` suppressed when `whatsappStatus === 'error'`; `onClick`: links with class `o_whatsapp_channel_redirect` → get/fetch thread, **add self as member through `discuss.channel.add_members`** if needed, open it; `getWhatsappStatusClass()` (text-warning outgoing, text-success sent/delivered/read/replied/received, text-danger error/bounced/cancel, else muted) and `getWhatsappStatusTitle()` (nine translated sentences). XML: in `.o-mail-Message-header`, for `message_type === 'whatsapp_message'` a `fa-whatsapp` span with the class/title | `getUnimsgStatusClass/Title`; icon from the platform; **+** `degraded` state: `fa-exclamation-triangle` + title "Delivered as plain text on this channel"; `o_unimsg_channel_redirect` |
| `core/common/store_service_patch.js` | `getMessagePostParams`: for WA threads `post_data.message_type = "whatsapp_message"`; `openWhatsAppChannel(id, name)`: inserts a Thread record, sets a dummy `avatarCacheKey`, if not a member → `orm.call('discuss.channel','whatsapp_channel_join_and_pin',[[id]])` and `store.insert(result)`, else pin if unpinned; `thread.open()` | `message_type: "unimsg_message"`, `openUnimsgChannel` |
| `core/common/thread_model_patch.js` | `importantCounter` = member unread or needaction; `autoOpenChatWindowOnNewMessage` true; `canLeave` false; `canUnpin` only when counter is 0; `avatarUrl` = correspondent's avatar; `isChatChannel` true; `whatsappChannelValidUntilDatetime` luxon from string | same; getter `unimsgChannelValidUntilDatetime`; `autoOpenChatWindowOnNewMessage` **configurable** (per-user setting) because with seven platforms it becomes noisy |
| `core/common/thread_patch.js` | `isSquashed` false when the previous message has `whatsappStatus === 'error'` | same |
| `core/common/chat_window_patch.xml` | `ThreadIcon` in the chat-window header for WA threads with a correspondent | same |
| `core/common/im_status_patch.xml` | `fa-whatsapp text-success` badge ("WhatsApp User") on the member that is the WA contact | per-platform badge |
| `core/common/thread_icon_patch.xml` | `<div class="fa fa-whatsapp text-success" title="WhatsApp"/>` inside `.o-mail-ThreadIcon` for WA threads | platform icon: `<i t-att-class="icon.class"/>` or `<img src=svg class="o-unimsg-icon">`; title = platform label |
| `core/public_web/discuss_app_model_patch.js` | `DiscussApp.new` adds `res.whatsapp = {extraClass, icon:"fa fa-whatsapp", id:"whatsapp", name:"WhatsApp", hideWhenEmpty:true, canView:false, canAdd:true, addTitle:"Search WhatsApp Channel", serverStateKey:"is_discuss_sidebar_category_whatsapp_open", sequence:20}`; instance field `whatsapp = Record.one("DiscussAppCategory")` | category id `unimsg`, label "Unimsg", icon `fa fa-comments`, `serverStateKey: is_discuss_sidebar_category_unimsg_open`, `addTitle: "Search conversation"` (sequence 20) |
| `core/public_web/messaging_menu_patch.js` | `MessagingMenu.tabs` pushes a WhatsApp tab when any thread has `channel_type === 'whatsapp'`; `displayStartConversation` hidden on that tab; registers `ThreadIcon` component | tab "Unimsg" (`id: "unimsg"`) |
| `core/public_web/thread_model_patch.js` | `_computeDiscussAppCategory`: WA threads → `store.discuss.whatsapp` | `store.discuss.unimsg` |
| `core/web/channel_member_list_patch.js` | `canOpenChatWith(member)` false for the WA partner | same |
| `core/web/channel_selector_patch.js` | in the "add" box of the WA category: `searchRead('discuss.channel', [channel_type=whatsapp, name ilike term], ['name'], limit 10)`; "No results found" placeholder; `onSelect` → `store.openWhatsAppChannel` | same with `unimsg`; add platform filter chips |
| `core/web/discuss_app_category_model_patch.js` | `sortThreads` for the WA category: `compareDatetime(t2.lastInterestDt, t1.lastInterestDt) || t2.id - t1.id` (most recent first) | same |
| `core/web/discuss_sidebar_category_item_patch.xml` | add `or thread.channel_type === 'whatsapp'` to the `t-if` of the `ThreadIcon` in the sidebar item | same |
| `core/web/messaging_menu_patch.xml` (+`.scss`) | search box for the WA tab; "Search WhatsApp Channel" button; small `ThreadIcon` overlay on the avatar of WA notifications (`.o-mail-whatsapp-threadIcon` = `$font-size-lg`) | same, class `o-mail-unimsg-threadIcon` |
| `discuss/core/common/thread_model_patch.js` (+d.ts) | `setup`: `whatsapp_partner_id = Record.one("Persona")`, computed `whatsappMember` (channel member whose persona is the partner); `_computeOfflineMembers` excludes the WA partner; `computeCorrespondent` falls back to `whatsappMember`; `hasMemberList` true | `unimsg_partner_id`, `unimsgMember` |
| `discuss/core/common/channel_member_list_patch.xml` | adds a "WhatsApp User" section after offline members using `discuss.ChannelMemberList.section` | "Contact" section (platform-neutral label) |
| `views/whatsapp_channel_list/*` | `listView` with custom controller: `openRecord` opens the Discuss thread (`Thread.getOrFetch`) instead of the form; registered as `views` key `whatsapp.discuss_channel_list` | `unimsg.discuss_channel_list` |
| `scss/whatsapp_preview(.dark).scss` | preview bubble classes `o_whatsapp_preview`, `o_whatsapp_message`, `o_whatsapp_message_link`, `o_whatsapp_btn` (40 + 29 lines) | own styles (do not copy artwork), dark-mode file, **RTL**: logical properties (`ps-`, `pe-`, `start-0`) and `dir="auto"` on the body |
| `static/src/**/@types/*.d.ts` | declarations of `Message.whatsappStatus`, `DiscussApp.whatsapp`, `Thread.whatsapp_partner_id/whatsappMember` | same for `unimsg*` (+ `unimsgDegraded`, `unimsg_platform`) |

## 40.2 Store fields pushed from Python (`_to_store`)

| Record | Fields | Source |
|---|---|---|
| `discuss.channel` (type `unimsg`) | `unimsg_channel_valid_until`, `unimsg_partner_id` (id only), `unimsg_platform`, `unimsg_account_id` (id), `unimsg_window_enforced` | `discuss_channel._to_store` |
| `mail.message` (type `unimsg_message`) | `unimsgStatus`, `unimsgDegraded` | `mail_message._to_store` |
| thread (`request_list`) | `canSendUnimsg` | `mail_thread._thread_to_store` |
| `res.users.settings` | `is_discuss_sidebar_category_unimsg_open` | settings field |

Bus events reused: `discuss.channel.member/seen|fetched` (status updates), `discuss.channel/unpin`, store insert with `unimsg_channel_valid_until` on each customer message.

## 40.3 RPC / server contract used by the client

| Call | Where |
|---|---|
| `orm.call('discuss.channel','unimsg_channel_join_and_pin',[[id]])` | `store.openUnimsgChannel` |
| `orm.call('discuss.channel','add_members',[[id]],{partner_ids:[selfId]})` | message redirect link |
| `orm.searchRead('discuss.channel', domain, ['name'], {limit:10})` | channel selector |
| `doAction({res_model:'unimsg.composer', context:{active_model, active_id, default_phone?}})` | chatter/phone button |
| `POST /mail/message/post` with `message_type=unimsg_message` | composer send (via `getMessagePostParams`) |

## 40.4 Mobile / RTL / a11y requirements (skills `mobile-web`, `rtl-i18n`)
- Message text containers `dir="auto"`; Persian digits are **not** rewritten.
- Composer disabled state is conveyed by placeholder text + `aria-disabled`, not only by colour.
- Icons carry `title` + `aria-label` (as the reference does); status colours get a text alternative.
- Preview bubble uses logical CSS properties so it mirrors in RTL locales.

## 40.5 Hoot tests to port (`static/tests/*.test.js`)
Helpers: `whatsapp_test_helpers.js` exports `defineWhatsAppModels()` = `mailModels + DiscussChannel, MailMessage, MailThread, ResUsersSettings, WhatsAppComposer, WhatsAppMessage, WhatsAppTemplate` (mock server models that re-implement `_to_store`, `whatsapp_channel_join_and_pin`, `_types_allowing_seen_infos`, `canSendWhatsapp = approved template exists`). Port as `unimsg_test_helpers.js` with a `platform` parameter on the channel factory.

| File | Tests (27) → add per-platform variant where noted |
|---|---|
| `chat_window_patch` | thread icon in chat windows (×platform) |
| `chatter_patch` | composer dialog opens from the chatter button |
| `composer_patch` | single attachment: allow only one, block after paste, after drag/drop, multi drop, multi paste; disabled composer re-enabled after a customer message; channel commands still allowed |
| `discuss_patch` | topbar rendering; invite users; contact shown in member list; mobile category present |
| `discuss_sidebar_patch` | join from "add"; unpin by cross icon; unread counter; sort by last activity; avatar of the contact |
| `message_patch` | no edit/delete/reaction buttons (⚑ the reference test says "Add Reactions" is hidden although the server supports reactions — decide per platform, D14); error rendering; redirect link opens channel; seen indicators allowed / suppressed on error; template icon; no Reply when expired |
| `messaging_menu_patch` | notification items have the thread icon and unread counters |
| **new** | platform without window never disables composer; `degraded` icon; Persian text renders `dir=auto`; category label/icon per platform |
