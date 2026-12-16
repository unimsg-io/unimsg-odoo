# Unimsg Calendar

Send unimsg messages as event reminders.

Adds the *Unimsg Message* alarm type to calendar alarms. The alarm uses an
approved `unimsg.template` on `calendar.attendee`; the reminders are queued by
the calendar alarm cron and sent by the unimsg send cron.
