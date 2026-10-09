"""Synthetic signed release feed served only on loopback."""

import base64
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_der_private_key

from src.licensing.envelope import b64url

KEYS = json.loads((Path(__file__).parent / "fixtures/licensing/keys_TEST_release.json").read_text())
VERSION = "9.1.0"


def manifest(version=VERSION, entitlement="free", kid="test-rel-a", content=b"TEST zip", **extra):
    data = {
        "v": 1, "kid": kid, "version": version, "date": "2026-10-09", "minVersion": "1.0.0",
        "channel": "stable", "entitlement": entitlement, "notes": "TEST release notes\n<escaped text>",
        "assets": [
            {"platform": platform, "name": f"CRATOR-{version}-{platform}.zip", "size": len(content),
             "sha256": hashlib.sha256(content).hexdigest()}
            for platform in ("win-x64", "mac-arm64")
        ],
    }
    data.update(extra)
    return data


def signed(data, signing_kid=None, raw=None):
    raw = raw if raw is not None else json.dumps(data, indent=2).encode("utf-8")
    private = load_der_private_key(base64.b64decode(KEYS[signing_kid or data["kid"]]["private_pkcs8_b64"]), None)
    return raw, b64url(private.sign(raw)).encode("ascii")


class ReleaseServer:
    def __init__(self, data=None, content=b"TEST zip"):
        self.data = data or manifest(content=content)
        self.content = content
        self.requests = []
        self.raw_override = None
        self.signature_override = None
        self.redirect = None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                outer.requests.append(self.path)
                raw, signature = signed(outer.data)
                if self.path.endswith("release.json"):
                    body = outer.raw_override if outer.raw_override is not None else raw
                elif self.path.endswith("release.json.sig"):
                    body = outer.signature_override if outer.signature_override is not None else signature
                else:
                    if outer.redirect:
                        self.send_response(302)
                        self.send_header("Location", outer.redirect)
                        self.end_headers()
                        return
                    body = outer.content
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.02), daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)
