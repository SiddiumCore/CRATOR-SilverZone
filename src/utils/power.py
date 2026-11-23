"""Keep CPU-heavy batch processes at full speed on Windows.

Windows 11 lowers the quality of service ("EcoQoS": efficiency cores, lower
clocks) of processes it judges to be in the background, for example the
children of a console window that sits behind the browser. On an Intel hybrid
CPU the sheet workers then run on the efficiency cores only: measured on an
i7-14700K, 1,289 sheets took 21 s instead of 14.5 s, with the 16 performance
threads mostly idle. A batch the user started and is waiting for is not
background work, so every worker process opts out of execution-speed
throttling (``SetProcessInformation`` / ``ProcessPowerThrottling``, the opt-out
Microsoft documents). Elsewhere this does nothing, and it never raises.
"""

from __future__ import annotations

import sys

_PROCESS_POWER_THROTTLING = 4  # PROCESS_INFORMATION_CLASS ProcessPowerThrottling
_THROTTLING_VERSION = 1  # PROCESS_POWER_THROTTLING_CURRENT_VERSION
_EXECUTION_SPEED = 0x1  # PROCESS_POWER_THROTTLING_EXECUTION_SPEED


def _state_type():
    import ctypes
    from ctypes import wintypes

    class ProcessPowerThrottlingState(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    return ProcessPowerThrottlingState


def keep_full_speed() -> bool:
    """Ask Windows never to throttle this process (High QoS). True when applied."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        state = _state_type()(_THROTTLING_VERSION, _EXECUTION_SPEED, 0)  # control the bit, state off
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel32.SetProcessInformation.restype = wintypes.BOOL
        return bool(
            kernel32.SetProcessInformation(
                kernel32.GetCurrentProcess(), _PROCESS_POWER_THROTTLING, ctypes.byref(state), ctypes.sizeof(state)
            )
        )
    except Exception:
        return False


def full_speed_requested() -> bool:
    """Whether this process has opted out of execution-speed throttling (for tests)."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        state = _state_type()(_THROTTLING_VERSION, 0, 0)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.GetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel32.GetProcessInformation.restype = wintypes.BOOL
        ok = kernel32.GetProcessInformation(
            kernel32.GetCurrentProcess(), _PROCESS_POWER_THROTTLING, ctypes.byref(state), ctypes.sizeof(state)
        )
        return bool(ok) and bool(state.ControlMask & _EXECUTION_SPEED) and not state.StateMask & _EXECUTION_SPEED
    except Exception:
        return False


THREAD_PRIORITY_NORMAL = 0
THREAD_PRIORITY_BELOW_NORMAL = -1


def _thread_api():
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentThread.restype = wintypes.HANDLE
    kernel32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
    kernel32.SetThreadPriority.restype = wintypes.BOOL
    kernel32.GetThreadPriority.argtypes = [wintypes.HANDLE]
    kernel32.GetThreadPriority.restype = ctypes.c_int
    return kernel32


def yield_to_reading(below: bool) -> bool:
    """This thread below normal priority (``below``) or back to normal (Windows; elsewhere nothing). The JPG copies
    made beside a reading with offline handwriting use it (ADR-054, ADR-059): while the sheets are read they take only
    the processor time the bubble workers and the handwriting reader leave, so they never slow the reading, and once the
    reading has ended they run at normal priority again. True when applied; never raises."""
    if sys.platform != "win32":
        return False
    try:
        kernel32 = _thread_api()
        wanted = THREAD_PRIORITY_BELOW_NORMAL if below else THREAD_PRIORITY_NORMAL
        return bool(kernel32.SetThreadPriority(kernel32.GetCurrentThread(), wanted))
    except Exception:
        return False


def thread_priority() -> int:
    """This thread's priority (Windows: THREAD_PRIORITY_*; elsewhere 0), for tests."""
    if sys.platform != "win32":
        return THREAD_PRIORITY_NORMAL
    try:
        kernel32 = _thread_api()
        return int(kernel32.GetThreadPriority(kernel32.GetCurrentThread()))
    except Exception:
        return THREAD_PRIORITY_NORMAL
