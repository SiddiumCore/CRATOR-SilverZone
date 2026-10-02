"""Early macOS setup for the frozen CRATOR process.

PyInstaller runs this module before importing ``macos.launcher``.  Homebrew is
therefore not involved at runtime: pyzbar is directed to the dylib copied into
the application, and Matplotlib uses its non-interactive renderer for OMR
diagnostic images.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys
from pathlib import Path


os.environ.setdefault("MPLBACKEND", "Agg")


def _configure_bundled_ca_file() -> None:
    """Make HTTPS verification independent of Homebrew/OpenSSL config files."""

    bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    ca_file = bundle_root / "certificates" / "cacert.pem"
    if ca_file.is_file():
        os.environ["SSL_CERT_FILE"] = str(ca_file)
        os.environ["REQUESTS_CA_BUNDLE"] = str(ca_file)


_configure_bundled_ca_file()


def _find_bundled_zbar() -> Path | None:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    candidates = (
        bundle_root / "native" / "libzbar.dylib",
        bundle_root / "native" / "libzbar.0.dylib",
        bundle_root / "libzbar.dylib",
        bundle_root / "libzbar.0.dylib",
    )
    return next((path for path in candidates if path.is_file()), None)


_BUNDLED_ZBAR = _find_bundled_zbar()
if _BUNDLED_ZBAR is not None:
    # pyzbar imports find_library directly when its zbar loader is imported.
    # Replacing it here makes that later import resolve to the packaged file.
    _system_find_library = ctypes.util.find_library

    def _crator_find_library(name: str):
        if str(name).lower() in {"zbar", "libzbar"}:
            return str(_BUNDLED_ZBAR)
        return _system_find_library(name)

    ctypes.util.find_library = _crator_find_library
    try:
        ctypes.CDLL(
            str(_BUNDLED_ZBAR),
            mode=getattr(ctypes, "RTLD_GLOBAL", 0),
        )
    except OSError:
        # Let pyzbar raise its normal, actionable import error.  Suppressing the
        # exception here keeps failures associated with the feature that needs it.
        pass
