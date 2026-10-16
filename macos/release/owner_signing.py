"""Open the owner's passphrase-protected release key once, then sign manifests with it.

The key file (rel-2026a.pem) is never copied, printed or kept after the process ends; the
passphrase is asked with getpass (hidden). Each signature is verified against the public key
built into CRATOR (src/licensing/keys.py) before it is written, so the wrong key cannot
produce a release that installed apps would refuse.
"""

from __future__ import annotations

import getpass
from pathlib import Path


def open_release_key(path: Path):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from licensing.tools.sign_release import sign_manifest

    path = Path(path).expanduser()
    key_bytes = path.read_bytes()
    for _ in range(3):
        passphrase = getpass.getpass("Release-key passphrase (hidden while you type or paste): ")
        try:
            key = serialization.load_pem_private_key(key_bytes, passphrase.encode("utf-8"))
            if not isinstance(key, Ed25519PrivateKey):
                raise ValueError("not an Ed25519 key")
            break
        except (ValueError, TypeError):
            print("That passphrase does not open the release key. Try again.", flush=True)
    else:
        raise ValueError("The release key could not be opened with that passphrase")

    def sign(manifest: Path) -> Path:
        return sign_manifest(Path(manifest), path, get_passphrase=lambda _prompt: passphrase)

    return sign
