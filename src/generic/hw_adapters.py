"""The graphics cards of this computer that could read handwriting (Windows, DXGI), and the one CRATOR chooses.

DirectML's ``device_id`` is the adapter's index in DXGI's own order (``IDXGIFactory::EnumAdapters1``; ONNX Runtime
1.23's DirectML factory does exactly that and refuses software adapters), so CRATOR lists the adapters the same way
and passes the index of the one it chose. Chosen deliberately: of the hardware adapters of a graphics maker (NVIDIA,
AMD, Intel), a card with at least ``MIN_DEDICATED`` of its own memory (the one with the most), else the best of the
others: graphics built into the processor, or a card with little memory of its own. Those are tried and kept only
while the run is faster with them than without (``hw_card.SpeedProbe``, ADR-059 item 33). Left out: software
adapters (Microsoft Basic Render Driver: also all a remote desktop session or a card without its driver shows), and
adapters of no graphics maker (virtual and remote displays).

Standard library only (ctypes); everywhere but Windows, and when DXGI cannot be asked, the list is empty.
"""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from typing import List, Optional, Tuple

MIN_DEDICATED = 2 << 30  # the reading's session uses ~1.3 GiB of the card's memory at its largest batches (measured)
NO_CARD = "no graphics card this reader can use was found"
_SOFTWARE = 0x2  # DXGI_ADAPTER_FLAG_SOFTWARE
_NOT_FOUND = 0x887A0002  # DXGI_ERROR_NOT_FOUND: no adapter at this index
_MICROSOFT = 0x1414  # Basic Render Driver (WARP) and other software adapters
_MAKERS = {0x10DE: "NVIDIA", 0x1002: "AMD", 0x1022: "AMD", 0x8086: "Intel"}


@dataclass(frozen=True)
class Adapter:
    index: int  # DirectML's device_id
    name: str
    vendor: int
    dedicated: int  # bytes of the card's own memory
    software: bool
    luid: str  # stable for this boot: names the card in the "one reading per card" lock

    @property
    def maker(self) -> str:
        return _MAKERS.get(self.vendor, "")


if sys.platform == "win32":
    from ctypes import wintypes

    class _LUID(ctypes.Structure):
        _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

    class _DESC1(ctypes.Structure):
        _fields_ = [
            ("Description", ctypes.c_wchar * 128),
            ("VendorId", ctypes.c_uint), ("DeviceId", ctypes.c_uint), ("SubSysId", ctypes.c_uint), ("Revision", ctypes.c_uint),
            ("DedicatedVideoMemory", ctypes.c_size_t), ("DedicatedSystemMemory", ctypes.c_size_t),
            ("SharedSystemMemory", ctypes.c_size_t), ("AdapterLuid", _LUID), ("Flags", ctypes.c_uint),
        ]

    class _GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

    _IID_IDXGIFactory1 = _GUID(0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))

    def _method(obj: ctypes.c_void_p, index: int, *argtypes):
        vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtable[index])


def list_adapters() -> List[Adapter]:
    """Every adapter DXGI lists, in its order (empty when not on Windows or DXGI fails)."""
    if sys.platform != "win32":
        return []
    found: List[Adapter] = []
    factory = ctypes.c_void_p()
    try:
        dxgi = ctypes.WinDLL("dxgi")
        create = dxgi.CreateDXGIFactory1
        create.restype = ctypes.c_long
        create.argtypes = [ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
        if create(ctypes.byref(_IID_IDXGIFactory1), ctypes.byref(factory)) != 0 or not factory.value:
            return []
        enum_adapters1 = _method(factory, 12, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))  # IDXGIFactory1::EnumAdapters1
        for index in range(32):
            adapter = ctypes.c_void_p()
            hr = enum_adapters1(factory, index, ctypes.byref(adapter))
            if (hr & 0xFFFFFFFF) == _NOT_FOUND or hr != 0 or not adapter.value:
                break
            try:
                desc = _DESC1()
                if _method(adapter, 10, ctypes.POINTER(_DESC1))(adapter, ctypes.byref(desc)) == 0:  # IDXGIAdapter1::GetDesc1
                    luid = f"{desc.AdapterLuid.HighPart & 0xFFFFFFFF:08x}{desc.AdapterLuid.LowPart:08x}"
                    found.append(Adapter(index, desc.Description.strip(), int(desc.VendorId), int(desc.DedicatedVideoMemory),
                                         bool(desc.Flags & _SOFTWARE) or desc.VendorId == _MICROSOFT, luid))
            finally:
                _method(adapter, 2)(adapter)  # Release
    except (OSError, AttributeError, ValueError):
        return found
    finally:
        if factory.value:
            try:
                _method(factory, 2)(factory)
            except OSError:
                pass
    return found


def choose(adapters: List[Adapter]) -> Tuple[Optional[Adapter], str]:
    """The card to read on, or None with the reason in plain words.

    A virtual display (USB monitor, headset) lists the card it draws with a second time under its own LUID: on this
    PC the RTX 4060 is listed three times and DirectML runs on all three at the same speed, so they are one card. Of
    equal entries the first in DXGI's order is taken, so two readings always name the same card (and its lock)."""
    hardware = [a for a in adapters if not a.software and a.maker]
    if not hardware:
        return None, NO_CARD
    cards = [a for a in hardware if a.dedicated >= MIN_DEDICATED] or hardware  # else built-in: tried, kept if faster
    best = max(cards, key=lambda a: (a.dedicated, -a.index))
    return best, ""


if __name__ == "__main__":  # python -m src.generic.hw_adapters: what CRATOR sees on this computer
    for adapter in list_adapters():
        print(adapter)
    print("chosen:", choose(list_adapters()))
