import hashlib
import json
import logging
from http import HTTPStatus

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

MAX_BODY_SIZE = 1024 * 1024  # 1 MiB


class UnimsgWebhook(http.Controller):
    """Callback endpoints of the unimsg Graph API.

    Each account has its own callback URL (``/unimsg/webhook/<key>``), so a
    request is routed to exactly one account and verified with its App secret
    only. The shared ``/unimsg/webhook`` URL is kept for accounts registered
    before per-account URLs existed: there the account is found from the
    WABA/phone ids of the payload and the signature.

    The signature is checked before anything is stored; processing happens in a
    cron (``unimsg.webhook.event``). Answers never reveal whether an account
    exists.
    """

    @http.route(
        "/unimsg/webhook",
        methods=["GET"],
        type="http",
        auth="public",
        csrf=False,
        readonly=True,
    )
    def webhook_verify(self, **kwargs):
        """Answer the ``hub.challenge`` handshake of the shared URL."""
        return self._verify(None, kwargs)

    @http.route(
        "/unimsg/webhook/<string:key>",
        methods=["GET"],
        type="http",
        auth="public",
        csrf=False,
        readonly=True,
    )
    def webhook_verify_account(self, key, **kwargs):
        """Answer the ``hub.challenge`` handshake of one account's URL."""
        account = request.env["unimsg.account"]._find_by_webhook_key(key)
        if not account:
            return request.make_response("", status=HTTPStatus.FORBIDDEN)
        return self._verify(account, kwargs)

    @http.route(
        "/unimsg/webhook", methods=["POST"], type="http", auth="public", csrf=False
    )
    def webhook_receive(self):
        """Verify, store and acknowledge a callback (shared URL)."""
        return self._receive(None)

    @http.route(
        "/unimsg/webhook/<string:key>",
        methods=["POST"],
        type="http",
        auth="public",
        csrf=False,
    )
    def webhook_receive_account(self, key):
        """Verify, store and acknowledge a callback (account URL)."""
        account = request.env["unimsg.account"]._find_by_webhook_key(key)
        if not account:
            return request.make_response("", status=HTTPStatus.FORBIDDEN)
        return self._receive(account)

    def _verify(self, account, kwargs):
        token = kwargs.get("hub.verify_token")
        mode = kwargs.get("hub.mode")
        challenge = kwargs.get("hub.challenge")
        forbidden = request.make_response("", status=HTTPStatus.FORBIDDEN)
        if not (token and mode and challenge) or mode != "subscribe":
            return forbidden
        domain = [("webhook_verify_token", "=", token)]
        if account:
            domain.append(("id", "=", account.id))
        if not request.env["unimsg.account"].sudo().search(domain, limit=1):
            return forbidden
        return request.make_response(challenge, status=HTTPStatus.OK)

    def _receive(self, only_account):
        raw = request.httprequest.get_data(cache=True)
        forbidden = request.make_response("", status=HTTPStatus.FORBIDDEN)
        if len(raw) > MAX_BODY_SIZE:
            return request.make_response("", status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        try:
            data = json.loads(raw)
            entries = data["entry"]
        except (ValueError, KeyError, TypeError):
            return request.make_response("", status=HTTPStatus.BAD_REQUEST)
        signature = request.httprequest.headers.get("X-Hub-Signature-256")
        Account = request.env["unimsg.account"].sudo()
        Event = request.env["unimsg.webhook.event"].sudo()
        created = False
        for entry_index, entry in enumerate(entries):
            waba = entry.get("id")
            for index, change in enumerate(entry.get("changes", [])):
                value = change.get("value") or {}
                if only_account:
                    accounts = only_account.sudo()
                else:
                    phone_id = (value.get("metadata") or {}).get("phone_number_id")
                    domain = [("account_uid", "=", waba)]
                    if phone_id:
                        domain.append(("phone_uid", "=", phone_id))
                    accounts = Account.search(domain)
                account = next(
                    (a for a in accounts if a._check_signature(raw, signature)), None
                )
                if not account:
                    _logger.warning("unimsg webhook rejected (signature or account)")
                    return forbidden
                # one body can carry several entries: the position of the change
                # must include the entry, or the second entry would look like a
                # duplicate of the first (entry 0 keeps the historical key)
                position = f"{entry_index}:{index}" if entry_index else str(index)
                digest = hashlib.sha256(raw + position.encode()).hexdigest()
                if Event._store(account, digest, change.get("field"), value):
                    created = True
                account.last_webhook_at = request.env.cr.now()
        if created:
            request.env.ref("unimsg.ir_cron_process_webhook_events").sudo()._trigger()
        return request.make_json_response({})
