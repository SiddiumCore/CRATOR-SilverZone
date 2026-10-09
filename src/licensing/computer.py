"""Fast, native computer facts. No host name, account name, paths or WMI."""

import ctypes
import locale
import os
import re
import subprocess
import sys
from pathlib import Path

from .telemetry import SCHEMA


def _text(name, value, fallback="Unknown"):
    rule = SCHEMA["properties"]["computer"]["properties"][name]
    value = str(value).strip()[:rule["maxLength"]]
    valid = re.fullmatch(rule["pattern"], value) and ("enum" not in rule or value in rule["enum"])
    return value if valid else fallback


def _command(*args):
    try:
        return subprocess.check_output(args, timeout=2, stderr=subprocess.DEVNULL).decode("utf-8").strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""


WINDOWS_ZONES = {
    "India Standard Time": "Asia/Kolkata", "UTC": "UTC", "GMT Standard Time": "Europe/London",
    "Pacific Standard Time": "America/Los_Angeles", "Eastern Standard Time": "America/New_York",
    "Central Standard Time": "America/Chicago", "Mountain Standard Time": "America/Denver",
    "W. Europe Standard Time": "Europe/Berlin", "Romance Standard Time": "Europe/Paris",
    "Tokyo Standard Time": "Asia/Tokyo", "China Standard Time": "Asia/Shanghai",
    "Singapore Standard Time": "Asia/Singapore", "Arabian Standard Time": "Asia/Dubai",
    "AUS Eastern Standard Time": "Australia/Sydney", "New Zealand Standard Time": "Pacific/Auckland",
    "Nepal Standard Time": "Asia/Kathmandu", "Bangladesh Standard Time": "Asia/Dhaka",
    "Pakistan Standard Time": "Asia/Karachi", "Sri Lanka Standard Time": "Asia/Colombo",
    "SE Asia Standard Time": "Asia/Bangkok", "South Africa Standard Time": "Africa/Johannesburg",
    "Dateline Standard Time": "Etc/GMT+12", "UTC-11": "Etc/GMT+11", "Aleutian Standard Time": "America/Adak",
    "Hawaiian Standard Time": "Pacific/Honolulu", "Marquesas Standard Time": "Pacific/Marquesas",
    "Alaskan Standard Time": "America/Anchorage", "UTC-09": "Etc/GMT+9", "UTC-08": "Etc/GMT+8",
    "Pacific Standard Time (Mexico)": "America/Tijuana", "US Mountain Standard Time": "America/Phoenix",
    "Mountain Standard Time (Mexico)": "America/Mazatlan", "Yukon Standard Time": "America/Whitehorse",
    "Central America Standard Time": "America/Guatemala", "Easter Island Standard Time": "Pacific/Easter",
    "Central Standard Time (Mexico)": "America/Mexico_City", "Canada Central Standard Time": "America/Regina",
    "SA Pacific Standard Time": "America/Bogota", "Eastern Standard Time (Mexico)": "America/Cancun",
    "Haiti Standard Time": "America/Port-au-Prince", "Cuba Standard Time": "America/Havana",
    "US Eastern Standard Time": "America/Indianapolis", "Turks And Caicos Standard Time": "America/Grand_Turk",
    "Paraguay Standard Time": "America/Asuncion", "Atlantic Standard Time": "America/Halifax",
    "Venezuela Standard Time": "America/Caracas", "Central Brazilian Standard Time": "America/Cuiaba",
    "SA Western Standard Time": "America/La_Paz", "Pacific SA Standard Time": "America/Santiago",
    "Newfoundland Standard Time": "America/St_Johns", "Tocantins Standard Time": "America/Araguaina",
    "E. South America Standard Time": "America/Sao_Paulo", "SA Eastern Standard Time": "America/Cayenne",
    "Argentina Standard Time": "America/Buenos_Aires", "Greenland Standard Time": "America/Godthab",
    "Montevideo Standard Time": "America/Montevideo", "Magallanes Standard Time": "America/Punta_Arenas",
    "Saint Pierre Standard Time": "America/Miquelon", "Bahia Standard Time": "America/Bahia",
    "UTC-02": "Etc/GMT+2", "Azores Standard Time": "Atlantic/Azores", "Cape Verde Standard Time": "Atlantic/Cape_Verde",
    "Greenwich Standard Time": "Atlantic/Reykjavik", "Sao Tome Standard Time": "Africa/Sao_Tome",
    "Morocco Standard Time": "Africa/Casablanca", "Central Europe Standard Time": "Europe/Budapest",
    "Central European Standard Time": "Europe/Warsaw", "W. Central Africa Standard Time": "Africa/Lagos",
    "Jordan Standard Time": "Asia/Amman", "GTB Standard Time": "Europe/Bucharest",
    "Middle East Standard Time": "Asia/Beirut", "Egypt Standard Time": "Africa/Cairo",
    "E. Europe Standard Time": "Europe/Chisinau", "Syria Standard Time": "Asia/Damascus",
    "West Bank Standard Time": "Asia/Hebron", "FLE Standard Time": "Europe/Kiev", "Israel Standard Time": "Asia/Jerusalem",
    "Kaliningrad Standard Time": "Europe/Kaliningrad", "Sudan Standard Time": "Africa/Khartoum",
    "Libya Standard Time": "Africa/Tripoli", "Namibia Standard Time": "Africa/Windhoek",
    "Arabic Standard Time": "Asia/Baghdad", "Turkey Standard Time": "Europe/Istanbul",
    "Arab Standard Time": "Asia/Riyadh", "Belarus Standard Time": "Europe/Minsk",
    "Russian Standard Time": "Europe/Moscow", "E. Africa Standard Time": "Africa/Nairobi",
    "Iran Standard Time": "Asia/Tehran", "Astrakhan Standard Time": "Europe/Astrakhan",
    "Azerbaijan Standard Time": "Asia/Baku", "Russia Time Zone 3": "Europe/Samara",
    "Mauritius Standard Time": "Indian/Mauritius", "Saratov Standard Time": "Europe/Saratov",
    "Georgian Standard Time": "Asia/Tbilisi", "Volgograd Standard Time": "Europe/Volgograd",
    "Caucasus Standard Time": "Asia/Yerevan", "Afghanistan Standard Time": "Asia/Kabul",
    "West Asia Standard Time": "Asia/Tashkent", "Ekaterinburg Standard Time": "Asia/Yekaterinburg",
    "Qyzylorda Standard Time": "Asia/Qyzylorda", "Central Asia Standard Time": "Asia/Almaty",
    "Omsk Standard Time": "Asia/Omsk", "Myanmar Standard Time": "Asia/Rangoon",
    "Altai Standard Time": "Asia/Barnaul", "W. Mongolia Standard Time": "Asia/Hovd",
    "North Asia Standard Time": "Asia/Krasnoyarsk", "N. Central Asia Standard Time": "Asia/Novosibirsk",
    "Tomsk Standard Time": "Asia/Tomsk", "North Asia East Standard Time": "Asia/Irkutsk",
    "W. Australia Standard Time": "Australia/Perth", "Taipei Standard Time": "Asia/Taipei",
    "Ulaanbaatar Standard Time": "Asia/Ulaanbaatar", "Aus Central W. Standard Time": "Australia/Eucla",
    "Transbaikal Standard Time": "Asia/Chita", "North Korea Standard Time": "Asia/Pyongyang",
    "Korea Standard Time": "Asia/Seoul", "Yakutsk Standard Time": "Asia/Yakutsk",
    "Cen. Australia Standard Time": "Australia/Adelaide", "AUS Central Standard Time": "Australia/Darwin",
    "E. Australia Standard Time": "Australia/Brisbane", "West Pacific Standard Time": "Pacific/Port_Moresby",
    "Tasmania Standard Time": "Australia/Hobart", "Vladivostok Standard Time": "Asia/Vladivostok",
    "Lord Howe Standard Time": "Australia/Lord_Howe", "Bougainville Standard Time": "Pacific/Bougainville",
    "Russia Time Zone 10": "Asia/Srednekolymsk", "Magadan Standard Time": "Asia/Magadan",
    "Norfolk Standard Time": "Pacific/Norfolk", "Sakhalin Standard Time": "Asia/Sakhalin",
    "Central Pacific Standard Time": "Pacific/Guadalcanal", "Russia Time Zone 11": "Asia/Kamchatka",
    "UTC+12": "Etc/GMT-12", "Fiji Standard Time": "Pacific/Fiji", "Chatham Islands Standard Time": "Pacific/Chatham",
    "UTC+13": "Etc/GMT-13", "Tonga Standard Time": "Pacific/Tongatapu", "Samoa Standard Time": "Pacific/Apia",
    "Line Islands Standard Time": "Pacific/Kiritimati",
}


def _windows():
    import winreg
    from ctypes import wintypes

    def registry(key, name, default="Unknown"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as handle:
                return winreg.QueryValueEx(handle, name)[0]
        except OSError:
            return default

    class Memory(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
            (name, ctypes.c_ulonglong) for name in ("physical", "available", "page", "freePage", "virtual", "freeVirtual", "extended")
        ]

    class Display(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("name", ctypes.c_wchar * 32), ("label", ctypes.c_wchar * 128),
                    ("flags", wintypes.DWORD), ("id", ctypes.c_wchar * 128), ("key", ctypes.c_wchar * 128)]

    memory = Memory()
    memory.length = ctypes.sizeof(memory)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))
    display = Display()
    display.size = ctypes.sizeof(display)
    ctypes.windll.user32.EnumDisplayDevicesW(None, 0, ctypes.byref(display), 0)
    screens = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def monitor(handle, dc, rect, data):
        size = rect.contents
        screens.append({"width": size.right - size.left, "height": size.bottom - size.top})
        return True

    ctypes.windll.user32.EnumDisplayMonitors(None, None, callback_type(monitor), 0)
    lang = ctypes.create_unicode_buffer(85)
    ctypes.windll.kernel32.GetUserDefaultLocaleName(lang, len(lang))
    version = sys.getwindowsversion()
    zone = registry(r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation", "TimeZoneKeyName", "UTC")
    return {
        "os": "windows", "osVersion": f"{version.major}.{version.minor}", "osBuild": str(version.build),
        "cpu": registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString"),
        "ramGb": round(memory.physical / 1024 ** 3), "gpu": display.label or "Unknown", "screens": screens[:16],
        "language": lang.value or "en", "timeZone": WINDOWS_ZONES.get(zone, "UTC"),
    }


def _macos():
    # CoreGraphics avoids the slow system_profiler display/hardware inventory.
    from ctypes.util import find_library
    screens = []
    try:
        graphics = ctypes.CDLL(find_library("CoreGraphics"))
        displays = (ctypes.c_uint32 * 16)()
        count = ctypes.c_uint32()
        graphics.CGGetActiveDisplayList(16, displays, ctypes.byref(count))
        graphics.CGDisplayPixelsWide.restype = ctypes.c_size_t
        graphics.CGDisplayPixelsHigh.restype = ctypes.c_size_t
        screens = [{"width": graphics.CGDisplayPixelsWide(display), "height": graphics.CGDisplayPixelsHigh(display)}
                   for display in displays[:count.value]]
    except (OSError, AttributeError):
        pass
    localtime = str(Path("/etc/localtime").resolve())
    zone = localtime.split("zoneinfo/", 1)[-1] if "zoneinfo/" in localtime else "UTC"
    cpu = _command("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string")
    adapter = _command("/usr/sbin/ioreg", "-r", "-c", "AGXAccelerator", "-d", "1")
    model = re.search(r'"model"\s*=\s*<?"([^"]+)"', adapter)
    return {
        "os": "macos", "osVersion": _command("/usr/bin/sw_vers", "-productVersion") or "Unknown",
        "osBuild": _command("/usr/bin/sw_vers", "-buildVersion") or "Unknown", "cpu": cpu or "Apple silicon",
        "ramGb": round(int(_command("/usr/sbin/sysctl", "-n", "hw.memsize") or "0") / 1024 ** 3),
        "gpu": model[1] if model else "Unknown", "screens": screens,
        "language": (locale.getlocale()[0] or "en").replace("_", "-"), "timeZone": zone,
    }


def computer_facts(vm=None, *, collect=None):
    value = collect() if collect else (_macos() if sys.platform == "darwin" else _windows())
    value.update(cores=max(1, min(1024, os.cpu_count() or 1)), vm=bool((vm or {}).get("is")), vmVendor=(vm or {}).get("vendor", ""))
    for name, fallback in (("osVersion", "Unknown"), ("osBuild", "Unknown"), ("cpu", "Unknown"), ("gpu", "Unknown"),
                           ("language", "en"), ("timeZone", "UTC"), ("vmVendor", "")):
        value[name] = _text(name, value[name], fallback)
    return value


def peak_memory_mb():
    if sys.platform == "darwin":
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 ** 2)
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ("peak", "working", "pagedPeak", "paged", "nonpagedPeak", "nonpaged", "page", "pagePeak")
        ]
    counters = Counters()
    counters.size = ctypes.sizeof(counters)
    ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    read = ctypes.windll.psapi.GetProcessMemoryInfo
    read.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    read.restype = wintypes.BOOL
    read(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.size)
    return round(counters.peak / 1024 ** 2)
