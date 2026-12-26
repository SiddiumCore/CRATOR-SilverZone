"""A worker that ends when the agent ends, however it ends (ADR-074).

The worker that packs a Google batch went on after CRATOR was closed (the power button ends the agent with
``os._exit``) or was ended in Task Manager: it wrote on in the batch's folder, unseen, while the next CRATOR packed the
same files. On Windows the worker is put in a job object that this process alone holds: the system closes it, and ends the
worker and whatever it started, when this process is gone. Elsewhere the agent's own stop ends it.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Callable

log = logging.getLogger(__name__)

KILL_ON_JOB_CLOSE = 0x2000
EXTENDED_LIMITS = 9  # JobObjectExtendedLimitInformation


def end_with_agent(process: Any) -> Callable[[], None]:
    """Tie ``process`` (a ``Popen``) to this process. Returns what to call once it has ended (ends it if it has not).
    When Windows refuses, the worker runs as before and the log says so."""
    if os.name != "nt":
        return lambda: None
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("IoCounters", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)  # not inherited: only this process holds it
    limits = Extended()
    limits.Basic.LimitFlags = KILL_ON_JOB_CLOSE
    if not (job and kernel.SetInformationJobObject(job, EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
            and kernel.AssignProcessToJobObject(job, int(process._handle))):
        log.warning("The worker %s is not tied to CRATOR (Windows error %s)", process.pid, ctypes.get_last_error())
        if job:
            kernel.CloseHandle(job)
        return lambda: None
    return lambda: kernel.CloseHandle(job) and None
