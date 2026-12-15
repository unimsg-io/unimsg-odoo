import logging
from datetime import timedelta

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

BATCH = 200


class UnimsgWebhookEvent(models.Model):
    """Raw inbox of the callbacks received from unimsg.

    The controller only verifies the signature and stores the change; a cron
    processes it. unimsg retries for seven days on any non-200 answer, so slow
    work must never happen inside the request.
    """

    _name = "unimsg.webhook.event"
    _description = "Unimsg Webhook Event"
    _order = "id"

    account_id = fields.Many2one(
        "unimsg.account", required=True, ondelete="cascade", index=True
    )
    body_hash = fields.Char(required=True, index=True)
    field = fields.Char()
    payload = fields.Json()
    state = fields.Selection(
        [("new", "New"), ("done", "Done"), ("error", "Error"), ("skipped", "Skipped")],
        default="new",
        required=True,
        index=True,
    )
    error = fields.Text()
    received_at = fields.Datetime(default=fields.Datetime.now)

    _sql_constraints = [
        (
            "account_body_hash_unique",
            "unique(account_id, body_hash)",
            "This callback was already received.",
        ),
    ]

    @api.model
    def _store(self, account, body_hash: str, field: str, value: dict):
        """Store a change unless the same body was already received.

        Returns:
            the new event, or an empty recordset for a duplicate.
        """
        if self.sudo().search_count(
            [("account_id", "=", account.id), ("body_hash", "=", body_hash)]
        ):
            return self.browse()
        return self.sudo().create(
            {
                "account_id": account.id,
                "body_hash": body_hash,
                "field": field,
                "payload": value,
            }
        )

    def _process(self):
        """Process the events, one savepoint each; errors never propagate."""
        for event in self:
            if event.state != "new":
                continue
            try:
                with self.env.cr.savepoint():
                    done = event.account_id._process_webhook_event(
                        event.field, event.payload or {}
                    )
                event.write({"state": "done" if done else "skipped"})
            except Exception as err:  # noqa: BLE001 - keep the queue moving
                _logger.exception("Unimsg webhook event %s failed", event.id)
                event.write({"state": "error", "error": str(err)})

    def action_retry(self):
        """Queue failed or skipped events again (e.g. after fixing the cause)."""
        events = self.filtered(lambda e: e.state in ("error", "skipped"))
        events.write({"state": "new", "error": False})
        if events:
            self.env.ref("unimsg.ir_cron_process_webhook_events").sudo()._trigger()
        return True

    @api.model
    def _cron_process(self):
        """Process pending events (500 per run, re-triggers itself)."""
        events = self.search([("state", "=", "new")], limit=BATCH)
        events._process()
        if len(events) == BATCH:
            self.env.ref("unimsg.ir_cron_process_webhook_events")._trigger()

    @api.autovacuum
    def _gc_webhook_events(self):
        """Keep seven days of processed events and thirty days of errors."""
        now = fields.Datetime.now()
        self.search(
            [
                ("state", "in", ("done", "skipped")),
                ("create_date", "<", now - timedelta(days=7)),
            ]
        ).unlink()
        self.search(
            [("state", "=", "error"), ("create_date", "<", now - timedelta(days=30))]
        ).unlink()
