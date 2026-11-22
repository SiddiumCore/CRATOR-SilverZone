"""Authenticated model bytes stay in process memory; network objects stay per thread."""

import base64
import threading
import sys
from pathlib import Path

from src import build_info
from src.runtime_paths import is_packaged, resource_root

MAGIC = b"CRMODEL1\0"
DAMAGED_MODEL = "A CRATOR model file is damaged. Download CRATOR again."
_DECRYPTED = {}
_LOCK = threading.Lock()


class ModelFileError(ValueError):
    def __init__(self):
        super().__init__(DAMAGED_MODEL)


def models_root() -> Path:
    if is_packaged():
        if sys.platform == "darwin" and getattr(sys, "_MEIPASS", None):
            return Path(sys._MEIPASS) / "src/generic/models"
        return resource_root() / "src" / "generic" / "models"
    return Path(__file__).resolve().parent / "models"


def model_aad(build: str, relative_name: str) -> bytes:
    return f"crator-model-v1|{build}|{relative_name}".encode("utf-8")


def encrypted_path(path: Path) -> Path:
    return path.with_name(path.name + ".enc")


def model_present(path: Path) -> bool:
    return path.is_file() or encrypted_path(path).is_file()


def load_model_bytes(path: Path, *, relative_name: str) -> bytes:
    path = Path(path)
    encrypted = encrypted_path(path)
    if encrypted.is_file() and build_info.MODEL_KEY is not None:
        cache_key = (str(encrypted.absolute()), build_info.MODEL_KEY, build_info.BUILD_ID, relative_name)
        with _LOCK:
            if cache_key not in _DECRYPTED:
                try:
                    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

                    key = base64.b64decode(build_info.MODEL_KEY, validate=True)
                    raw = encrypted.read_bytes()
                    if len(key) != 32 or not raw.startswith(MAGIC) or len(raw) < len(MAGIC) + 12 + 16:
                        raise ValueError
                    nonce = raw[len(MAGIC):len(MAGIC) + 12]
                    ciphertext = raw[len(MAGIC) + 12:]
                    _DECRYPTED[cache_key] = AESGCM(key).decrypt(
                        nonce, ciphertext, model_aad(build_info.BUILD_ID, relative_name),
                    )
                except Exception:
                    raise ModelFileError() from None
            return _DECRYPTED[cache_key]
    if path.is_file():
        return path.read_bytes()
    if encrypted.is_file() or (is_packaged() and build_info.MODEL_KEY is not None):
        raise ModelFileError()
    return path.read_bytes()  # Preserve the source loader's normal missing-file behavior.


def validate_encrypted_models(*, group=None) -> None:
    """Fail at batch preflight, before any sheet or process-pool worker reads a model."""
    if build_info.MODEL_KEY is None and not is_packaged():
        return
    root = models_root()
    if group == "icr":
        candidates = sorted(root.glob("icr_*.onnx.enc"))
    elif group == "correction":  # the correction check's model (ADR-065)
        candidates = sorted(root.glob("correction_marks.onnx.enc"))
    elif group == "ppocr":
        candidates = sorted((root / "ppocr").glob("*.onnx.enc"))
    else:
        candidates = sorted(root.rglob("*.onnx.enc"))
    if build_info.MODEL_KEY is None:
        if any(not Path(str(path)[:-4]).is_file() for path in candidates):
            raise ModelFileError()
        return
    for path in candidates:
        plain = Path(str(path)[:-4])
        load_model_bytes(plain, relative_name=plain.relative_to(root).as_posix())
