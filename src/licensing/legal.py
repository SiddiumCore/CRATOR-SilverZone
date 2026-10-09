"""Bundled legal versions and strictly checked, explicit acceptance."""

import re
from functools import lru_cache

from .client import LicenceError
from .telemetry import resource_root

VERSION = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])-[1-9][0-9]{0,2}\Z")


@lru_cache(maxsize=1)
def versions():
    def metadata(name):
        text = (resource_root() / "legal" / f"{name}.md").read_text(encoding="utf-8")
        front = text.split("---", 2)[1]
        return dict(line.split(": ", 1) for line in front.strip().splitlines() if ": " in line)
    terms, privacy = metadata("terms"), metadata("privacy")
    return {"version": terms["version"], "privacyVersion": privacy["version"], "acceptance": terms["acceptance"]}


def checked_terms(value):
    if not isinstance(value, dict) or set(value) != {"version", "privacyVersion", "acceptedAt", "institution"}:
        raise LicenceError("bad_request")
    if any(not isinstance(value.get(name), str) or not VERSION.fullmatch(value[name]) for name in ("version", "privacyVersion")):
        raise LicenceError("bad_request")
    if type(value["acceptedAt"]) is not int or not 0 < value["acceptedAt"] <= 253402300799:
        raise LicenceError("bad_request")
    institution = value["institution"]
    if (
        not isinstance(institution, str) or not institution.strip() or institution != institution.strip()
        or len(institution.encode("utf-16-le", errors="surrogatepass")) // 2 > 120
        or any(ord(char) < 32 or 127 <= ord(char) <= 159 or 0xD800 <= ord(char) <= 0xDFFF for char in institution)
    ):
        raise LicenceError("bad_request")
    return dict(value)


def current_terms(value):
    value = checked_terms(value)
    current = versions()
    if any(value[name] != current[name] for name in ("version", "privacyVersion")):
        raise LicenceError("terms_required")
    return value


def needs_acceptance(state):
    try:
        value = checked_terms((state or {}).get("terms"))
    except LicenceError:
        return True
    return tuple(map(int, value["version"].split("-"))) < tuple(map(int, versions()["acceptance"].split("-")))
