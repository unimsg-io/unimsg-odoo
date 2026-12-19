# Unimsg

Odoo 18 module that connects Odoo to [unimsg](https://unimsg.io) through its
WhatsApp-Cloud compatible Graph API. Conversations on WhatsApp, Telegram,
Instagram, Bale, Rubika, Eitaa and web chat appear as Discuss channels.

## Setup

1. In unimsg create an App for the channel you want to connect.
2. In Odoo open *Unimsg > Configuration > Accounts* and create an account:
   Graph base URL, App ID/Secret, Business Account ID, Phone number ID, token.
3. Click *Test Credentials*, then *Register Webhook*. The Odoo database must be
   reachable over HTTPS at `/unimsg/webhook`.
4. Synchronize templates, or write new ones and submit them for review.

## Notes

- Requires the `phonenumbers` Python package.
- Does not depend on any `whatsapp*` module.
- Licensed under LGPL-3.
