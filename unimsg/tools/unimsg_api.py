"""Client of the unimsg WhatsApp-Cloud-compatible Graph API.

One :class:`UnimsgApi` instance talks on behalf of one ``unimsg.account``
(= one unimsg App = one channel account). The wire protocol is Meta's, with the
differences documented in ``technical-spec.md`` (no resumable ``/uploads``,
rules-based template review, ``X-Unimsg-Degraded`` header).
"""

import json
import logging
from urllib.parse import urlsplit, urlunsplit

import requests

from odoo import _, modules
from odoo.exceptions import RedirectWarning

from .unimsg_exception import UnimsgError

_logger = logging.getLogger(__name__)

MAX_RESPONSE_SIZE = 10 * 1024 * 1024  # 10 MB, JSON and media downloads
MAX_TEMPLATE_PAGES = 50
TIMEOUT = (10, 30)

TEMPLATE_FIELDS = "name,components,language,status,category,id,quality_score"

SEND_TYPES = (
    "template",
    "text",
    "document",
    "image",
    "audio",
    "video",
    "sticker",
    "reaction",
    "location",
    "contacts",
    "interactive",
)

# Upload limits enforced by the Graph facade (bytes).
MEDIA_LIMITS = {
    "image": 5 * 1024 * 1024,
    "audio": 16 * 1024 * 1024,
    "video": 16 * 1024 * 1024,
    "document": 100 * 1024 * 1024,
}


# Seconds to wait before each new attempt to download an inbound media that was
# unavailable (index = number of attempts already made). The media id of
# unimsg lives seven days.
MEDIA_RETRY_DELAYS = (60, 300, 1800, 7200, 21600)


class ResponseTooLarge(Exception):
    """The body of a response is larger than the limit given to the client."""


def read_capped(res, limit: int):
    """Read the streamed body of ``res`` without ever holding more than ``limit``.

    The declared ``Content-Length`` is checked first, then the bytes actually
    received (a server may lie or not declare anything). On success the body is
    available through ``res.content`` / ``res.json()`` as usual.

    Raises:
        ResponseTooLarge: more than ``limit`` bytes.
    """
    declared = res.headers.get("Content-Length", "")
    if declared.isdigit() and int(declared) > limit:
        res.close()
        raise ResponseTooLarge
    chunks, size = [], 0
    for chunk in res.iter_content(chunk_size=64 * 1024):
        size += len(chunk)
        if size > limit:
            res.close()
            raise ResponseTooLarge
        chunks.append(chunk)
    res._content = b"".join(chunks)
    res._content_consumed = True


class UnimsgApi:
    """Thin client of the Graph facade, bound to one ``unimsg.account``."""

    def __init__(self, account):
        account.ensure_one()
        self.account = account
        self.phone_uid = account.phone_uid
        self.waba_uid = account.account_uid
        self.token = account.sudo().token
        self.base_url = (account.graph_base_url or "").rstrip("/")

    # ------------------------------------------------------------
    # TRANSPORT
    # ------------------------------------------------------------

    def _build_url(self, path_or_url: str, absolute: bool) -> str:
        """Return the URL to call.

        Absolute URLs (``paging.next``, media ``url``) are re-rooted on the
        configured host so the bearer token is never sent anywhere else.
        """
        if not absolute:
            return self.base_url + path_or_url
        target = urlsplit(path_or_url)
        base = urlsplit(self.base_url)
        return urlunsplit(
            (base.scheme, base.netloc, target.path, target.query, target.fragment)
        )

    def _request(
        self,
        method,
        path_or_url,
        *,
        params=None,
        json_body=None,
        data=None,
        files=None,
        headers=None,
        absolute=False,
        max_size=MAX_RESPONSE_SIZE,
    ):
        """Perform a request and return the :class:`requests.Response`.

        The body is streamed and refused beyond ``max_size`` bytes, so an
        oversized answer never fills the memory of the worker.

        Raises:
            UnimsgError: network failure, oversized body or an ``error``
                envelope in the answer.
            RedirectWarning: the account has no token or phone id.
        """
        if modules.module.current_test:
            raise UnimsgError("API requests disabled in testing.")
        if not all([self.token, self.phone_uid, self.base_url]):
            action = self.account.env.ref("unimsg.unimsg_account_action")
            raise RedirectWarning(
                _("To use unimsg configure an account first"),
                action=action.id,
                button_text=_("Configure unimsg account"),
            )
        headers = dict(headers or {})
        headers["Authorization"] = f"Bearer {self.token}"
        url = self._build_url(path_or_url, absolute)
        if json_body is not None:
            data = json.dumps(json_body)
            headers.setdefault("Content-Type", "application/json")
        debug = self.account.debug_logging
        if debug:
            self.account._add_ir_log(
                "Unimsg Api Call",
                f"Type: {method}\nURL: {url}\nData: {data}",
                "__api_requests",
            )
        try:
            res = requests.request(
                method,
                url,
                params=params or {},
                headers=headers,
                data=data,
                files=files,
                timeout=TIMEOUT,
                allow_redirects=False,
                stream=True,
            )
            read_capped(res, max_size)
        except ResponseTooLarge:
            if not res.ok:
                raise UnimsgError(
                    failure_type="network", http_status=res.status_code
                ) from None
            raise UnimsgError(
                _(
                    "The answer of unimsg is larger than the %(limit)s MB allowed.",
                    limit=max_size // (1024 * 1024),
                ),
                failure_type="media",
            ) from None
        except requests.exceptions.RequestException as err:
            raise UnimsgError(failure_type="network") from err

        if debug:
            content_type = res.headers.get("Content-Type", "")
            if content_type.startswith(("application/json", "text/")):
                response_repr = res.text
            else:
                response_repr = (
                    "[Binary Content]\n"
                    f"Content-Type: {content_type or 'application/octet-stream'}\n"
                    f"Size: {len(res.content)} bytes\n"
                )
            self.account._add_ir_log(
                "Unimsg Response",
                f"URL: {url}\nStatus Code: {res.status_code}\n"
                f"Response Text: {response_repr}",
                "__api_requests",
            )

        try:
            body = res.json()
        except ValueError:
            if not res.ok:
                raise UnimsgError(
                    failure_type="network", http_status=res.status_code
                ) from None
            return res
        if isinstance(body, dict) and "error" in body:
            message, code, details = self._prepare_error_response(body)
            raise UnimsgError(
                message,
                error_code=code,
                details=details,
                retry_after=self._retry_after(res),
                http_status=res.status_code,
            )
        return res

    @staticmethod
    def _retry_after(res) -> int:
        value = res.headers.get("Retry-After", "")
        return int(value) if value.isdigit() else 0

    @staticmethod
    def _prepare_error_response(response: dict):
        """Return ``(message, code, details)`` from a Graph error envelope."""
        error = response.get("error")
        if not error:
            return (
                _(
                    "Something went wrong when contacting unimsg, please try again "
                    "later. If this happens frequently, contact support."
                ),
                -1,
                "",
            )
        desc = error.get("message", "")
        if error.get("error_user_title"):
            desc += " - " + error["error_user_title"]
        if error.get("error_user_msg"):
            desc += "\n\n" + error["error_user_msg"]
        code = error.get("code", "unimsg")
        details = (error.get("error_data") or {}).get("details", "")
        return (desc or _("Non-descript Error"), code, details)

    # ------------------------------------------------------------
    # CONNECTION / HEALTH / WEBHOOK
    # ------------------------------------------------------------

    def test_connection(self) -> dict:
        """Check the credentials and return the phone node.

        The enterprise module also opens a resumable upload session to validate
        the app id and the token; unimsg has no such route, the token is
        validated by the read calls themselves.

        Raises:
            UnimsgError: the phone id is not listed on the WABA, or a call fails.
        """
        res = self._request("GET", f"/{self.waba_uid}/phone_numbers")
        phone_ids = [p["id"] for p in res.json().get("data", []) if "id" in p]
        if self.phone_uid not in phone_ids:
            raise UnimsgError(_("Phone number Id is wrong."), failure_type="account")
        return self.get_phone_node()

    def get_phone_node(self) -> dict:
        """Return the phone node with the health fields."""
        fields = (
            "verified_name,display_phone_number,quality_rating,status,"
            "messaging_limit_tier"
        )
        res = self._request("GET", f"/{self.phone_uid}", params={"fields": fields})
        return res.json()

    def register_webhook(self, callback_url: str, verify_token: str, fields: list):
        """Register the callback; unimsg performs the ``hub.challenge`` handshake."""
        payload = {
            "override_callback_uri": callback_url,
            "verify_token": verify_token,
            "subscribed_fields": fields,
        }
        res = self._request(
            "POST", f"/{self.waba_uid}/subscribed_apps", json_body=payload
        )
        return res.json()

    def list_subscriptions(self) -> list:
        """Return the subscriptions of the App."""
        res = self._request("GET", f"/{self.waba_uid}/subscribed_apps")
        return res.json().get("data", [])

    def unregister_webhook(self):
        """Remove the callback registration."""
        res = self._request("DELETE", f"/{self.waba_uid}/subscribed_apps")
        return res.json()

    # ------------------------------------------------------------
    # TEMPLATES
    # ------------------------------------------------------------

    def list_templates(self, fetch_all: bool = True) -> dict:
        """Return ``{"data": [...]}`` with all templates (follows ``paging.next``)."""
        _logger.info("Sync templates for unimsg account %s", self.account.id)
        path = f"/{self.waba_uid}/message_templates"
        params = {"fields": TEMPLATE_FIELDS, "limit": 200}
        result = {"data": []}
        absolute = False
        for _page in range(MAX_TEMPLATE_PAGES):
            res = self._request("GET", path, params=params, absolute=absolute)
            body = res.json()
            result["data"].extend(body.get("data", []))
            next_url = (body.get("paging") or {}).get("next")
            if not (fetch_all and next_url):
                break
            path, params, absolute = next_url, None, True
        return result

    def get_template(self, template_uid: str) -> dict:
        """Return one template."""
        res = self._request(
            "GET", f"/{template_uid}", params={"fields": TEMPLATE_FIELDS}
        )
        return res.json()

    def create_template(self, payload: dict) -> dict:
        """Submit a new template; returns ``{id, status, category}``."""
        res = self._request(
            "POST", f"/{self.waba_uid}/message_templates", json_body=payload
        )
        body = res.json()
        if body.get("id"):
            return {
                "id": str(body["id"]),
                "status": body.get("status", "PENDING"),
                "category": body.get("category"),
            }
        raise UnimsgError(*self._prepare_error_response(body)[:2])

    def update_template(self, template_uid: str, payload: dict) -> bool:
        """Edit an existing template (APPROVED/REJECTED only, 10 edits/24 h)."""
        res = self._request("POST", f"/{template_uid}", json_body=payload)
        body = res.json()
        if body.get("success"):
            return True
        raise UnimsgError(*self._prepare_error_response(body)[:2])

    def delete_template(self, name: str = "", template_uid: str = "") -> bool:
        """Delete a template by name (WABA edge) or by id."""
        if template_uid:
            res = self._request("DELETE", f"/{template_uid}")
        else:
            res = self._request(
                "DELETE",
                f"/{self.waba_uid}/message_templates",
                params={"name": name},
            )
        return bool(res.json().get("success"))

    # ------------------------------------------------------------
    # MESSAGES
    # ------------------------------------------------------------

    def send_message(
        self,
        to: str,
        message_type: str,
        send_vals,
        parent_wamid: str = "",
        idempotency_key: str = "",
        callback_data: str = "",
    ) -> dict:
        """Send a message.

        Args:
            to: recipient (E.164 digits for phone platforms, identifier else).
            message_type: one of :data:`SEND_TYPES`.
            send_vals: content of the ``<message_type>`` key.
            parent_wamid: message id to reply to (``context.message_id``).
            idempotency_key: sent as ``Idempotency-Key``.
            callback_data: echoed as ``biz_opaque_callback_data``.

        Returns:
            ``{"msg_uid", "wa_id", "degraded", "degraded_note"}``.

        Raises:
            UnimsgError: the API refused the message.
        """
        data = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
        }
        if parent_wamid:
            data["context"] = {"message_id": parent_wamid}
        if callback_data:
            data["biz_opaque_callback_data"] = str(callback_data)[:512]
        if message_type in SEND_TYPES:
            data["type"] = message_type
            data[message_type] = send_vals
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        _logger.info(
            "Send %s message from unimsg account %s", message_type, self.account.id
        )
        res = self._request(
            "POST", f"/{self.phone_uid}/messages", json_body=data, headers=headers
        )
        body = res.json()
        if body.get("messages"):
            contacts = body.get("contacts") or [{}]
            degraded = res.headers.get("X-Unimsg-Degraded", "")
            return {
                "msg_uid": body["messages"][0]["id"],
                "wa_id": contacts[0].get("wa_id"),
                "degraded": bool(degraded),
                "degraded_note": degraded,
            }
        raise UnimsgError(*self._prepare_error_response(body)[:2])

    def mark_read(self, wamid: str, typing: bool = False) -> bool:
        """Send a read receipt (and optionally a typing indicator)."""
        data = {
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": wamid,
        }
        if typing:
            data["typing_indicator"] = {"type": "text"}
        res = self._request("POST", f"/{self.phone_uid}/messages", json_body=data)
        return bool(res.json().get("success"))

    # ------------------------------------------------------------
    # MEDIA
    # ------------------------------------------------------------

    def upload_media(self, attachment) -> str:
        """Upload an ``ir.attachment`` and return the media id."""
        files = [("file", (attachment.name, attachment.raw.content, attachment.mimetype))]
        _logger.info(
            "Upload %s media for unimsg account %s",
            attachment.mimetype,
            self.account.id,
        )
        res = self._request(
            "POST",
            f"/{self.phone_uid}/media",
            data={"messaging_product": "whatsapp"},
            files=files,
        )
        body = res.json()
        if body.get("id"):
            return str(body["id"])
        raise UnimsgError(*self._prepare_error_response(body)[:2])

    def upload_template_sample(self, attachment) -> str:
        """Return the handle used as ``example.header_handle[0]`` of a template.

        unimsg has no resumable upload; the media id is used instead
        (technical-spec P0-6).
        """
        return self.upload_media(attachment)

    def get_media(self, media_id: str):
        """Download a media; returns ``(bytes, mime_type)``.

        The URL returned by the first call lives five minutes: fetch at once.
        """
        res = self._request("GET", f"/{media_id}")
        meta = res.json()
        url = meta.get("url")
        if not url:
            raise UnimsgError(
                _("The media has no download URL."), failure_type="network"
            )
        file_res = self._request(
            "GET", url, absolute=True, max_size=MEDIA_LIMITS["document"]
        )
        return file_res.content, meta.get("mime_type") or file_res.headers.get(
            "Content-Type", ""
        )

    def download_sample(self, handle_or_url: str):
        """Download the sample of a template header (media id or URL)."""
        if handle_or_url.startswith(("http://", "https://")):
            res = self._request(
                "GET", handle_or_url, absolute=True, max_size=MEDIA_LIMITS["document"]
            )
            return res.content, res.headers.get("Content-Type", "")
        return self.get_media(handle_or_url)
