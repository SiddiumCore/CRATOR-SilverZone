"""Small, testable macOS integrations used by the shared CRATOR agent."""

from __future__ import annotations

import ctypes
import os
import pwd
import subprocess
import sys
import threading
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any


KEYCHAIN_SERVICE = "CRATOR/GeminiAPIKey"
KEYCHAIN_ACCOUNT = "CRATOR"

_ERR_SEC_DUPLICATE_ITEM = -25299
_ERR_SEC_ITEM_NOT_FOUND = -25300
_CF_STRING_ENCODING_UTF8 = 0x08000100


class _CFDictionaryKeyCallBacks(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_long),
        ("retain", ctypes.c_void_p),
        ("release", ctypes.c_void_p),
        ("copyDescription", ctypes.c_void_p),
        ("equal", ctypes.c_void_p),
        ("hash", ctypes.c_void_p),
    ]


class _CFDictionaryValueCallBacks(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_long),
        ("retain", ctypes.c_void_p),
        ("release", ctypes.c_void_p),
        ("copyDescription", ctypes.c_void_p),
        ("equal", ctypes.c_void_p),
    ]


def _login_keychain_path() -> Path:
    """Return the real login Keychain path, independent of ``$HOME``.

    The packaged app deliberately supports an isolated HOME for verification.
    Keychain Services otherwise interprets that synthetic HOME as a different
    account and can display a misleading "Keychain Not Found" dialog.  The
    account database is the authoritative source for the logged-in user's home.
    """

    try:
        real_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError) as exc:
        raise RuntimeError(
            "Could not determine the logged-in user's home directory for macOS Keychain."
        ) from exc

    keychains = real_home / "Library" / "Keychains"
    for name in ("login.keychain-db", "login.keychain"):
        candidate = keychains / name
        if candidate.is_file():
            return candidate
    raise RuntimeError(
        "The login Keychain could not be found. Open Keychain Access and make sure "
        "the login keychain exists."
    )


class _OwnedCFRefs(AbstractContextManager["_OwnedCFRefs"]):
    """Release Core Foundation objects in reverse construction order."""

    def __init__(self, core_foundation: Any) -> None:
        self._core_foundation = core_foundation
        self._refs: list[int] = []

    def keep(self, ref: int | None, label: str) -> int:
        if not ref:
            raise RuntimeError(f"macOS Keychain could not allocate {label}.")
        value = int(ref)
        self._refs.append(value)
        return value

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        for ref in reversed(self._refs):
            self._core_foundation.CFRelease(ref)
        self._refs.clear()


class _SecurityFrameworkKeychain:
    """Minimal ctypes binding for generic passwords in the login Keychain.

    The password is passed to Security.framework as a CFData object.  It never
    becomes a command-line argument, subprocess input/output, or diagnostic.
    """

    def __init__(self) -> None:
        if sys.platform != "darwin":
            raise RuntimeError("macOS Keychain is unavailable on this platform.")
        try:
            self.security = ctypes.CDLL(
                "/System/Library/Frameworks/Security.framework/Security"
            )
            self.core_foundation = ctypes.CDLL(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )
        except OSError as exc:  # pragma: no cover - every supported mac has these
            raise RuntimeError("macOS Security.framework is unavailable.") from exc

        self._configure_functions()
        self._dictionary_key_callbacks = _CFDictionaryKeyCallBacks.in_dll(
            self.core_foundation, "kCFTypeDictionaryKeyCallBacks"
        )
        self._dictionary_value_callbacks = _CFDictionaryValueCallBacks.in_dll(
            self.core_foundation, "kCFTypeDictionaryValueCallBacks"
        )
        self._constants = {
            name: self._constant(self.security, name)
            for name in (
                "kSecClass",
                "kSecClassGenericPassword",
                "kSecAttrService",
                "kSecAttrAccount",
                "kSecValueData",
                "kSecReturnData",
                "kSecMatchLimit",
                "kSecMatchLimitOne",
                "kSecUseKeychain",
                "kSecMatchSearchList",
            )
        }
        self._true = self._constant(self.core_foundation, "kCFBooleanTrue")

    @staticmethod
    def _constant(library: Any, name: str) -> int:
        try:
            value = ctypes.c_void_p.in_dll(library, name).value
        except ValueError as exc:  # pragma: no cover - unsupported macOS SDK/runtime
            raise RuntimeError(f"macOS Keychain constant {name} is unavailable.") from exc
        if not value:
            raise RuntimeError(f"macOS Keychain constant {name} is unavailable.")
        return int(value)

    def _configure_functions(self) -> None:
        void_pointer_pointer = ctypes.POINTER(ctypes.c_void_p)

        self.security.SecKeychainOpen.argtypes = [
            ctypes.c_char_p,
            void_pointer_pointer,
        ]
        self.security.SecKeychainOpen.restype = ctypes.c_int32
        self.security.SecItemCopyMatching.argtypes = [
            ctypes.c_void_p,
            void_pointer_pointer,
        ]
        self.security.SecItemCopyMatching.restype = ctypes.c_int32
        self.security.SecItemAdd.argtypes = [
            ctypes.c_void_p,
            void_pointer_pointer,
        ]
        self.security.SecItemAdd.restype = ctypes.c_int32
        self.security.SecItemUpdate.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self.security.SecItemUpdate.restype = ctypes.c_int32
        self.security.SecItemDelete.argtypes = [ctypes.c_void_p]
        self.security.SecItemDelete.restype = ctypes.c_int32
        self.security.SecCopyErrorMessageString.argtypes = [
            ctypes.c_int32,
            ctypes.c_void_p,
        ]
        self.security.SecCopyErrorMessageString.restype = ctypes.c_void_p

        self.core_foundation.CFStringCreateWithBytes.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_long,
            ctypes.c_uint32,
            ctypes.c_ubyte,
        ]
        self.core_foundation.CFStringCreateWithBytes.restype = ctypes.c_void_p
        self.core_foundation.CFStringGetLength.argtypes = [ctypes.c_void_p]
        self.core_foundation.CFStringGetLength.restype = ctypes.c_long
        self.core_foundation.CFStringGetMaximumSizeForEncoding.argtypes = [
            ctypes.c_long,
            ctypes.c_uint32,
        ]
        self.core_foundation.CFStringGetMaximumSizeForEncoding.restype = ctypes.c_long
        self.core_foundation.CFStringGetCString.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_long,
            ctypes.c_uint32,
        ]
        self.core_foundation.CFStringGetCString.restype = ctypes.c_ubyte
        self.core_foundation.CFDataCreate.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_long,
        ]
        self.core_foundation.CFDataCreate.restype = ctypes.c_void_p
        self.core_foundation.CFDataGetLength.argtypes = [ctypes.c_void_p]
        self.core_foundation.CFDataGetLength.restype = ctypes.c_long
        self.core_foundation.CFDataGetBytePtr.argtypes = [ctypes.c_void_p]
        self.core_foundation.CFDataGetBytePtr.restype = ctypes.c_void_p
        self.core_foundation.CFDictionaryCreate.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self.core_foundation.CFDictionaryCreate.restype = ctypes.c_void_p
        self.core_foundation.CFArrayCreate.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_long,
            ctypes.c_void_p,
        ]
        self.core_foundation.CFArrayCreate.restype = ctypes.c_void_p
        self.core_foundation.CFRelease.argtypes = [ctypes.c_void_p]
        self.core_foundation.CFRelease.restype = None

    def _cf_string(self, scope: _OwnedCFRefs, value: str) -> int:
        encoded = value.encode("utf-8")
        buffer = ctypes.create_string_buffer(encoded)
        return scope.keep(
            self.core_foundation.CFStringCreateWithBytes(
                None,
                buffer,
                len(encoded),
                _CF_STRING_ENCODING_UTF8,
                False,
            ),
            "a Keychain string",
        )

    def _cf_data(self, scope: _OwnedCFRefs, value: bytes) -> int:
        buffer = ctypes.create_string_buffer(value)
        return scope.keep(
            self.core_foundation.CFDataCreate(None, buffer, len(value)),
            "secure Keychain data",
        )

    def _dictionary(
        self,
        scope: _OwnedCFRefs,
        pairs: list[tuple[int, int]],
    ) -> int:
        keys = (ctypes.c_void_p * len(pairs))(*(key for key, _ in pairs))
        values = (ctypes.c_void_p * len(pairs))(*(value for _, value in pairs))
        return scope.keep(
            self.core_foundation.CFDictionaryCreate(
                None,
                keys,
                values,
                len(pairs),
                ctypes.byref(self._dictionary_key_callbacks),
                ctypes.byref(self._dictionary_value_callbacks),
            ),
            "a Keychain request",
        )

    def _login_keychain(self, scope: _OwnedCFRefs) -> tuple[int, int]:
        keychain = ctypes.c_void_p()
        path = os.fsencode(_login_keychain_path())
        status = int(self.security.SecKeychainOpen(path, ctypes.byref(keychain)))
        if status != 0:
            self._raise_status("open the login keychain", status)
        keychain_ref = scope.keep(keychain.value, "the login Keychain reference")

        values = (ctypes.c_void_p * 1)(keychain_ref)
        # The keychain ref remains alive for the scope, so this short array does
        # not need callbacks of its own. The containing dictionary retains it.
        search_list = scope.keep(
            self.core_foundation.CFArrayCreate(None, values, 1, None),
            "the login Keychain search list",
        )
        return keychain_ref, search_list

    def _identity(
        self,
        scope: _OwnedCFRefs,
        service: str,
        account: str,
    ) -> tuple[list[tuple[int, int]], int, int]:
        service_ref = self._cf_string(scope, service)
        account_ref = self._cf_string(scope, account)
        keychain_ref, search_list = self._login_keychain(scope)
        identity = [
            (self._constants["kSecClass"], self._constants["kSecClassGenericPassword"]),
            (self._constants["kSecAttrService"], service_ref),
            (self._constants["kSecAttrAccount"], account_ref),
        ]
        return identity, keychain_ref, search_list

    def _query(
        self,
        scope: _OwnedCFRefs,
        identity: list[tuple[int, int]],
        search_list: int,
        extra: list[tuple[int, int]] | None = None,
    ) -> int:
        return self._dictionary(
            scope,
            identity
            + [(self._constants["kSecMatchSearchList"], search_list)]
            + (extra or []),
        )

    def _error_message(self, status: int) -> str:
        error_ref = self.security.SecCopyErrorMessageString(status, None)
        if not error_ref:
            return "unknown Security.framework error"
        try:
            length = int(self.core_foundation.CFStringGetLength(error_ref))
            capacity = int(
                self.core_foundation.CFStringGetMaximumSizeForEncoding(
                    length, _CF_STRING_ENCODING_UTF8
                )
            ) + 1
            buffer = ctypes.create_string_buffer(max(1, capacity))
            converted = self.core_foundation.CFStringGetCString(
                error_ref,
                buffer,
                len(buffer),
                _CF_STRING_ENCODING_UTF8,
            )
            if converted:
                return buffer.value.decode("utf-8", errors="replace")
            return "unknown Security.framework error"
        finally:
            self.core_foundation.CFRelease(error_ref)

    def _raise_status(self, operation: str, status: int) -> None:
        detail = self._error_message(status)
        message = f"Could not {operation} (macOS Keychain error {status}: {detail})."
        if status in {-25293, -25308, -25315, -128}:
            message += " Unlock the login keychain in Keychain Access and try again."
        elif status in {-25291, -25294, -25307, -60006}:
            message += " Open Keychain Access and make sure the login keychain exists."
        elif status == -34018:
            message += " This CRATOR build is not authorized to use the Keychain."
        raise RuntimeError(message)

    def read(self, service: str, account: str) -> str:
        with _OwnedCFRefs(self.core_foundation) as scope:
            identity, _, search_list = self._identity(scope, service, account)
            query = self._query(
                scope,
                identity,
                search_list,
                [
                    (self._constants["kSecReturnData"], self._true),
                    (
                        self._constants["kSecMatchLimit"],
                        self._constants["kSecMatchLimitOne"],
                    ),
                ],
            )
            result = ctypes.c_void_p()
            status = int(
                self.security.SecItemCopyMatching(query, ctypes.byref(result))
            )
            if status == _ERR_SEC_ITEM_NOT_FOUND:
                return ""
            if status != 0:
                self._raise_status("read the Gemini key", status)
            result_ref = scope.keep(result.value, "the stored Gemini key")
            length = int(self.core_foundation.CFDataGetLength(result_ref))
            pointer = self.core_foundation.CFDataGetBytePtr(result_ref)
            encoded = ctypes.string_at(pointer, length) if length else b""
            try:
                return encoded.decode("utf-8").strip()
            except UnicodeDecodeError as exc:
                raise RuntimeError(
                    "The stored Gemini key is not valid UTF-8. Remove it in Keychain "
                    "Access and save it again."
                ) from exc

    def save(self, secret: str, service: str, account: str) -> None:
        encoded = secret.encode("utf-8")
        with _OwnedCFRefs(self.core_foundation) as scope:
            identity, keychain_ref, search_list = self._identity(scope, service, account)
            query = self._query(scope, identity, search_list)
            data = self._cf_data(scope, encoded)
            update = self._dictionary(
                scope, [(self._constants["kSecValueData"], data)]
            )
            status = int(self.security.SecItemUpdate(query, update))
            if status == 0:
                return
            if status != _ERR_SEC_ITEM_NOT_FOUND:
                self._raise_status("update the Gemini key", status)

            attributes = self._dictionary(
                scope,
                identity
                + [
                    (self._constants["kSecUseKeychain"], keychain_ref),
                    (self._constants["kSecValueData"], data),
                ],
            )
            status = int(self.security.SecItemAdd(attributes, None))
            if status == 0:
                return
            if status == _ERR_SEC_DUPLICATE_ITEM:
                # Another CRATOR process may have inserted the same item after
                # our update lookup. Retrying update makes replacement atomic.
                status = int(self.security.SecItemUpdate(query, update))
                if status == 0:
                    return
            self._raise_status("save the Gemini key", status)

    def delete(self, service: str, account: str) -> None:
        with _OwnedCFRefs(self.core_foundation) as scope:
            identity, _, search_list = self._identity(scope, service, account)
            query = self._query(scope, identity, search_list)
            status = int(self.security.SecItemDelete(query))
            if status in {0, _ERR_SEC_ITEM_NOT_FOUND}:
                return
            self._raise_status("remove the Gemini key", status)


_keychain_backend: _SecurityFrameworkKeychain | None = None
_keychain_lock = threading.RLock()

TEST_KEYCHAIN_ENV = "CRATOR_TEST_KEYCHAIN_DIR"


class _TestFileKeychain:
    """Folder-backed stand-in for the login Keychain, for source test runs only.

    The shared test suite builds the agent many times; each build asks the Keychain
    for the Gemini key. Against the real login Keychain that shows a macOS access
    prompt for every test (and could change the owner's real items), so
    ``macos/run_tests.sh`` points ``CRATOR_TEST_KEYCHAIN_DIR`` at a temporary folder.
    A packaged app ignores the variable (see ``_get_keychain_backend``).
    """

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def _path(self, service: str, account: str) -> Path:
        import hashlib

        name = hashlib.sha256(f"{service}\0{account}".encode("utf-8")).hexdigest()
        return self.folder / f"{name}.secret"

    def read(self, service: str, account: str) -> str:
        try:
            return self._path(service, account).read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""

    def save(self, secret: str, service: str, account: str) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self._path(service, account).write_text(secret, encoding="utf-8")

    def delete(self, service: str, account: str) -> None:
        self._path(service, account).unlink(missing_ok=True)


def _test_keychain_folder() -> Path | None:
    folder = os.environ.get(TEST_KEYCHAIN_ENV, "").strip()
    if not folder:
        return None
    from src.runtime_paths import is_packaged

    # Only source and test runs may swap the Keychain for a folder; an app never does.
    return None if is_packaged() else Path(folder)


def _get_keychain_backend() -> _SecurityFrameworkKeychain:
    global _keychain_backend
    if sys.platform != "darwin":
        raise RuntimeError("macOS Keychain is unavailable on this platform.")
    test_folder = _test_keychain_folder()
    if test_folder is not None:
        return _TestFileKeychain(test_folder)  # type: ignore[return-value]
    with _keychain_lock:
        if _keychain_backend is None:
            _keychain_backend = _SecurityFrameworkKeychain()
        return _keychain_backend


def pick_folder(title: str) -> str:
    """Show the native macOS folder chooser and return its POSIX path.

    The chooser runs in a separate ``osascript`` process.  This keeps native UI
    work outside FastAPI's worker thread, mirroring the safety property of the
    existing Windows PowerShell/COM picker.
    """

    env = os.environ.copy()
    env["CRATOR_PICKER_TITLE"] = str(title)
    script = (
        'set pickerPrompt to system attribute "CRATOR_PICKER_TITLE"\n'
        "try\n"
        "POSIX path of (choose folder with prompt pickerPrompt)\n"
        "on error number -128\n"
        'return ""\n'
        "end try"
    )
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-e", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=False,
        )
    except FileNotFoundError as exc:  # pragma: no cover - every supported mac has it
        raise RuntimeError("macOS folder picker is unavailable (osascript not found).") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(detail or "macOS folder picker failed.")
    return result.stdout.strip().rstrip("\n")


def open_path(path: Path | str) -> None:
    """Open a file or folder with its default macOS application."""

    target = str(Path(path).expanduser())
    try:
        result = subprocess.run(
            ["/usr/bin/open", target],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:  # pragma: no cover - every supported mac has it
        raise RuntimeError("macOS open command is unavailable.") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(detail or f"macOS could not open {target}")


def read_keychain_secret(
    service: str = KEYCHAIN_SERVICE,
    account: str = KEYCHAIN_ACCOUNT,
) -> str:
    """Read a generic password from the user's login Keychain."""

    if sys.platform != "darwin":
        return ""
    with _keychain_lock:
        return _get_keychain_backend().read(service, account)


def save_keychain_secret(
    secret: str,
    service: str = KEYCHAIN_SERVICE,
    account: str = KEYCHAIN_ACCOUNT,
) -> None:
    """Create or replace CRATOR's generic password in the login Keychain."""

    if "\n" in secret or "\r" in secret:
        raise ValueError("The Gemini API key must be a single line.")
    with _keychain_lock:
        _get_keychain_backend().save(secret, service, account)


def delete_keychain_secret(
    service: str = KEYCHAIN_SERVICE,
    account: str = KEYCHAIN_ACCOUNT,
) -> None:
    """Delete CRATOR's Keychain item; absence is already the desired state."""

    with _keychain_lock:
        _get_keychain_backend().delete(service, account)
