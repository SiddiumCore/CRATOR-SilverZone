"""Dry run of the owner's signing step on a real --unsigned production build, with a throwaway key.

    python -m macos.release.gates.dry_run_signing macos/dist/<build>/pending-signature.json

It copies the pending build, makes a throwaway Ed25519 key in a passphrase-protected PEM, makes THIS
process accept that key as "rel-2026a", answers the passphrase prompt itself, and runs exactly the code
`sign_release.sh` runs (build_release_mac.sign_pending). Then it checks every output: signed inventory,
Apple signature, ZIPs, the merged feed (Windows entry byte-for-byte unchanged) and its signature.

The result is NOT a usable app (the app only trusts the real release key) and is deleted afterwards.
It proves the owner's one command works before the real passphrase is ever typed.
"""

from __future__ import annotations

import base64
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    pending = Path(argv[0]).resolve()
    state = json.loads(pending.read_text(encoding="utf-8"))
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    import getpass

    import src.licensing.keys as keys
    from macos.release import build_release_mac as builder
    from src.licensing.releases import verify_signed_manifest

    source = pending.parent
    copy = source.with_name(source.name + "-signing-dry-run")
    if copy.exists():
        shutil.rmtree(copy)
    # ditto keeps the extended attributes that hold the Apple signatures of data files (copytree drops them).
    subprocess.run(["/usr/bin/ditto", str(source), str(copy)], check=True)
    state["app"] = str(copy / Path(state["app"]).name)
    (copy / pending.name).write_text(json.dumps(state, indent=2), encoding="utf-8")
    key = Ed25519PrivateKey.generate()
    public = base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw,
                                                            serialization.PublicFormat.Raw)).decode()
    work = Path(tempfile.mkdtemp(prefix="crator-dry-run-"))
    pem = work / "rel-2026a-DRY-RUN.pem"
    pem.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.BestAvailableEncryption(b"dry-run passphrase")))
    original_keys = dict(keys.RELEASE_PUBLIC_KEYS)
    keys.RELEASE_PUBLIC_KEYS[state["kid"]] = public  # this process only
    getpass.getpass = lambda prompt="": "dry-run passphrase"
    # Never let a throwaway-signed app become macos/dist/OMR CRATOR.app or the "latest" ZIP names.
    builder.publish_latest = lambda app: None
    report = {}
    try:
        builder.sign_pending(copy / pending.name, pem)
        app = Path(state["app"])
        feed = copy / "feed/release.json"
        data = verify_signed_manifest(feed.read_bytes(), (copy / "feed/release.json.sig").read_bytes())
        published = state.get("published")
        if published:
            windows = [a for a in published["assets"] if a["platform"] == "win-x64"]
            assert [a for a in data["assets"] if a["platform"] == "win-x64"] == windows, "Windows entry changed"
            assert {k: v for k, v in data.items() if k != "assets"} == {k: v for k, v in published.items() if k != "assets"}
        mac = next(a for a in data["assets"] if a["platform"] == "mac-arm64")
        archive = copy / mac["name"]
        assert archive.stat().st_size == mac["size"] and builder.sha256(archive) == mac["sha256"]
        assert builder.sha256(copy / builder.STABLE_ALIAS) == mac["sha256"]
        assert (copy / "UPLOAD-STEPS.txt").is_file() and (copy / "verify-extracted.json").is_file()
        report = {"signed": True, "feedAssets": [a["platform"] for a in data["assets"]], "macZipBytes": mac["size"],
                  "windowsEntryUnchanged": bool(published), "uploadSteps": (copy / "UPLOAD-STEPS.txt").read_text()}
        (source / "signing-dry-run.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
    finally:
        keys.RELEASE_PUBLIC_KEYS.clear()
        keys.RELEASE_PUBLIC_KEYS.update(original_keys)
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(copy, ignore_errors=True)  # never leave an app signed with a throwaway key
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
