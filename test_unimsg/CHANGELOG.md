# Changelog

## 18.0.1.0.0

- Port of `test_whatsapp` completed: the partner tour (`unimsg_partner_tour`, skipped
  without a headless browser). The gateway mock sends the queue when its block ends.
- First version: test models `unimsg.test.*` and the behaviour tests of the
  unimsg core (composer, discuss channel, message, server actions, template
  phone-field chain, webhook flow).
