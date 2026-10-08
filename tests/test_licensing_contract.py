"""Cross-language verification of the fixed CRATOR licence envelopes."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

cryptography = pytest.importorskip(
    "cryptography",
    reason="cryptography is not installed in the CRATOR environment; licence contract verification skipped",
)

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_der_private_key


FIXTURES = Path(__file__).parent / "fixtures" / "licensing"


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def test_fixed_licensing_envelopes_verify_and_tampering_fails() -> None:
    keys = json.loads((FIXTURES / "keys_TEST_licence.json").read_text(encoding="utf-8"))
    envelopes = json.loads((FIXTURES / "envelopes_TEST.json").read_text(encoding="utf-8"))
    public_key = Ed25519PublicKey.from_public_bytes(base64.b64decode(keys["test-2026a"]["public_raw_b64"]))

    assert set(envelopes) == {"lease", "ticket", "seal"}
    for expected_type, envelope in envelopes.items():
        payload = _decode(envelope["payload"])
        signature = _decode(envelope["sig"])
        public_key.verify(signature, payload)
        decoded = json.loads(payload)
        assert decoded["aud"] == "crator"
        assert decoded["t"] == expected_type
        assert decoded["v"] == 1
        assert isinstance(decoded["serverTime"], int)
        if expected_type == "lease":
            assert decoded["seatsUsed"] == 1
            assert decoded["movesLeft"] == 2

        changed = bytearray(payload)
        changed[-1] ^= 1
        with pytest.raises(InvalidSignature):
            public_key.verify(signature, bytes(changed))


@pytest.mark.parametrize("kind", ["lease", "ticket", "seal"])
def test_rotated_key_requires_its_kid_and_rejects_signature_forgery(kind: str) -> None:
    keys = json.loads((FIXTURES / "keys_TEST_licence.json").read_text(encoding="utf-8"))
    payload = json.dumps(
        {"aud": "crator", "t": kind, "v": 1, "serverTime": 1700000000},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    private_key = load_der_private_key(
        base64.b64decode(keys["test-2026b"]["private_pkcs8_b64"]), password=None
    )
    signature = private_key.sign(payload)
    public_keys = {
        kid: Ed25519PublicKey.from_public_bytes(base64.b64decode(value["public_raw_b64"]))
        for kid, value in keys.items()
    }
    public_keys["test-2026b"].verify(signature, payload)
    with pytest.raises(InvalidSignature):
        public_keys["test-2026a"].verify(signature, payload)
    changed = bytearray(signature)
    changed[0] ^= 1
    with pytest.raises(InvalidSignature):
        public_keys["test-2026b"].verify(bytes(changed), payload)
