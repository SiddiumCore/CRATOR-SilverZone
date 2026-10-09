"""Wait for every installed payload process, including orphaned pool workers."""

import ctypes
import os
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

from .update_files import UpdateError


def windows_processes():
    if os.name != "nt":
        return []

    class Entry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
            ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
            ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
            ("exe", wintypes.WCHAR * 260),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                               wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    result = []
    try:
        entry = Entry()
        entry.size = ctypes.sizeof(entry)
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            image = None
            handle = kernel.OpenProcess(0x1000, False, entry.pid)
            if handle:
                try:
                    buffer = ctypes.create_unicode_buffer(32768)
                    size = wintypes.DWORD(len(buffer))
                    if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                        image = buffer.value
                finally:
                    kernel.CloseHandle(handle)
            result.append((entry.pid, entry.parent, image))
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
        if ctypes.get_last_error() != 18:
            raise ctypes.WinError(ctypes.get_last_error())
        return result
    finally:
        kernel.CloseHandle(snapshot)


def installation_pids(root, old_pid, rows=None):
    rows = windows_processes() if rows is None else rows
    found = {old_pid}
    excluded = set() if old_pid == os.getpid() else {os.getpid()}
    # Exclude this helper and its children, but retain the original agent's children.
    for selected in (excluded, found):
        changed = True
        while changed:
            before = len(selected)
            selected.update(pid for pid, parent, _ in rows if parent in selected)
            changed = len(selected) != before
    for pid, _, image in rows:
        if image and Path(image).is_relative_to(root / "versions"):
            found.add(pid)
    return found - excluded


def wait_installation_exit(root, old_pid, tracked, pid_exists, timeout=45):
    deadline = time.monotonic() + timeout
    tracked = set(tracked)
    while True:
        tracked.update(installation_pids(root, old_pid))
        if not any(pid_exists(pid) for pid in tracked):
            return
        if time.monotonic() >= deadline:
            raise UpdateError("CRATOR is still running. Close all CRATOR windows and try again.")
        time.sleep(0.25)


def stop_candidate(process):
    if process is None:
        return
    if isinstance(process, CandidateProcess):
        process.stop()
        return
    if os.name == "nt":
        # /T includes runner/evaluation/handwriting children; no shell or visible helper window.
        result = subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
        )
        if result.returncode and process.poll() is None:
            raise UpdateError("The updated CRATOR could not be stopped. Close it and start CRATOR again.")
    elif process.poll() is None:
        process.terminate()
    process.wait(timeout=8)


class CandidateProcess:
    """A job kills candidate children if the helper dies before durable commit."""

    def __init__(self, process):
        import win32api
        import win32job

        self.process = process
        self.pid = process.pid
        self.job = win32job.CreateJobObject(None, "")
        limits = win32job.QueryInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation)
        limits["BasicLimitInformation"]["LimitFlags"] = win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        try:
            win32job.SetInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation, limits)
            win32job.AssignProcessToJobObject(self.job, int(process._handle))
        except Exception:
            win32api.CloseHandle(self.job)
            stop_candidate(process)
            raise

    def poll(self):
        return self.process.poll()

    def stop(self):
        import win32api
        import win32job

        if self.job is not None:
            win32job.TerminateJobObject(self.job, 1)
            win32api.CloseHandle(self.job)
            self.job = None
        self.process.wait(timeout=8)

    def commit(self):
        import win32api
        import win32job

        limits = win32job.QueryInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation)
        limits["BasicLimitInformation"]["LimitFlags"] = 0
        win32job.SetInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation, limits)
        win32api.CloseHandle(self.job)
        self.job = None


def commit_candidate(process):
    if isinstance(process, CandidateProcess):
        process.commit()


class WindowsPayloadProcess:
    def __init__(self, handle, pid):
        self._handle = handle
        self.pid = pid

    def poll(self):
        import win32process

        status = win32process.GetExitCodeProcess(self._handle)
        return None if status == 259 else status

    def wait(self, timeout=8):
        import win32event

        if win32event.WaitForSingleObject(self._handle, int(timeout * 1000)) != win32event.WAIT_OBJECT_0:
            raise UpdateError("The updated CRATOR could not be stopped")
        return self.poll()


def start_candidate(arguments, folder, environment):
    import win32api
    import win32con
    import win32process

    handle, thread, pid, _ = win32process.CreateProcess(
        arguments[0], subprocess.list2cmdline(arguments), None, None, False,
        win32con.CREATE_SUSPENDED | win32con.CREATE_NO_WINDOW,
        environment, str(folder), win32process.STARTUPINFO(),
    )
    process = WindowsPayloadProcess(handle, pid)
    try:
        # Assign before any candidate instruction executes, so even early children belong to the job.
        candidate = CandidateProcess(process)
        win32process.ResumeThread(thread)
        return candidate
    except Exception:
        win32api.TerminateProcess(handle, 1)
        process.wait(timeout=8)
        raise
    finally:
        win32api.CloseHandle(thread)
