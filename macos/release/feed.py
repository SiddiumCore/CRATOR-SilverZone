"""The public signed release feed (release.json) and adding the Mac asset to it.

Windows and Mac share one feed per version in SiddiumCore/CRATOR-releases. When Windows has
already published a version, the Mac build keeps every field Windows relies on (date, minimum
version, entitlement, notes and the Windows asset) and only adds its own asset; the owner then
re-signs the feed with the release key and uploads it with the Mac ZIPs.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from src.licensing.releases import validate_release, verify_release

RELEASES = "https://github.com/SiddiumCore/CRATOR-releases/releases/download"


def _download(url: str, limit: int) -> bytes | None:
    request = urllib.request.Request(url, headers={"User-Agent": "CRATOR-mac-release-builder"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = response.read(limit + 1)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    if len(data) > limit:
        raise ValueError(f"{url} is larger than expected")
    return data


def published(version: str) -> dict | None:
    """The verified published feed of this version, or None when the version is not published."""
    raw = _download(f"{RELEASES}/v{version}/release.json", 64 * 1024)
    if raw is None:
        return None
    signature = _download(f"{RELEASES}/v{version}/release.json.sig", 128)
    if signature is None:
        raise ValueError(f"v{version} has a release.json without its signature")
    data = verify_release(raw, signature)
    if data["version"] != version:
        raise ValueError("The published feed names another version")
    return data


def with_mac_asset(feed: dict, mac_entry: dict) -> dict:
    """The same feed with the Mac asset added (or replaced); every other field is unchanged."""
    assets = [dict(asset) for asset in feed["assets"]]
    for index, asset in enumerate(assets):
        if asset["platform"] == mac_entry["platform"]:
            assets[index] = dict(mac_entry)  # a re-signed Mac build replaces its own entry in place
            break
    else:
        assets.append(dict(mac_entry))  # the published Windows entry keeps its place and bytes
    merged = dict(feed, assets=assets)
    return validate_release(json.loads(json.dumps(merged)))
