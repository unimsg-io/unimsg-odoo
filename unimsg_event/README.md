# Unimsg Events

Lets event communication schedulers (per event and per event type) send a
Unimsg template to attendees. Only approved templates on
`event.registration` can be picked; the template needs a phone field.

Demo templates (Event Ticket, Event Reminder) ship without an account: use
the list action "Set up demo templates (events)" on Unimsg templates to bind
them to the first account, then submit them.

The Event Reminder uses a location header, which is native on WhatsApp only;
other platforms receive the venue as a text line.
