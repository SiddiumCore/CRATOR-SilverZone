"""Authenticated template files; only a verified PC lease supplies the key."""

import base64
import os
from dataclasses import dataclass

from src.engine.template_documents import TemplateLocked

MAGIC = b"CRTL1"
INFO = b"crator-template-v1"


@dataclass
class LeaseTemplateCodec:
    key: bytes | None
    protected: bool = True

    @classmethod
    def from_lease(cls, lease: dict, protected: bool = True):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        try:
            encoded = lease["templateKey"]
            # Older server records used unpadded base64url. They are retained
            # for the same PC, so accept that encoding without changing its key.
            material = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
            if len(material) != 32:
                raise ValueError("template key size")
            key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=INFO).derive(material)
        except (KeyError, ValueError, TypeError):
            raise TemplateLocked() from None
        return cls(key, protected)

    def protect_new(self) -> bool:
        from src.build_info import licensing_enforced

        if not licensing_enforced():
            return False
        from . import runtime
        from .client import LicenceError

        manager = runtime._manager
        if manager is not None and getattr(manager, "_template_codec", None) is self:
            if manager._lease is None:
                raise LicenceError("template_activation")
            return manager.status()["state"] != "licensed"
        if self.key is None:
            raise LicenceError("template_activation")
        return self.protected

    def encode(self, data: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if self.key is None:
            raise TemplateLocked()
        nonce = os.urandom(12)
        return MAGIC + nonce + AESGCM(self.key).encrypt(nonce, data, INFO)

    def decode(self, data: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        try:
            if self.key is None or len(data) < len(MAGIC) + 12 + 16 or not data.startswith(MAGIC):
                raise ValueError("invalid template file")
            return AESGCM(self.key).decrypt(data[5:17], data[17:], INFO)
        except Exception:
            # No crypto/backend/parser detail escapes to any template caller.
            raise TemplateLocked() from None
