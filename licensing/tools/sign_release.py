"""Build a release manifest, or sign an existing manifest such as integrity.json."""

import argparse
import hashlib
import json
import getpass
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from agent.version import APP_VERSION
from src.licensing.envelope import b64url
from src.licensing.keys import RELEASE_PUBLIC_KEYS, release_public_keys
from src.licensing.releases import validate_release, verify_signed_manifest


def make_release(kid: str, version: str, date: str, entitlement: str, notes: str, assets: dict, min_version: str) -> dict:
    entries = []
    for platform, path in assets.items():
        path = Path(path)
        digest = hashlib.sha256()
        with path.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        entries.append({
            "platform": platform, "name": f"CRATOR-{version}-{platform}.zip",
            "size": path.stat().st_size, "sha256": digest.hexdigest(),
        })
    return validate_release({
        "v": 1, "kid": kid, "version": version, "date": date, "minVersion": min_version,
        "channel": "stable", "entitlement": entitlement, "notes": notes, "assets": entries,
    })


def sign_manifest(path: Path, private_path: Path, *, allow_test_keys=False, get_passphrase=None) -> Path:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    raw = path.read_bytes()
    payload = json.loads(raw)
    kid = payload.get("kid")
    if not isinstance(kid, str):
        raise ValueError("The manifest must contain its signing kid.")
    if kid.startswith("test-") and not allow_test_keys:
        raise ValueError("TEST signing keys require --allow-test-keys.")
    keys = release_public_keys() if allow_test_keys else dict(RELEASE_PUBLIC_KEYS)
    if kid not in keys:
        raise ValueError("The signing kid must be configured in src/licensing/keys.py.")
    prompt = get_passphrase or getpass.getpass
    password = prompt("Private-key passphrase: ")
    if not password:
        raise ValueError("An encrypted private key and a nonempty passphrase are required.")
    private = serialization.load_pem_private_key(private_path.read_bytes(), password.encode("utf-8"))
    if not isinstance(private, Ed25519PrivateKey):
        raise ValueError("The private key must be Ed25519.")
    signature = b64url(private.sign(raw)).encode("ascii")
    # The future integrity list may be larger than the bounded release feed.
    limit = 64 * 1024 if path.name == "release.json" else 16 * 1024 * 1024
    verify_signed_manifest(raw, signature, keys, max_bytes=limit)
    signature_path = path.with_name(path.name + ".sig")
    signature_path.write_bytes(signature + b"\n")
    return signature_path


def upload_steps(payload: dict, manifest: Path) -> str:
    if "assets" not in payload:
        return f"Upload {manifest.name} and {manifest.name}.sig with the package that contains this manifest."
    names = ", ".join(asset["name"] for asset in payload["assets"])
    aliases = ["CRATOR.zip" if item["platform"] == "win-x64" else "CRATOR-macOS-arm64.zip" for item in payload["assets"]]
    return (
        f"1. Create stable tag v{payload['version']} in SiddiumCore/CRATOR-SilverZone (make it public while PCs update).\n"
        f"2. Upload {manifest.name}, {manifest.name}.sig and the ZIPs named exactly: {names}.\n"
        f"3. Upload byte-identical copies as stable aliases: {', '.join(aliases)}.\n"
        "4. Confirm all assets are present before publishing as the latest stable release; enable release immutability.\n"
        "5. Keep older releases downloadable. Never replace bytes under an existing version. Test update and rollback."
    )


def main(argv=None, *, get_passphrase=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, help="Sign these exact existing bytes; also supports integrity.json.")
    parser.add_argument("--allow-test-keys", action="store_true")
    parser.add_argument("--kid")
    parser.add_argument("--version", default=APP_VERSION)
    parser.add_argument("--date")
    parser.add_argument(
        "--min-version",
        help="Oldest installed version allowed to update itself (normally the first signed-update release). "
        "Older copies are told to download from the website. Required when building release.json.",
    )
    parser.add_argument("--entitlement", choices=("free", "paid"))
    parser.add_argument("--notes", type=Path)
    parser.add_argument("--win-x64", type=Path)
    parser.add_argument("--mac-arm64", type=Path)
    parser.add_argument("--output", type=Path, default=Path("release.json"))
    args = parser.parse_args(argv)
    try:
        if args.manifest:
            path = args.manifest
            payload = json.loads(path.read_bytes())
        else:
            if not all((args.kid, args.date, args.entitlement, args.notes, args.min_version)):
                raise ValueError("Release creation requires --kid, --date, --entitlement, --notes and --min-version.")
            assets = {platform: path for platform, path in (("win-x64", args.win_x64), ("mac-arm64", args.mac_arm64)) if path}
            payload = make_release(
                args.kid, args.version, args.date, args.entitlement,
                args.notes.read_text(encoding="utf-8"), assets, args.min_version,
            )
            path = args.output
            path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        if path.name == "release.json":
            validate_release(payload)
        sign_manifest(path, args.key, allow_test_keys=args.allow_test_keys, get_passphrase=get_passphrase)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(upload_steps(payload, path))


if __name__ == "__main__":
    main()
