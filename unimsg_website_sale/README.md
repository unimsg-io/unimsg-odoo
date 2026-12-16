# Unimsg - Website Sale

Choose a unimsg template per website (Settings > Website > Shop - Checkout). When a website
order is confirmed it is queued for sending. The send runs in a savepoint: a failure is logged
and never prevents the order confirmation.

## Abandoned cart

Settings > Website > Shop - Cart: choose an "Abandoned Cart" unimsg template (with
"Follow up abandoned carts" enabled). An hourly cron sends it, in batches of 10, to
carts created after the feature was activated; carts of customers without a phone are
flagged and skipped. The template's portal link opens the cart.
