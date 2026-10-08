import base64
import json
import struct
import sys
import uuid

import pytest

from licence_helpers import FIXTURES, FP_A, FP_B, KEYS, key, lease, sign
from src.licensing.clock import DAY, effective_now
from src.licensing.envelope import LicenceVerificationError, b64url, unb64url, verify
from src.licensing.fingerprint import clean, hash_part, matches, parse_diskutil, parse_ioreg, parse_smbios, parse_storage_descriptor, vm_verdict
from src.licensing.key_format import normalize_key
from src.licensing.store import LicenceStore, protect_key, unprotect_key


@pytest.fixture(autouse=True)
def test_keys(monkeypatch):
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")


@pytest.mark.parametrize("kind", ["lease", "ticket", "seal"])
def test_existing_wire_fixtures(kind):
    data = json.loads((FIXTURES / "envelopes_TEST.json").read_text())[kind]
    assert verify(data, kind)["t"] == kind
    changed = dict(data)
    raw = bytearray(unb64url(data["payload"]))
    raw[-1] ^= 1
    changed["payload"] = b64url(raw)
    with pytest.raises(LicenceVerificationError, match="bad_signature"):
        verify(changed, kind)


@pytest.mark.parametrize("change,code", [({"t": "ticket"}, "wrong_type"), ({"aud": "other"}, "wrong_audience"), ({"v": 2}, "wrong_version"), ({"kid": "different"}, "wrong_key")])
def test_envelope_identity(change, code):
    with pytest.raises(LicenceVerificationError, match=code):
        verify(sign({"aud": "crator", "t": "lease", "kid": "test-2026a", "v": 1, **change}))


def test_unknown_key_and_invalid_encoding():
    with pytest.raises(LicenceVerificationError, match="unknown_key"):
        verify({**lease(), "kid": "unknown"})
    with pytest.raises(LicenceVerificationError, match="bad_encoding"):
        verify({**lease(), "sig": "not==base64"})
    assert unb64url(b64url(b"abc\xff")) == b"abc\xff"


@pytest.mark.parametrize("count,allowed", [(0, False), (1, False), (2, True), (3, True), (4, True)])
def test_two_of_four(count, allowed):
    current = dict(FP_B)
    for p in list(FP_A)[:count]:
        current[p] = FP_A[p]
    assert matches(FP_A, current) is allowed


def test_sparse_match_requires_all_and_never_zero():
    assert matches({"uuid": "1"}, {"uuid": "1"})
    assert not matches({"uuid": "1"}, {"uuid": "2"})
    assert matches({"uuid": "1", "disk": "2"}, {"uuid": "1", "disk": "2"})
    assert not matches({"uuid": "1", "disk": "2"}, {"uuid": "1"})
    assert not matches({}, {})


@pytest.mark.parametrize("placeholder", ["00000000-0000-0000-0000-000000000000", "FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF", " to be filled by o.e.m. ", "DEFAULT STRING", "System Serial Number", "None", "0", " \t\n"])
def test_placeholders(placeholder):
    assert clean(placeholder) == ""
    assert hash_part("uuid", placeholder) == ""


def smbios_blob(version, identifier):
    def record(kind, data, strings):
        return bytes([kind, len(data) + 4, 0, 0]) + data + b"\0".join(s.encode() for s in strings) + b"\0\0"
    type1 = bytes([1, 2, 0, 0]) + identifier + b"\0"
    table = record(0, bytes([1]), ["TEST BIOS"]) + record(1, type1, ["TEST maker", "TEST product"]) + record(2, bytes([0, 0, 0, 1]), ["TEST board"]) + record(127, b"", [])
    return bytes([0, *version, 0]) + struct.pack("<I", len(table)) + table


@pytest.mark.parametrize("version", [(2, 5), (2, 6), (3, 4)])
def test_smbios_uuid_byte_order(version):
    identifier = uuid.UUID("01234567-89ab-cdef-0123-456789abcdef")
    raw = identifier.bytes_le if version >= (2, 6) else identifier.bytes
    parsed = parse_smbios(smbios_blob(version, raw))
    assert parsed == {"uuid": str(identifier).upper(), "board": "TEST board", "manufacturer": "TEST maker", "product": "TEST product", "bios": "TEST BIOS"}


@pytest.mark.parametrize("raw", [b"\0" * 16, b"\xff" * 16])
def test_smbios_placeholder_uuid(raw):
    assert parse_smbios(smbios_blob((3, 0), raw))["uuid"] == ""


@pytest.mark.parametrize("raw", [b"", b"\0" * 8, bytes([0, 3, 0, 0]) + struct.pack("<I", 99)])
def test_smbios_corruption(raw):
    if raw == b"\0" * 8:
        assert parse_smbios(raw)["uuid"] == ""
    else:
        with pytest.raises(ValueError):
            parse_smbios(raw)


def test_disk_descriptor():
    data = bytearray(36)
    struct.pack_into("<I", data, 24, 36)
    assert parse_storage_descriptor(data + b" TEST disk \0") == "TEST disk"
    struct.pack_into("<I", data, 24, 999)
    with pytest.raises(ValueError):
        parse_storage_descriptor(data)


def test_mac_output_parsers():
    # Captured-output shapes with deliberately synthetic identifiers.
    text = '+-o IOPlatformExpertDevice\n    "IOPlatformUUID" = "01234567-89ab-cdef-0123-456789abcdef"\n    "IOPlatformSerialNumber" = "TEST_MAC_SERIAL"\n'
    assert parse_ioreg(text) == {"uuid": "01234567-89AB-CDEF-0123-456789ABCDEF", "board": "TEST_MAC_SERIAL"}
    assert parse_ioreg('"IOPlatformSerialNumber" = "None"') == {"uuid": "", "board": ""}
    assert parse_diskutil('Device Identifier: disk3s1\n Volume UUID: 01234567-89ab-cdef-0123-456789abcdef\n') == "01234567-89AB-CDEF-0123-456789ABCDEF"
    assert parse_diskutil("Volume UUID: None\n") == ""
    assert parse_diskutil("Disk / Partition UUID: TEST-PARTITION\nVolume UUID: TEST-VOLUME\n") == "TEST-VOLUME"


@pytest.mark.parametrize("maker,product,bios,vendor", [("VMware", "", "", "VMware"), ("", "VirtualBox", "", "VirtualBox"), ("", "", "QEMU", "QEMU"), ("Microsoft Corporation", "Virtual Machine", "", "Microsoft"), ("Microsoft Corporation", "Surface", "", ""),
    ("Xen", "HVM domU", "Xen", "Xen"), ("QEMU", "Standard PC (Q35 + ICH9, 2009)", "SeaBIOS", "QEMU"), ("", "KVM", "", "KVM"),
    # Real PCs whose names merely contain the letters of a short VM name stay real PCs.
    ("Xenith Computers", "XenoBook 14", "American Megatrends", ""), ("Lenovo", "ThinkCentre M70q KVMswitch", "LENOVO", "")])
def test_vm_verdict(maker, product, bios, vendor):
    assert vm_verdict(maker, product, bios) == {"is": bool(vendor), "vendor": vendor}


def test_server_key_vectors():
    normalized = key()
    raw = f' crtr-{normalized[:5].replace("0", "o").replace("1", "i")} {normalized[5:10].replace("1", "l")}-{normalized[10:15]} {normalized[15:]} '
    assert normalize_key(raw) == normalized
    for bad in ("CRTR-ABC", "CRTR-UAAAA-AAAAA-AAAAA-AAAAA", "CRTR-00000-00000-00000-00000", None):
        with pytest.raises(ValueError):
            normalize_key(bad)


def test_clock_boundary():
    assert effective_now(100, 200, 300) == (300, None)
    assert effective_now(1, DAY + 1, 0)[1] is None
    assert effective_now(1, DAY + 2, 0)[1] == "clock_behind"


def test_store_hmac_and_corruption(tmp_path):
    store = LicenceStore(tmp_path)
    state = store.load_state(FP_A, 100)
    state["lastSeen"] = 200
    store.write_state(state, FP_A)
    assert store.load_state(FP_A)["lastSeen"] == 200
    data = json.loads((store.folder / "state.json").read_text())
    data["lastSeen"] = 999
    (store.folder / "state.json").write_text(json.dumps(data))
    loaded = store.load_state(FP_A, 100)
    assert loaded["installId"] == state["installId"]
    assert loaded["lastSeen"] == 100
    store.write_lease(lease())
    assert store.read_lease() == lease()
    (store.folder / "lease.json").write_bytes(b"not json")
    assert store.read_lease() is None
    (store.folder / "state.json").write_bytes(b"[broken")
    assert store.load_state(FP_A, 123)["lastSeen"] == 123
    assert not list(store.folder.glob("*.json.*"))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI only")
def test_dpapi_round_trip():
    protected = protect_key(key(), "test-install")
    assert protected["method"] == "dpapi"
    assert key() not in json.dumps(protected)
    assert unprotect_key(protected, "test-install") == key()
