"""Offline TEST-key server and synthetic machines, never production data."""

import base64
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_der_private_key

from src.licensing.envelope import b64url
from src.licensing.key_format import ALPHABET

FIXTURES = Path(__file__).parent / "fixtures/licensing"
KEYS = json.loads((FIXTURES / "keys_TEST_licence.json").read_text())
FP_A = {p: c * 32 for p, c in zip(("uuid", "disk", "guid", "board"), "1234")}
FP_B = {p: c * 32 for p, c in zip(("uuid", "disk", "guid", "board"), "abcd")}
VM = {"is": False, "vendor": ""}
NOW = 1800000000


def key(body="0101010101010101010"):
    return body + ALPHABET[hashlib.sha256(body.encode("ascii")).digest()[0] & 31]


def sign(payload, kid="test-2026a"):
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    private = load_der_private_key(base64.b64decode(KEYS[kid]["private_pkcs8_b64"]), None)
    return {"payload": b64url(raw), "sig": b64url(private.sign(raw)), "kid": kid}


def lease(fp=FP_A, now=NOW, **extra):
    data = {"aud": "crator", "t": "lease", "v": 1, "kid": "test-2026a", "keyId": "k_TEST00000000", "pcId": "p_TEST00000000", "install": "123e4567-e89b-42d3-a456-426614174000", "fp": fp, "type": "paid", "licensee": "Synthetic School", "issued": now, "serverTime": now, "expires": now + 30 * 86400, "validUntil": None, "updatesUntil": now + 365 * 86400, "seats": 1, "offline": False, "status": "active", "features": {"evaluateAny": True, "exportTemplates": True, "watermark": False, "ai": True}, "demo": None, "templateKey": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=", "blockedVersions": []}
    data.update(extra)
    data.setdefault("seatsUsed", 1)
    data.setdefault("movesLeft", None if data["type"] == "demo" else 2)
    return sign(data)


def cache_lease(root, envelope, fp=FP_A):
    """Seed both files as a successful activation/import would, without networking."""
    from src.licensing.envelope import unb64url
    from src.licensing.store import LicenceStore

    payload = json.loads(unb64url(envelope["payload"]))
    store = LicenceStore(root)
    state = store.load_state(fp, payload["issued"])
    state["lastSeen"] = payload["serverTime"]
    store.write_state(state, fp)
    store.write_lease(envelope)


class FakeServer:
    def __init__(self):
        self.now = NOW
        self.kind = "paid"
        self.status = "active"
        self.error = None
        self.owner = None
        self.moves = 2
        self.overrides = {}
        self.calls = []
        self.bad = False
        self.garbage = False
        self.http_status = None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.calls.append((self.path, body, self.headers.get("User-Agent")))
                error = outer.error
                if self.path == "/v1/activate" and outer.owner and outer.owner != body["fp"]:
                    if not body.get("move"):
                        error = "no_seats"
                    elif outer.moves <= 0:
                        error = "no_moves_left"
                    else:
                        outer.moves -= 1
                if error:
                    response = {"error": error, "message": "Do not trust this text: " + body.get("key", ""), "retryAfter": 12, "movesLeft": outer.moves}
                    status = 409
                elif self.path == "/v1/deactivate":
                    outer.owner = None
                    outer.moves -= 1
                    response, status = {"ok": True, "movesLeft": outer.moves}, 200
                else:
                    outer.owner = body["fp"]
                    demo = {"endsAt": outer.now + 7 * 86400, "startedAt": outer.now, "scansTotal": 10000, "scansLeft": 10000, "vm": False} if outer.kind == "demo" else None
                    envelope = lease(body["fp"], outer.now, type=outer.kind, status=outer.status, demo=demo, install=body["install"], movesLeft=outer.moves if outer.kind == "paid" else None, **outer.overrides)
                    if outer.bad:
                        envelope["sig"] = b64url(b"x" * 64)
                    response, status = {"lease": envelope}, 200
                raw = b"garbage" if outer.garbage else json.dumps(response).encode()
                status = outer.http_status or status
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:" + str(self.http.server_port)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join(timeout=2)
