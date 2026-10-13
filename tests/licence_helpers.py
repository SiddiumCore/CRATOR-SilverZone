"""Offline TEST-key server and synthetic machines, never production data."""

import base64
import hashlib
import json
import threading
import uuid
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
    data = {"aud": "crator", "t": "lease", "v": 1, "kid": "test-2026a", "keyId": "k_TEST00000000", "pcId": "p_TEST00000000", "install": "123e4567-e89b-42d3-a456-426614174000", "fp": fp, "type": "paid", "licensee": "Synthetic School", "issued": now, "serverTime": now, "expires": now + 36500 * 86400, "validUntil": None, "updatesUntil": now + 365 * 86400, "seats": 1, "offline": False, "status": "active", "features": {"evaluateAny": True, "exportTemplates": True, "watermark": False, "ai": True}, "demo": None, "templateKey": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=", "blockedVersions": []}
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
    from telemetry_helpers import shipped_legal

    state["terms"] = {"version": shipped_legal("terms"), "privacyVersion": shipped_legal("privacy"),
                      "acceptedAt": payload["serverTime"], "institution": "TEST School"}
    store.write_state(state, fp)
    store.write_lease(envelope)


class FakeServer:
    def __init__(self):
        self.now = NOW
        self.kind = "paid"
        self.status = "active"
        self.demo_key = "CRTR-" + key()
        self.error = None
        self.owner = None
        self.moves = 2
        self.overrides = {}
        self.calls = []
        self.bad = False
        self.garbage = False
        self.http_status = None
        self.scans_left = 10000
        self.tickets = {}
        self.seals = {}
        self.lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.calls.append((self.path, body, self.headers.get("User-Agent")))
                if "lease" in body:
                    proof = json.loads(base64.urlsafe_b64decode(body["lease"]["payload"] + "=" * (-len(body["lease"]["payload"]) % 4)))
                else:
                    proof = {}
                if self.path == "/v1/demo/start":
                    outer.kind = "demo"
                error = outer.error
                if self.path == "/v1/activate" and outer.owner and outer.owner != body["fp"]:
                    if not body.get("move"):
                        error = "no_seats"
                    else:
                        error = "release_first"
                if error:
                    response = {"error": error, "message": "Do not trust this text: " + body.get("key", ""), "retryAfter": 12, "movesLeft": outer.moves, "scansLeft": outer.scans_left}
                    status = 409
                elif self.path == "/v1/deactivate":
                    outer.owner = None
                    outer.moves -= 1
                    response, status = {"ok": True, "movesLeft": outer.moves}, 200
                elif self.path in ("/v1/demo/ticket", "/v1/demo/seal"):
                    response, status = outer.demo_response(self.path, body)
                else:
                    outer.owner = body["fp"]
                    demo = {"endsAt": outer.now + 7 * 86400, "startedAt": outer.now, "scansTotal": 10000, "scansLeft": outer.scans_left, "vm": False} if outer.kind == "demo" else None
                    envelope = lease(body["fp"], outer.now, type=outer.kind, status=outer.status, demo=demo, install=body["install"], offline=bool(proof), movesLeft=outer.moves if outer.kind == "paid" else None, **outer.overrides)
                    if outer.kind == "demo":
                        payload = json.loads(base64.urlsafe_b64decode(envelope["payload"] + "=" * (-len(envelope["payload"]) % 4)))
                        payload["features"].update(evaluateAny=False, exportTemplates=False, watermark=True)
                        envelope = sign(payload)
                    if outer.bad:
                        envelope["sig"] = b64url(b"x" * 64)
                    response, status = {"lease": envelope}, 200
                    if self.path == "/v1/demo/start":
                        response["key"] = outer.demo_key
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

    def demo_response(self, route, body):
        with self.lock:
            if route.endswith("ticket"):
                if body["count"] > self.scans_left:
                    return {"error": "no_scans_left", "scansLeft": self.scans_left}, 409
                self.scans_left -= body["count"]
                ticket = {"aud": "crator", "v": 1, "t": "ticket", "serverTime": self.now, "ticketId": "t_" + uuid.uuid4().hex[:12],
                          "runId": body["runId"], "keyId": "k_TEST00000000", "pcId": "p_TEST00000000", "granted": body["count"],
                          "expires": self.now + 21600, "scansLeft": self.scans_left, "demoEndsAt": self.now + 7 * 86400}
                self.tickets[ticket["ticketId"]] = ticket
                return {"ticket": sign(ticket)}, 200
            ticket = self.tickets.get(body["ticketId"])
            if not ticket or body["runId"] != ticket["runId"] or body["used"] > ticket["granted"]:
                return {"error": "ticket_mismatch"}, 409
            if body["ticketId"] not in self.seals:
                self.scans_left += ticket["granted"] - body["used"]
                self.seals[body["ticketId"]] = sign({"aud": "crator", "v": 1, "t": "seal", "serverTime": self.now, "sealedAt": self.now,
                    **{k: ticket[k] for k in ("ticketId", "runId", "keyId", "pcId")}, "used": body["used"], "digest": body["digest"]})
            return {"seal": self.seals[body["ticketId"]]}, 200
