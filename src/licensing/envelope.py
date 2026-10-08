"""Verify the original signed bytes, never a re-serialized JSON object."""

import base64
import binascii
import json
import re

from .keys import public_keys


class LicenceVerificationError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def unb64url(value: str) -> bytes:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise LicenceVerificationError("bad_encoding")
    try:
        return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except (ValueError, binascii.Error):
        raise LicenceVerificationError("bad_encoding") from None


def verify(envelope: dict, expected_type: str = "lease", keys: dict | None = None) -> dict:
    if not isinstance(envelope, dict) or not all(isinstance(envelope.get(k), str) for k in ("payload", "sig", "kid")):
        raise LicenceVerificationError("bad_envelope")
    known = public_keys() if keys is None else keys
    if envelope["kid"] not in known:
        raise LicenceVerificationError("unknown_key")
    payload = unb64url(envelope["payload"])
    signature = unb64url(envelope["sig"])
    # Verification runs on the manager's background thread. Avoid loading the
    # crypto backend on the agent's startup path, especially with no file yet.
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(known[envelope["kid"]], validate=True))
        key.verify(signature, payload)
    except (InvalidSignature, ValueError, TypeError, binascii.Error):
        raise LicenceVerificationError("bad_signature") from None
    try:
        data = json.loads(payload)
    except (ValueError, UnicodeError):
        raise LicenceVerificationError("bad_payload") from None
    if not isinstance(data, dict):
        raise LicenceVerificationError("bad_payload")
    if data.get("aud") != "crator":
        raise LicenceVerificationError("wrong_audience")
    if type(data.get("v")) is not int or data["v"] != 1:
        raise LicenceVerificationError("wrong_version")
    if data.get("t") != expected_type:
        raise LicenceVerificationError("wrong_type")
    if expected_type == "lease" and data.get("kid") != envelope["kid"]:
        raise LicenceVerificationError("wrong_key")
    return data
