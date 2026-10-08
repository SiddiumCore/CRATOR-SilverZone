"""Public verification keys only; TEST fixtures never enter a frozen build."""

import json
import os
import sys
from pathlib import Path

LICENCE_PUBLIC_KEYS: dict[str, str] = {}


def public_keys() -> dict[str, str]:
    keys = dict(LICENCE_PUBLIC_KEYS)
    if not getattr(sys, "frozen", False) and os.environ.get("CRATOR_LICENCE_TEST_KEYS") == "1":
        fixture = Path(__file__).resolve().parents[2] / "tests/fixtures/licensing/keys_TEST_licence.json"
        try:
            data = json.loads(fixture.read_text(encoding="utf-8"))
            keys.update({kid: item["public_raw_b64"] for kid, item in data.items()})
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return keys
