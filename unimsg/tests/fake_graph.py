"""An in-process fake of the unimsg Graph facade, for integration tests.

``MockUnimsgGateway`` replaces the client methods; this module replaces the
*server*, so the real ``UnimsgApi`` (URL building, headers, streaming, error
envelopes) runs against it over HTTP on ``127.0.0.1``. It implements the subset
of ``graph-v1.yaml`` the module calls and the behaviours that matter to the
module:

* the ``Idempotency-Key`` of an accepted send is **replayed** (same key, same
  body: the stored answer, no new message; other body: error ``100``), and an
  error answer **releases** the key, as the gateway does;
* ``fail_next`` makes the next sends answer with a Graph error;
* ``media_unavailable`` makes the next media lookups fail (media retry);
* ``X-Unimsg-Degraded`` can be set to simulate a degraded send.

Usage::

    server = FakeGraphServer().start()
    self.addCleanup(server.stop)
    account.graph_base_url = server.base_url
    with server.enable_requests():   # the client refuses the network in tests
        ...
"""

import hashlib
import json
import threading
from contextlib import contextmanager
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch

SEND_TYPES = {
    "text",
    "image",
    "video",
    "audio",
    "document",
    "sticker",
    "location",
    "contacts",
    "interactive",
    "reaction",
    "template",
}


def graph_error(code, message, details="", status=400):
    """Return ``(status, body)`` of a Graph error envelope."""
    error = {"message": message, "type": "OAuthException", "code": code}
    if details:
        error["error_data"] = {"messaging_product": "whatsapp", "details": details}
    return status, {"error": error}


class FakeGraphServer:
    """Records what the module sends and answers like the unimsg facade."""

    def __init__(self, phone_uid="3001", waba_uid="2001", token="tok_test"):
        self.phone_uid = phone_uid
        self.waba_uid = waba_uid
        self.token = token
        self.sent = []  # {"body", "headers"} of accepted sends
        self.requests = []  # (method, path) of every call
        self.reads = []  # bodies of read receipts
        self.media = {}  # media id -> (bytes, mime)
        self.media_unavailable = 0  # next N media lookups fail
        self.fail_next = []  # [(status, body)] consumed by sends
        self.degraded = ""
        self.subscribed = []
        self.templates = []
        self._idem = {}
        self._counter = 0
        self._lock = threading.Lock()
        self._httpd = None
        self._thread = None

    # ------------------------------------------------------------
    # LIFECYCLE
    # ------------------------------------------------------------

    def start(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):  # silence the test output
                pass

            def _answer(self, status, body, headers=None, raw=None, mime=None):
                payload = raw if raw is not None else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", mime or "application/json")
                self.send_header("Content-Length", str(len(payload)))
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(payload)

            def _handle(self, method):
                length = int(self.headers.get("Content-Length") or 0)
                data = self.rfile.read(length) if length else b""
                with server._lock:
                    status, body, extra = server.dispatch(
                        method, self.path, self.headers, data
                    )
                if isinstance(body, bytes):
                    self._answer(
                        status,
                        None,
                        extra.get("headers"),
                        raw=body,
                        mime=extra.get("mime"),
                    )
                else:
                    self._answer(status, body, extra.get("headers"))

            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._thread.join(timeout=5)
            self._httpd = None

    @property
    def root(self):
        return f"http://127.0.0.1:{self._httpd.server_address[1]}"

    @property
    def base_url(self):
        return f"{self.root}/v20.0"

    @contextmanager
    def enable_requests(self):
        """Let the real ``UnimsgApi`` use the network inside the test."""
        thread = SimpleNamespace()  # no ``testing`` attribute
        with patch(
            "odoo.addons.unimsg.tools.unimsg_api.threading",
            SimpleNamespace(current_thread=lambda: thread),
        ), patch(
            # the test framework's request guard cannot compare a (connect, read)
            # timeout tuple
            "odoo.addons.unimsg.tools.unimsg_api.TIMEOUT",
            30,
        ):
            yield self

    # ------------------------------------------------------------
    # ROUTING
    # ------------------------------------------------------------

    def _next(self, prefix):
        self._counter += 1
        return f"{prefix}{self._counter}"

    def dispatch(self, method, raw_path, headers, data):
        """Return ``(status, body, extra)`` for one request."""
        path = raw_path.split("?")[0]
        parts = [p for p in path.split("/") if p]
        if parts and parts[0].startswith("v") and parts[0][1:2].isdigit():
            parts = parts[1:]
        self.requests.append((method, "/" + "/".join(parts)))
        if parts[:1] == ["media"]:  # signed download URL, bearer required too
            return self._download(parts, headers)
        if headers.get("Authorization") != f"Bearer {self.token}":
            return (*graph_error(190, "Invalid OAuth access token.", status=401), {})
        if len(parts) == 1 and method == "GET":
            return self._get_node(parts[0])
        if len(parts) == 2 and method == "POST" and parts[1] == "messages":
            return self._post_messages(parts[0], headers, data)
        if len(parts) == 2 and method == "POST" and parts[1] == "media":
            return self._post_media(data, headers)
        if len(parts) == 2 and parts[1] == "subscribed_apps":
            return self._subscribed_apps(method, data)
        if len(parts) == 2 and parts[1] == "message_templates":
            return self._templates(method, data)
        return (*graph_error(100, "Unknown path components", status=404), {})

    # ------------------------------------------------------------
    # ROUTES
    # ------------------------------------------------------------

    def _get_node(self, node_id):
        if node_id == self.phone_uid:
            return (
                200,
                {
                    "id": node_id,
                    "verified_name": "Fake",
                    "display_phone_number": "+1 555 0100",
                    "quality_rating": "GREEN",
                    "status": "CONNECTED",
                    "messaging_limit_tier": "TIER_1K",
                },
                {},
            )
        if node_id in self.media:
            if self.media_unavailable > 0:
                self.media_unavailable -= 1
                return (*graph_error(100, "Media is not available", status=404), {})
            content, mime = self.media[node_id]
            return (
                200,
                {
                    "id": node_id,
                    "url": f"{self.root}/v20.0/media/{node_id}",
                    "mime_type": mime,
                    "file_size": len(content),
                    "messaging_product": "whatsapp",
                },
                {},
            )
        return (*graph_error(100, "Unsupported get request.", status=404), {})

    def _download(self, parts, headers):
        if headers.get("Authorization") != f"Bearer {self.token}":
            return (*graph_error(190, "Invalid OAuth access token.", status=401), {})
        content, mime = self.media.get(parts[-1], (b"", "application/octet-stream"))
        return 200, content, {"mime": mime}

    def _post_messages(self, phone_uid, headers, data):
        if phone_uid != self.phone_uid:
            return (*graph_error(100, "Unknown phone number id", status=404), {})
        try:
            body = json.loads(data)
        except ValueError:
            return (*graph_error(100, "The request body is not valid JSON."), {})
        if body.get("status") == "read":
            if not body.get("message_id"):
                return (*graph_error(100, "message_id is required."), {})
            self.reads.append(body)
            return 200, {"success": True}, {}
        if body.get("messaging_product") != "whatsapp" or not body.get("to"):
            return (*graph_error(100, "messaging_product and to are required."), {})
        kind = body.get("type")
        if kind not in SEND_TYPES or not isinstance(body.get(kind), dict):
            return (*graph_error(100, f"The parameter {kind} is required."), {})

        key = headers.get("Idempotency-Key")
        digest = hashlib.sha256(data).hexdigest()
        if key and key in self._idem:
            stored_digest, answer = self._idem[key]
            if stored_digest != digest:
                return (
                    *graph_error(
                        100, "Idempotency-Key reused with a different request body."
                    ),
                    {},
                )
            return 200, answer, {}  # replay: nothing is sent again

        if self.fail_next:
            status, error = self.fail_next.pop(0)
            return status, error, {}  # an error releases the key

        wamid = self._next("wamid.FAKE")
        answer = {
            "messaging_product": "whatsapp",
            "contacts": [{"input": body["to"], "wa_id": body["to"].lstrip("+")}],
            "messages": [{"id": wamid}],
        }
        self.sent.append({"body": body, "headers": dict(headers.items())})
        if key:
            self._idem[key] = (digest, answer)
        extra = (
            {"headers": {"X-Unimsg-Degraded": self.degraded}} if self.degraded else {}
        )
        return 200, answer, extra

    def _post_media(self, data, headers):
        message = message_from_bytes(
            b"Content-Type: " + headers["Content-Type"].encode() + b"\r\n\r\n" + data
        )
        for part in message.walk():
            if part.get_param("name", header="content-disposition") == "file":
                media_id = self._next("MEDIA")
                self.media[media_id] = (
                    part.get_payload(decode=True),
                    part.get_content_type(),
                )
                return 200, {"id": media_id}, {}
        return (*graph_error(100, "file is required."), {})

    def _subscribed_apps(self, method, data):
        if method == "POST":
            body = json.loads(data or b"{}")
            self.subscribed.append(body)
        return 200, {"success": True, "data": self.subscribed}, {}

    def _templates(self, method, data):
        if method == "POST":
            body = json.loads(data)
            template = dict(
                body, id=self._next("TPL"), status="PENDING", category=body["category"]
            )
            self.templates.append(template)
            return 200, {"id": template["id"], "status": "PENDING"}, {}
        return 200, {"data": self.templates, "paging": {}}, {}
