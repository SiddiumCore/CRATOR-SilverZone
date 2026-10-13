"""Checks and the website switch used by build/nuitka/Publish-CRATOR.ps1 (no secrets involved).

    verify  --release release.json --zip CRATOR-<v>-win-x64.zip --installer CRATOR-Setup-<v>-win-x64.exe --version <v>
    website --config <site>/website/config.json --url <installer URL> --sha256 <hex>
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(release, archive, installer, version):
    from src.licensing.keys import RELEASE_PUBLIC_KEYS
    from src.licensing.releases import validate_release, verify_signed_manifest

    raw = release.read_bytes()
    signature = release.with_name(release.name + ".sig").read_bytes().strip()
    # Production keys only: the same check the installed app makes before it trusts an update.
    verify_signed_manifest(raw, signature, dict(RELEASE_PUBLIC_KEYS), max_bytes=64 * 1024)
    payload = validate_release(json.loads(raw))
    if payload["version"] != version or payload["kid"] not in RELEASE_PUBLIC_KEYS:
        raise SystemExit(f"release.json is for {payload['version']} / {payload['kid']}, expected {version}")
    asset = next(item for item in payload["assets"] if item["platform"] == "win-x64")
    if asset["name"] != archive.name or asset["size"] != archive.stat().st_size or asset["sha256"] != sha256(archive):
        raise SystemExit("The ZIP does not match the signed release.json")
    sidecar = installer.with_name(installer.name + ".sha256").read_text(encoding="ascii").split()[0].lower()
    installer_hash = sha256(installer)
    if sidecar != installer_hash:
        raise SystemExit("The installer does not match its .sha256 file")
    print(f"Signed release.json OK ({payload['kid']}); ZIP and installer hashes match.")
    print(f"Installer SHA-256: {installer_hash}")


def website(config_path, url, digest):
    if not url.startswith("https://github.com/SiddiumCore/CRATOR-releases/releases/download/v") or len(digest) != 64:
        raise SystemExit("Unexpected installer URL or SHA-256")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["placeholders"]["DOWNLOAD_URL"] = url
    config["placeholders"]["DOWNLOAD_SHA256"] = digest.lower()
    config["SALES_OPEN"] = True  # every demo/download control becomes a live link
    config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("Website download switched on in", config_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("verify")
    check.add_argument("--release", type=Path, required=True)
    check.add_argument("--zip", type=Path, required=True)
    check.add_argument("--installer", type=Path, required=True)
    check.add_argument("--version", required=True)
    site = commands.add_parser("website")
    site.add_argument("--config", type=Path, required=True)
    site.add_argument("--url", required=True)
    site.add_argument("--sha256", required=True)
    options = parser.parse_args()
    if options.command == "verify":
        verify(options.release, options.zip, options.installer, options.version)
    else:
        website(options.config, options.url, options.sha256)
