"""Exact-byte release signatures and the shared Windows/macOS schema."""

import base64
import json
import re
from datetime import datetime, timedelta, timezone

from .envelope import unb64url
from .keys import release_public_keys

MAX_MANIFEST_BYTES = 64 * 1024
MAX_SIGNATURE_BYTES = 128
MAX_ASSET_BYTES = 2 * 1024 * 1024 * 1024
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
FIELDS = {"v", "kid", "version", "date", "minVersion", "channel", "entitlement", "notes", "assets"}
ASSET_FIELDS = {"platform", "name", "size", "sha256"}
PLATFORMS = {"win-x64", "mac-arm64"}


class ReleaseVerificationError(ValueError):
    pass


def version_tuple(value: str) -> tuple[int, int, int]:
    if not isinstance(value, str) or len(value) > 32 or not VERSION.fullmatch(value):
        raise ReleaseVerificationError("Invalid release version")
    return tuple(int(part) for part in value.split("."))


def release_day_end(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ReleaseVerificationError("Invalid release date")
    try:
        day = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return int((day + timedelta(days=1)).timestamp()) - 1
    except (ValueError, OverflowError):
        raise ReleaseVerificationError("Invalid release date") from None


def _unique_object(pairs):
    value = {}
    for name, item in pairs:
        if name in value:
            raise ReleaseVerificationError("Duplicate manifest field")
        value[name] = item
    return value


def verify_signed_manifest(raw: bytes, signature: bytes, keys: dict | None = None, *, max_bytes=MAX_MANIFEST_BYTES) -> dict:
    if not raw or len(raw) > max_bytes or not signature or len(signature) > MAX_SIGNATURE_BYTES:
        raise ReleaseVerificationError("Manifest or signature size limit exceeded")
    try:
        # Only the key selector is used before verification; all fields remain untrusted.
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        if not isinstance(data, dict) or not isinstance(data.get("kid"), str):
            raise ValueError("Missing signing key")
        known = release_public_keys() if keys is None else keys
        public = known.get(data["kid"])
        if public is None:
            raise ValueError("Unknown signing key")
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public, validate=True))
        key.verify(unb64url(signature.decode("ascii").strip()), raw)
    except Exception as exc:
        raise ReleaseVerificationError("Release signature could not be verified") from exc
    return data


def validate_release(data: dict) -> dict:
    if set(data) != FIELDS or type(data["v"]) is not int or data["v"] != 1:
        raise ReleaseVerificationError("Invalid release fields")
    if not isinstance(data["kid"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", data["kid"]):
        raise ReleaseVerificationError("Invalid signing key id")
    version_tuple(data["version"])
    version_tuple(data["minVersion"])
    if version_tuple(data["minVersion"]) > version_tuple(data["version"]):
        raise ReleaseVerificationError("Minimum version exceeds release version")
    release_day_end(data["date"])
    if data["channel"] != "stable" or data["entitlement"] not in ("free", "paid"):
        raise ReleaseVerificationError("Invalid release channel or entitlement")
    if not isinstance(data["notes"], str) or len(data["notes"]) > 16 * 1024:
        raise ReleaseVerificationError("Invalid release notes")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]", data["notes"]):
        raise ReleaseVerificationError("Unsafe release notes characters")
    assets = data["assets"]
    if not isinstance(assets, list) or not 1 <= len(assets) <= len(PLATFORMS):
        raise ReleaseVerificationError("Invalid release assets")
    platforms = set()
    for asset in assets:
        if not isinstance(asset, dict) or set(asset) != ASSET_FIELDS:
            raise ReleaseVerificationError("Invalid asset fields")
        platform = asset["platform"]
        if not isinstance(platform, str) or platform not in PLATFORMS or platform in platforms:
            raise ReleaseVerificationError("Invalid or duplicate asset platform")
        platforms.add(platform)
        expected = f"CRATOR-{data['version']}-{platform}.zip"
        if asset["name"] != expected:
            raise ReleaseVerificationError("Invalid versioned asset name")
        if type(asset["size"]) is not int or not 0 < asset["size"] <= MAX_ASSET_BYTES:
            raise ReleaseVerificationError("Invalid asset size")
        if not isinstance(asset["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", asset["sha256"]):
            raise ReleaseVerificationError("Invalid asset hash")
    return data


def verify_release(raw: bytes, signature: bytes, keys: dict | None = None) -> dict:
    return validate_release(verify_signed_manifest(raw, signature, keys))
