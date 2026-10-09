"""Owner-only offline Ed25519 key generation. Never run for production in tests."""

import argparse
import base64
import getpass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

REPO = Path(__file__).resolve().parents[2]


def generate_keys(folder: Path, current: str, backup: str, *, get_passphrase=None) -> dict[str, str]:
    folder = folder.expanduser().resolve()
    ancestors = (folder, *folder.parents)
    if folder == REPO or REPO in folder.parents or any((parent / ".git").exists() for parent in ancestors):
        raise ValueError("Private release keys must be stored outside the repository.")
    import re

    if current == backup or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", kid) for kid in (current, backup)):
        raise ValueError("Choose two different key ids using letters, digits, underscores or hyphens.")
    prompt = get_passphrase or getpass.getpass
    password = prompt("Private-key passphrase: ")
    confirmation = prompt("Repeat passphrase: ")
    if not password or password != confirmation:
        raise ValueError("Passphrases must be nonempty and match.")
    folder.mkdir(parents=True, exist_ok=True)
    paths = [folder / f"{kid}.pem" for kid in (current, backup)]
    if any(path.exists() for path in paths):
        raise ValueError("Refusing to overwrite an existing private key.")
    public = {}
    for kid, path in zip((current, backup), paths):
        private = Ed25519PrivateKey.generate()
        raw = private.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(password.encode("utf-8")),
        )
        with path.open("xb") as output:
            output.write(raw)
        key = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        public[kid] = base64.b64encode(key).decode("ascii")
    return public


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--current-kid", required=True)
    parser.add_argument("--backup-kid", required=True)
    args = parser.parse_args(argv)
    try:
        public = generate_keys(args.output, args.current_kid, args.backup_kid)
    except ValueError as exc:
        parser.error(str(exc))
    print("Add these public keys to src/licensing/keys.py, RELEASE_PUBLIC_KEYS:")
    for kid, key in public.items():
        print(f'    "{kid}": "{key}",')


if __name__ == "__main__":
    main()
