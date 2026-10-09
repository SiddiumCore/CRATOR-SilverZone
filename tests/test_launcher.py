"""Real MSVC bootstrap and tiny payload, with no application build or network."""

import ctypes
import functools
import json
import os
import shutil
import stat
import subprocess
import threading
import time
import weakref
from pathlib import Path

import pytest

from agent.update_files import atomic_metadata, installation_lock

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Win32 launcher")
REPO = Path(__file__).resolve().parents[1]
ERROR_MESSAGE = "CRATOR could not start. Please reinstall CRATOR from the website."
PATH_ERROR_MESSAGE = (
    "CRATOR is installed in a folder with a very long path, so Windows cannot open all of its files. "
    "Please reinstall CRATOR and keep the folder the installer suggests."
)


class _StartupInfo(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong), ("lpReserved", ctypes.c_wchar_p), ("lpDesktop", ctypes.c_wchar_p),
        ("lpTitle", ctypes.c_wchar_p), ("dwX", ctypes.c_ulong), ("dwY", ctypes.c_ulong),
        ("dwXSize", ctypes.c_ulong), ("dwYSize", ctypes.c_ulong), ("dwXCountChars", ctypes.c_ulong),
        ("dwYCountChars", ctypes.c_ulong), ("dwFillAttribute", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
        ("wShowWindow", ctypes.c_ushort), ("cbReserved2", ctypes.c_ushort), ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", ctypes.c_void_p), ("hStdOutput", ctypes.c_void_p), ("hStdError", ctypes.c_void_p),
    ]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [("hProcess", ctypes.c_void_p), ("hThread", ctypes.c_void_p),
                ("dwProcessId", ctypes.c_ulong), ("dwThreadId", ctypes.c_ulong)]


@functools.lru_cache(maxsize=None)
def hidden_desktop():
    """A private desktop: the launcher's error dialogs never appear on the screen of the person at the PC."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.CreateDesktopW.restype = ctypes.c_void_p
    user.CreateDesktopW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p,
                                    ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p]
    name = f"crator-launcher-tests-{os.getpid()}"
    handle = user.CreateDesktopW(name, None, None, 0, 0x10000000, None)  # GENERIC_ALL
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    return name, handle  # Windows closes it when the test process exits.


class HiddenProcess:
    """The few Popen methods these tests use, for a process started on the private desktop."""

    def __init__(self, handle, pid):
        self.handle, self.pid = handle, pid
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self._kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        self._kernel.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        self._kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        weakref.finalize(self, self._kernel.CloseHandle, handle)

    def poll(self):
        if self._kernel.WaitForSingleObject(self.handle, 0) != 0:  # WAIT_OBJECT_0: the process has exited.
            return None
        code = ctypes.c_ulong()
        self._kernel.GetExitCodeProcess(self.handle, ctypes.byref(code))
        return code.value

    def wait(self, timeout):
        if self._kernel.WaitForSingleObject(self.handle, int(timeout * 1000)) != 0:
            raise subprocess.TimeoutExpired("CRATOR.exe", timeout)
        return self.poll()

    def kill(self):
        self._kernel.TerminateProcess(self.handle, 1)


def start_hidden(arguments, env, cwd=None):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateProcessW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_ulong,
        ctypes.c_void_p, ctypes.c_wchar_p, ctypes.POINTER(_StartupInfo), ctypes.POINTER(_ProcessInformation),
    ]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    startup = _StartupInfo(cb=ctypes.sizeof(_StartupInfo), lpDesktop=hidden_desktop()[0])
    info = _ProcessInformation()
    command = ctypes.create_unicode_buffer(subprocess.list2cmdline(arguments))  # Same quoting as Popen.
    block = ctypes.create_unicode_buffer("".join(f"{key}={value}\0" for key, value in env.items()) + "\0")
    flags = 0x08000000 | 0x00000400  # CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT
    if not kernel.CreateProcessW(None, command, None, None, False, flags, ctypes.cast(block, ctypes.c_void_p),
                                 None if cwd is None else str(cwd), ctypes.byref(startup), ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel.CloseHandle(info.hThread)
    return HiddenProcess(info.hProcess, info.dwProcessId)


@pytest.fixture(scope="session")
def native_binaries(tmp_path_factory):
    vswhere = Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft Visual Studio/Installer/vswhere.exe"
    if not vswhere.is_file():
        pytest.skip("vswhere cannot find cl.exe")
    install = subprocess.check_output([
        str(vswhere), "-latest", "-version", "[17.0,18.0)", "-products", "*", "-requires",
        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath",
    ], text=True).strip()
    if not install or not list((Path(install) / "VC/Tools/MSVC").glob("*/bin/Hostx64/x64/cl.exe")):
        pytest.skip("vswhere cannot find cl.exe")
    folder = tmp_path_factory.mktemp("native_launcher_TEST")
    launcher = folder / "launcher.exe"
    build_command = [
        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
        str(REPO / "build/launcher/build_launcher.ps1"), "-Output", str(launcher),
    ]
    subprocess.run(build_command, check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    first_bytes = launcher.read_bytes()
    subprocess.run(build_command, check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    assert launcher.read_bytes() == first_bytes  # Stable bytes under the same compiler inputs.
    payload = folder / "payload.exe"
    source = REPO / "tests/fixtures/launcher_payload.c"
    vcvars = Path(install) / "VC/Auxiliary/Build/vcvars64.bat"
    command = (f'call "{vcvars}" >nul && cl /nologo /W4 /WX /O1 /MT /utf-8 "{source}" '
               f'/Fo"{folder / "payload.obj"}" /Fe"{payload}" /link /SUBSYSTEM:CONSOLE')
    subprocess.run(f'"{os.environ["ComSpec"]}" /d /s /c "{command}"', check=True, capture_output=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    return launcher, payload


@pytest.fixture
def installation(tmp_path, native_binaries):
    launcher, payload = native_binaries
    root = tmp_path / "install with spaces \u0936"
    old = root / "versions/1.0.0-old"
    new = root / "versions/2.0.0-new"
    old.mkdir(parents=True)
    new.mkdir()
    shutil.copy2(launcher, root / "CRATOR.exe")
    for folder in (old, new):
        shutil.copy2(payload, folder / "CRATOR.exe")
    atomic_metadata(root / "current.json", {"active": "versions/1.0.0-old", "previous": "versions/1.0.0-old"})
    return root


def dismiss_error(pid, expected_message=ERROR_MESSAGE):
    user = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_ssize_t)
    messages = []
    user.EnumWindows.argtypes = [callback_type, ctypes.c_ssize_t]
    user.EnumChildWindows.argtypes = [ctypes.c_void_p, callback_type, ctypes.c_ssize_t]
    user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    user.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]

    @callback_type
    def child(window, extra):
        text = ctypes.create_unicode_buffer(256)
        user.GetWindowTextW(window, text, 256)
        messages.append(text.value)
        return 1

    @callback_type
    def window(window, extra):
        owner = ctypes.c_ulong()
        user.GetWindowThreadProcessId(window, ctypes.byref(owner))
        if owner.value == pid:
            user.EnumChildWindows(window, child, 0)
            if expected_message in messages:
                user.PostMessageW(window, 0x10, 0, 0)  # Wait until the dialog has finished initializing.
        return 1

    user.EnumWindows(window, 0)
    return messages


def watch_dialogs(process, expected_message, messages, errors):
    """Runs on the private desktop: Windows delivers window messages only within one desktop."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.SetThreadDesktop.argtypes = [ctypes.c_void_p]
    if not user.SetThreadDesktop(hidden_desktop()[1]):
        errors.append(ctypes.WinError(ctypes.get_last_error()))
        return
    while process.poll() is None:
        messages.extend(dismiss_error(process.pid, expected_message))
        time.sleep(0.02)


def launch(root, tmp_path, arguments=(), expect_error=False, expected_message=ERROR_MESSAGE):
    record = tmp_path / "record_TEST.json"
    env = {**os.environ, "CRATOR_TEST_RECORD": str(record)}
    process = start_hidden([str(root / "CRATOR.exe"), *arguments], env, cwd=tmp_path)
    messages, errors = [], []
    watcher = threading.Thread(target=watch_dialogs, args=(process, expected_message, messages, errors), daemon=True)
    if expect_error:
        watcher.start()
    try:
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and process.poll() is None:
            time.sleep(0.02)
        assert process.wait(timeout=1) == (1 if expect_error else 0)
        if expect_error:
            watcher.join(timeout=1)
            assert not errors
            assert expected_message in messages and not record.exists()
            return None
        while not record.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        return json.loads(record.read_bytes())
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=2)


def journal(root, phase="switched"):
    atomic_metadata(root / "update-state.json", {
        "phase": phase, "oldActive": "versions/1.0.0-old", "oldPrevious": "versions/1.0.0-old",
        "newActive": "versions/2.0.0-new", "version": "2.0.0", "build": "new", "nonce": "a" * 32,
    })
    atomic_metadata(root / "current.json", {"active": "versions/2.0.0-new", "previous": "versions/1.0.0-old"})


def test_native_launch_preserves_tricky_arguments_and_working_directory(installation, tmp_path):
    arguments = [
        "", "space inside", 'a"quote', 'slash\\"quote', "ends with slash\\",
        "\u0939\u093f\u0928\u094d\u0926\u0940 \u6d4b\u8bd5", "--test",
    ]
    result = launch(installation, tmp_path, arguments)
    assert result["args"] == arguments
    assert Path(result["cwd"]) == installation / "versions/1.0.0-old"


@pytest.mark.parametrize("data", [
    None, b"{bad", b"{}", b'{"active":"versions/1.0.0-old"}', b"[]", b"x" * 8193,
    b'{"active":"versions/1.0.0-old","previous":"versions/1.0.0-old","extra":1}',
    b'{"active":"versions/1.0.0-old","active":"versions/1.0.0-old"}',
], ids=["missing", "bad-json", "empty-object", "missing-previous", "array", "oversized", "extra", "duplicate"])
def test_native_missing_or_invalid_pointer_shows_plain_error(installation, tmp_path, data):
    path = installation / "current.json"
    if data is None:
        path.unlink()
    else:
        path.write_bytes(data)
    launch(installation, tmp_path, expect_error=True)


@pytest.mark.parametrize("active", [
    "../outside", "versions/../outside", "versions/a..b", "versions/x/child", "C:/outside", "versions/",
    "versions/" + "a" * 81, "versions/with space", "versions/x:ads", "versions/x\\child",
])
def test_native_path_escape_is_refused(installation, tmp_path, active):
    atomic_metadata(installation / "current.json", {"active": active, "previous": "versions/1.0.0-old"})
    launch(installation, tmp_path, expect_error=True)


def test_native_reparse_point_is_refused(installation, tmp_path):
    outside = tmp_path / "outside_TEST"
    outside.mkdir()
    shutil.copy2(installation / "versions/1.0.0-old/CRATOR.exe", outside / "CRATOR.exe")
    junction = installation / "versions/3.0.0-junction"
    link_arg = str(junction).replace("'", "''")
    target_arg = str(outside).replace("'", "''")
    subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                    f"New-Item -ItemType Junction -Path '{link_arg}' -Target '{target_arg}' | Out-Null"],
                   check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        atomic_metadata(installation / "current.json", {"active": "versions/3.0.0-junction", "previous": "versions/1.0.0-old"})
        launch(installation, tmp_path, expect_error=True)
        assert (outside / "CRATOR.exe").exists()
    finally:
        os.rmdir(junction)  # Remove only the link, leaving its target untouched.


@pytest.mark.parametrize("phase", ["prepared", "waiting", "switched", "started", "committed", "rolled_back"])
def test_native_journal_recovery(installation, tmp_path, phase):
    journal(installation, phase)
    result = launch(installation, tmp_path)
    committed = phase in {"committed", "rolled_back"}
    expected = "2.0.0-new" if committed else "1.0.0-old"
    assert Path(result["cwd"]).name == expected
    state = json.loads((installation / "update-state.json").read_bytes())
    assert state["phase"] == (phase if committed else "rolled_back")


def test_native_read_only_install_still_starts(installation, tmp_path):
    # Staff accounts cannot write to a per-PC install in Program Files; a read-only lock file gives
    # the same ERROR_ACCESS_DENIED. CRATOR must still start (IT updates such installs).
    lock = installation / "update.lock"
    lock.write_bytes(b"")
    os.chmod(lock, stat.S_IREAD)
    try:
        result = launch(installation, tmp_path, ["--test"])
        assert result["args"] == ["--test"]
        assert Path(result["cwd"]) == installation / "versions/1.0.0-old"
    finally:
        os.chmod(lock, stat.S_IREAD | stat.S_IWRITE)


def test_native_long_install_path_returns_error_without_touching_install(tmp_path, native_binaries):
    from src.release_paths import MAX_INSTALL_ROOT

    root = tmp_path / ("deep-" + "x" * (MAX_INSTALL_ROOT - len(str(tmp_path))))
    root.mkdir()
    assert MAX_INSTALL_ROOT < len(str(root)) < 247
    shutil.copy2(native_binaries[0], root / "CRATOR.exe")
    before = set(root.iterdir())
    launch(root, tmp_path, expect_error=True, expected_message=PATH_ERROR_MESSAGE)
    assert set(root.iterdir()) == before  # Even update.lock must not be created.


def test_native_recovery_uses_journal_when_pointer_is_damaged(installation, tmp_path):
    journal(installation)
    (installation / "current.json").write_bytes(b"{broken")
    result = launch(installation, tmp_path)
    assert Path(result["cwd"]).name == "1.0.0-old"


def test_native_live_lock_waits_without_recovery(installation, tmp_path):
    journal(installation)
    record = tmp_path / "record_TEST.json"
    with installation_lock(installation):
        process = start_hidden([str(installation / "CRATOR.exe")], {**os.environ, "CRATOR_TEST_RECORD": str(record)})
        time.sleep(0.2)
        assert process.poll() is None and not record.exists()
        assert json.loads((installation / "update-state.json").read_bytes())["phase"] == "switched"
        journal(installation, "committed")
    try:
        assert process.wait(timeout=8) == 0
        deadline = time.monotonic() + 3
        while not record.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert Path(json.loads(record.read_bytes())["cwd"]).name == "2.0.0-new"
        assert json.loads((installation / "update-state.json").read_bytes())["phase"] == "committed"
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=2)


@pytest.mark.parametrize("field,value", [("phase", "unknown"), ("nonce", "bad"), ("build", "../bad"),
                                         ("version", "1..2"), ("oldActive", "versions/../outside")])
def test_native_invalid_journal_fails_without_mutation(installation, tmp_path, field, value):
    journal(installation)
    data = json.loads((installation / "update-state.json").read_bytes())
    data[field] = value
    atomic_metadata(installation / "update-state.json", data)
    before = (installation / "current.json").read_bytes()
    launch(installation, tmp_path, expect_error=True)
    assert (installation / "current.json").read_bytes() == before
