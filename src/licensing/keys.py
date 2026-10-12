"""Public verification keys only; TEST fixtures never enter a frozen build."""

import json
import os
import sys
from pathlib import Path

from src.runtime_paths import is_packaged

# Production keys, made offline on 12 October 2026. The licence server signs with "lic-2026a"; "lic-2026b" is the
# spare, kept offline by the owner and never uploaded until an emergency switch (no app update needed then).
LICENCE_PUBLIC_KEYS: dict[str, str] = {
    "lic-2026a": "sjUyNzBbksWToCil46CqoDlDNBSA2d5e0ob574Q+15Y=",
    "lic-2026b": "FzSgazNSmhp99f6sfk4wqSkhiA0R1ma5nt63MbRdej4=",
}
# Update signing: current "rel-2026a" and backup "rel-2026b", passphrase-protected on the owner's PC only.
RELEASE_PUBLIC_KEYS: dict[str, str] = {
    "rel-2026a": "dH73ogTj5JVnV61BHNS6Zu2TxwhOnDGS/SStsZaf7Gk=",
    "rel-2026b": "0XbER6IGPgRZgacFw0QGl1q+vqQexRQZXKogIb4eWEQ=",
}


def release_public_keys() -> dict[str, str]:
    keys = dict(RELEASE_PUBLIC_KEYS)
    if not is_packaged() and os.environ.get("CRATOR_RELEASE_TEST_KEYS") == "1":
        fixture = Path(__file__).resolve().parents[2] / "tests/fixtures/licensing/keys_TEST_release.json"
        try:
            data = json.loads(fixture.read_text(encoding="utf-8"))
            keys.update({kid: item["public_raw_b64"] for kid, item in data.items()})
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return keys


def public_keys() -> dict[str, str]:
    keys = dict(LICENCE_PUBLIC_KEYS)
    if not is_packaged() and os.environ.get("CRATOR_LICENCE_TEST_KEYS") == "1":
        fixture = Path(__file__).resolve().parents[2] / "tests/fixtures/licensing/keys_TEST_licence.json"
        try:
            data = json.loads(fixture.read_text(encoding="utf-8"))
            keys.update({kid: item["public_raw_b64"] for kid, item in data.items()})
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return keys
