"""Encrypt ONNX assets only in an explicitly declared build staging tree."""

import argparse
import base64
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

with redirect_stdout(sys.stderr):
    from src.generic.model_assets import MAGIC, model_aad
    from src.licensing.integrity import payload_files, safe_relative


def encrypt_models(models: Path, staging_root: Path, build: str) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    models, staging_root = Path(models).absolute(), Path(staging_root).absolute()
    models.relative_to(staging_root)
    resolved_stage = staging_root.resolve()
    if REPO.is_relative_to(resolved_stage) or resolved_stage.is_relative_to(REPO / "src"):
        raise ValueError("Use a build staging folder, never repository source models")
    for parent in (resolved_stage, *resolved_stage.parents):
        if (parent / ".git").exists() and (resolved_stage == parent or resolved_stage.is_relative_to(parent / "src")):
            raise ValueError("Use a build staging folder, never a repository checkout or its source tree")
    # Enumeration refuses symlinks/junctions before any model is overwritten or removed.
    paths = sorted(path for path in payload_files(staging_root) if path.suffix.lower() == ".onnx" and path.is_relative_to(models))
    if not paths or any(path.stat().st_nlink != 1 for path in paths):
        raise ValueError("Staging must contain independent copies of the ONNX models")
    for path in paths:
        if path.resolve().is_relative_to(REPO / "src") or not safe_relative(path.relative_to(models).as_posix()):
            raise ValueError("Use independent staged models with safe relative names")
        if path.with_name(path.name + ".enc").exists():
            raise ValueError("An encrypted model already exists in this staging folder")
    key = os.urandom(32)
    cipher = AESGCM(key)
    nonces = set()
    for path in paths:
        name = path.relative_to(models).as_posix()
        plain = path.read_bytes()
        nonce = os.urandom(12)
        while nonce in nonces:
            nonce = os.urandom(12)
        nonces.add(nonce)
        aad = model_aad(build, name)
        encrypted = cipher.encrypt(nonce, plain, aad)
        if cipher.decrypt(nonce, encrypted, aad) != plain:
            raise ValueError("Model encryption round trip failed")
        target = path.with_name(path.name + ".enc")
        with target.open("xb") as handle:
            handle.write(MAGIC + nonce + encrypted)
        path.unlink()
    return base64.b64encode(key).decode("ascii")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--staging-root", type=Path, required=True)
    parser.add_argument("--build-id", required=True)
    args = parser.parse_args(argv)
    try:
        key = encrypt_models(args.models, args.staging_root, args.build_id)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(key)  # The build script captures this once; never persist it in build logs.


if __name__ == "__main__":
    main()
