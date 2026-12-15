# Unimsg in Marketing Automation

Adds a **Unimsg Message** activity to marketing campaigns.

- Triggers on the message: clicked, not clicked, read, not read, replied, not
  replied, bounced. Read triggers are only offered on platforms that report
  read receipts.
- Url buttons of the template can be **Tracked**: the link goes through the
  link tracker (`/r/<code>/um/<message id>`), which counts the click on the
  campaign.
- A customer reply is matched to the message it answers (reply context first,
  then the latest campaign message sent to the same contact).
- Messages that belong to a campaign are kept by the 15 days clean-up, because
  the campaign statistics are computed from them.
