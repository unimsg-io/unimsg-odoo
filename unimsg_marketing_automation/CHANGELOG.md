# Changelog

## 19.0.1.2.1

- Ported to Odoo 19.0: tests use the partner `phone`.

## 18.0.1.0.0

- Running an activity only queues its messages (the send cron delivers them) and is
  wrapped in a savepoint: a failure leaves no half-created messages and every trace ends
  in a state.
- Initial release: unimsg activity type, click/read/reply/bounce triggers,
  campaign statistics, tracked URL buttons and the `/r/<code>/um/<id>` link
  tracker route.
