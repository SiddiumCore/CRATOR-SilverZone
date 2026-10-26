"""Native machine identifiers, hashed before leaving this module."""

import ctypes
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from src.runtime_paths import is_packaged

PARTS = ("uuid", "disk", "guid", "board")
PLACEHOLDERS = {"to be filled by o.e.m.", "default string", "system serial number", "none", "0", ""}


def clean(value: str) -> str:
    value = str(value or "").strip()
    compact = value.replace("-", "").replace("{", "").replace("}", "").lower()
    if value.lower() in PLACEHOLDERS or compact in {"0" * 32, "f" * 32}:
        return ""
    return value


def hash_part(part: str, value: str) -> str:
    value = clean(value)
    return hashlib.sha256(f"crator-fp-v1|{part}|{value}".encode("utf-8")).hexdigest()[:32] if value else ""


def matches(recorded: dict, current: dict) -> bool:
    recorded_parts = [p for p in PARTS if recorded.get(p)]
    count = sum(current.get(p) == recorded[p] for p in recorded_parts)
    return bool(recorded_parts) and count >= min(2, len(recorded_parts))


def vm_verdict(manufacturer: str, product: str, bios: str) -> dict:
    text = " ".join((manufacturer, product, bios)).lower()
    for vendor in (
        "VMware", "VirtualBox", "innotek", "QEMU", "KVM", "Xen", "Parallels", "Bochs", "BHYVE",
        "Amazon EC2", "Google Compute Engine", "OpenStack",
    ):
        # Short names must be whole words: a real PC's maker or model may merely contain "xen" or "kvm".
        found = re.search(rf"\b{vendor.lower()}\b", text) if len(vendor) <= 3 else vendor.lower() in text
        if found:
            return {"is": True, "vendor": vendor}
    if "microsoft corporation" in text and "virtual machine" in text:
        return {"is": True, "vendor": "Microsoft"}
    return {"is": False, "vendor": ""}


def parse_smbios(raw: bytes) -> dict:
    """RawSMBIOSData header followed by variable-length DMI structures."""
    if len(raw) < 8:
        raise ValueError("short SMBIOS header")
    major, minor = raw[1:3]
    length = struct.unpack_from("<I", raw, 4)[0]
    if length > len(raw) - 8:
        raise ValueError("short SMBIOS table")
    table = raw[8:8 + length]
    result = {k: "" for k in ("uuid", "board", "manufacturer", "product", "bios")}
    offset = 0
    while offset + 4 <= len(table):
        kind, size = table[offset:offset + 2]
        if size < 4 or offset + size > len(table):
            raise ValueError("invalid SMBIOS structure")
        end = table.find(b"\0\0", offset + size)
        if end < 0:
            raise ValueError("unterminated SMBIOS strings")
        data = table[offset:offset + size]
        strings = table[offset + size:end].split(b"\0")

        def string_at(index: int) -> str:
            number = data[index] if index < len(data) else 0
            return clean(strings[number - 1].decode("ascii", errors="replace")) if 0 < number <= len(strings) else ""

        if kind == 1:
            result.update(manufacturer=string_at(4), product=string_at(5))
            if size >= 24:
                identifier = data[8:24]
                if identifier not in (b"\0" * 16, b"\xff" * 16):
                    parsed = uuid.UUID(bytes_le=identifier) if (major, minor) >= (2, 6) else uuid.UUID(bytes=identifier)
                    result["uuid"] = str(parsed).upper()
        elif kind == 2:
            result["board"] = string_at(7)
        elif kind == 0:
            result["bios"] = string_at(4)
        offset = end + 2
        if kind == 127:
            break
    return result


def _smbios() -> dict:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    call = kernel.GetSystemFirmwareTable
    call.argtypes = (ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32)
    call.restype = ctypes.c_uint32
    provider = int.from_bytes(b"RSMB", "big")
    size = call(provider, 0, None, 0)
    if not size or size > 16 * 1024 * 1024:
        raise OSError("SMBIOS unavailable")
    buffer = ctypes.create_string_buffer(size)
    if call(provider, 0, buffer, size) != size:
        raise OSError("SMBIOS read failed")
    return parse_smbios(buffer.raw)


def parse_storage_descriptor(data: bytes) -> str:
    if len(data) < 36:
        raise ValueError("short storage descriptor")
    offset = struct.unpack_from("<I", data, 24)[0]
    if not offset:
        return ""
    if offset >= len(data):
        raise ValueError("invalid serial offset")
    return clean(data[offset:].split(b"\0", 1)[0].decode("ascii", errors="replace"))


def _disk_serial() -> str:
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.DeviceIoControl.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    )
    kernel.DeviceIoControl.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)

    def query(path: str, code: int, data: bytes = b"") -> bytes:
        # Zero desired access; shared reads/writes let this work without admin.
        handle = kernel.CreateFileW(path, 0, 3, None, 3, 0, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            output = ctypes.create_string_buffer(65536)
            returned = wintypes.DWORD()
            source = ctypes.create_string_buffer(data) if data else None
            if not kernel.DeviceIoControl(handle, code, source, len(data), output, len(output), ctypes.byref(returned), None):
                raise ctypes.WinError(ctypes.get_last_error())
            return output.raw[:returned.value]
        finally:
            kernel.CloseHandle(handle)

    extents = query("\\\\.\\" + os.environ.get("SystemDrive", "C:"), 0x00560000)
    if len(extents) < 32 or struct.unpack_from("<I", extents)[0] < 1:
        raise OSError("system volume has no disk extents")
    disk_number = struct.unpack_from("<I", extents, 8)[0]
    descriptor = query(f"\\\\.\\PhysicalDrive{disk_number}", 0x002D1400, struct.pack("<III", 0, 0, 0))
    return parse_storage_descriptor(descriptor)


def _machine_guid() -> str:
    import winreg

    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
        return clean(winreg.QueryValueEx(key, "MachineGuid")[0])


def _wmi_fallback(missing: set[str]) -> dict:
    import pythoncom
    import win32com.client

    result = {}
    pythoncom.CoInitialize()
    try:
        service = win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        if "smbios" in missing:
            for item in service.ExecQuery("SELECT UUID FROM Win32_ComputerSystemProduct"):
                result["uuid"] = clean(str(item.UUID).upper())
            for item in service.ExecQuery("SELECT Manufacturer, Model FROM Win32_ComputerSystem"):
                result.update(manufacturer=clean(item.Manufacturer), product=clean(item.Model))
            for item in service.ExecQuery("SELECT SerialNumber FROM Win32_BaseBoard"):
                result["board"] = clean(item.SerialNumber)
            for item in service.ExecQuery("SELECT Manufacturer FROM Win32_BIOS"):
                result["bios"] = clean(item.Manufacturer)
        if "disk" in missing:
            drive = os.environ.get("SystemDrive", "C:")
            for partition in service.ExecQuery(
                f"ASSOCIATORS OF {{Win32_LogicalDisk.DeviceID='{drive}'}} "
                "WHERE AssocClass=Win32_LogicalDiskToPartition"
            ):
                for disk in service.ExecQuery(
                    f"ASSOCIATORS OF {{Win32_DiskPartition.DeviceID='{partition.DeviceID}'}} "
                    "WHERE AssocClass=Win32_DiskDriveToDiskPartition"
                ):
                    result["disk"] = clean(disk.SerialNumber)
    finally:
        pythoncom.CoUninitialize()
    return result


def parse_ioreg(text: str) -> dict:
    def value(name):
        match = re.search(r'"' + name + r'"\s*=\s*"([^"]*)"', text)
        return clean(match[1]) if match else ""
    return {"uuid": value("IOPlatformUUID").upper(), "board": value("IOPlatformSerialNumber")}


def parse_diskutil(text: str) -> str:
    for label in ("Volume UUID", "Disk / Partition UUID"):
        match = re.search(r"^\s*" + label + r":\s*(\S+)\s*$", text, re.MULTILINE)
        if match and clean(match[1]):
            return clean(match[1]).upper()
    return ""


def fingerprint() -> dict:
    started = time.perf_counter()
    fake = os.environ.get("CRATOR_FAKE_FINGERPRINT") if not is_packaged() else None
    if fake:
        data = json.loads(fake)
        fp = data.get("fp", data)
        parts = {p: fp.get(p, "") for p in PARTS}
        if any(not isinstance(v, str) or (v and not re.fullmatch("[0-9a-f]{32}", v)) for v in parts.values()):
            raise ValueError("invalid fake fingerprint")
        vm = data.get("vm", {"is": False, "vendor": ""})
    else:
        raw = {p: "" for p in PARTS}
        missing = set()
        if sys.platform == "win32":
            for source, call in (("smbios", _smbios), ("disk", _disk_serial), ("guid", _machine_guid)):
                try:
                    value = call()
                    raw.update(value) if isinstance(value, dict) else raw.update({source: value})
                except (OSError, ValueError):
                    missing.add(source)
            if missing & {"smbios", "disk"}:
                try:
                    raw.update(_wmi_fallback(missing))
                except Exception:
                    pass  # A missing identifier is allowed; fabricated identifiers are not.
        elif sys.platform == "darwin":
            # The disk part is the Data volume's UUID. "/" is the sealed system snapshot, whose UUID changes with
            # macOS updates (FINDINGS F2); it is still read once as the previous disk part (below).
            # The three reads run at the same time (FINDINGS F37): each diskutil call takes about 0.2 s, and this
            # runs at every agent, runner and grading-worker start. Results are applied in the listed order.
            reads = (
                (["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], parse_ioreg),
                (["diskutil", "info", "/System/Volumes/Data"], parse_diskutil),
                (["diskutil", "info", "/"], lambda text: {"previous_disk": parse_diskutil(text)}),
            )

            def read(command, parser):
                try:
                    return parser(subprocess.check_output(command, text=True, timeout=5))
                except (OSError, subprocess.SubprocessError):
                    return None

            with ThreadPoolExecutor(max_workers=len(reads), thread_name_prefix="crator-fp") as pool:
                values = list(pool.map(lambda item: read(*item), reads))
            for value in values:
                if value is not None:
                    raw.update(value) if isinstance(value, dict) else raw.update(disk=value)
        parts = {p: hash_part(p, raw[p]) for p in PARTS}
        vm = vm_verdict(raw.get("manufacturer", ""), raw.get("product", ""), raw.get("bios", ""))
        previous = hash_part("disk", raw.get("previous_disk", ""))
        if previous and previous != parts["disk"]:
            # A licence state signed before CRATOR read the Data volume still opens once (LicenceStore.load_state).
            return {"fp": parts, "vm": vm, "elapsedMs": (time.perf_counter() - started) * 1000,
                    "previous": [dict(parts, disk=previous)]}
    return {"fp": parts, "vm": vm, "elapsedMs": (time.perf_counter() - started) * 1000}
