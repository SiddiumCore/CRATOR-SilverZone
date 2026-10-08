"""The Worker's Crockford key normalization and SHA-256 check character."""

import hashlib
import re

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def normalize_key(raw: str) -> str:
    if not isinstance(raw, str):
        raise ValueError("key_format")
    value = re.sub(r"[\s-]+", "", raw.upper())
    if value.startswith("CRTR"):
        value = value[4:]
    value = value.replace("O", "0").replace("I", "1").replace("L", "1")
    if len(value) != 20 or any(c not in ALPHABET for c in value):
        raise ValueError("key_format")
    if value[-1] != ALPHABET[hashlib.sha256(value[:19].encode("ascii")).digest()[0] & 31]:
        raise ValueError("key_format")
    return value
