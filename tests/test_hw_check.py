"""Settings' graphics card panel (src/generic/hw_check.py, ADR-059 item 36): what Windows lists and which card
Automatic uses, the words for every status, and "Check now" on the run's own card path. The card is played by
tests/fake_card.py (the real recogniser on the processor, with refusals, deaths, hangs and wrong answers); the listing
is given, never this computer's. Invented words only."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from src.generic import handwriting_local as hl
from src.generic import hw_adapters, hw_card, hw_check
from src.generic.hw_check import Driver

GIB = 1 << 30


def _adapter(index, name, vendor, gib, software=False):
    return hw_adapters.Adapter(index, name, vendor, int(gib * GIB), software, f"{index:016x}")


RTX = _adapter(0, "NVIDIA GeForce RTX 4060", 0x10DE, 8)
INTEL = _adapter(1, "Intel(R) UHD Graphics 770", 0x8086, 0.125)
BASIC = _adapter(2, "Microsoft Basic Render Driver", 0x1414, 0, True)
VIRTUAL = _adapter(3, "Contoso Virtual Display", 0x1234, 0)
DRIVERS = [("NVIDIA GeForce RTX 4060", 0x10DE, Driver("32.0.15.6094", "11-5-2024")),
           ("Intel(R) UHD Graphics 770", 0x8086, Driver("31.0.101.5186", "1-12-2024"))]


def _said(result):
    """Everything the panel puts on screen."""
    return " ".join([result["summary"], result["todo"], *result["details"], *(a["note"] for a in result["adapters"])])


# ---------------------------------------------------------------------------------------- the diagnosis


def test_no_adapter_at_all_says_no_card_and_what_to_do():
    result = hw_check.describe(hw_check.diagnose([], True, []))
    assert result["status"] == hw_check.NONE and result["adapters"] == []
    assert result["summary"] == "No graphics card CRATOR can use was found: handwriting is read on the processor."
    assert "install or update its driver from the maker's site" in result["todo"] and "Remote Desktop" in result["todo"]


def test_only_windows_own_display_is_no_card():
    result = hw_check.describe(hw_check.diagnose([BASIC], True, DRIVERS))
    assert result["status"] == hw_check.NONE
    assert result["adapters"][0]["note"] == "Windows' own display without a graphics card driver: not used"
    assert result["adapters"][0]["driverVersion"] == ""  # a software display has no driver of a maker


def test_a_display_of_another_maker_is_not_a_graphics_card():
    result = hw_check.describe(hw_check.diagnose([VIRTUAL], True, []))
    assert result["status"] == hw_check.NONE
    assert result["adapters"][0]["note"] == "a virtual or remote display, not a graphics card: not used"


def test_graphics_built_into_the_processor_is_tried_and_switched_off_when_slower():
    result = hw_check.describe(hw_check.diagnose([INTEL, BASIC], True, DRIVERS))
    assert result["status"] == hw_check.WEAK and result["card"]["weak"] is True
    assert result["summary"] == "Intel(R) UHD Graphics 770: Automatic tries it in runs of 300 sheets or more; not checked yet."
    assert "switches it off when a run is slower with it" in _said(result)
    assert result["adapters"][0]["used"] is True and result["adapters"][0]["memory"] == "128 MB"
    assert result["todo"].startswith("Press Check now")


def test_of_two_cards_the_one_with_more_memory_is_used_and_the_other_says_why_not():
    result = hw_check.describe(hw_check.diagnose([INTEL, RTX, BASIC], True, DRIVERS))
    assert result["status"] == hw_check.FOUND and result["card"]["name"] == "NVIDIA GeForce RTX 4060"
    notes = {a["name"]: a["note"] for a in result["adapters"]}
    assert notes["NVIDIA GeForce RTX 4060"] == "Automatic uses this one"
    assert notes["Intel(R) UHD Graphics 770"] == "less memory of its own than the NVIDIA GeForce RTX 4060: not used"
    assert result["summary"] == "NVIDIA GeForce RTX 4060: Automatic reads handwriting on it in runs of 300 sheets or more; not checked yet."
    rtx = next(a for a in result["adapters"] if a["used"])
    assert (rtx["memory"], rtx["driverVersion"], rtx["driverDate"], rtx["nvidiaVersion"]) == ("8 GB", "32.0.15.6094", "5 November 2024", "560.94")


def test_the_same_card_listed_again_for_a_display_is_used_once():
    again = [RTX, _adapter(1, RTX.name, 0x10DE, 8), _adapter(2, RTX.name, 0x10DE, 8)]
    notes = [a["note"] for a in hw_check.describe(hw_check.diagnose(again, True, DRIVERS))["adapters"]]
    assert notes == ["Automatic uses this one"] + ["the same card again (a display it draws for): used once"] * 2


def test_two_equal_cards_the_first_comes_first():
    other = _adapter(1, "AMD Radeon RX 7600", 0x1002, 8)
    notes = [a["note"] for a in hw_check.describe(hw_check.diagnose([RTX, other], True, []))["adapters"]]
    assert notes[1] == "the NVIDIA GeForce RTX 4060 comes first (as much memory of its own): not used"


def test_without_the_graphics_card_part_nothing_is_tried():
    result = hw_check.describe(hw_check.diagnose([RTX], False, DRIVERS))
    assert result["status"] == hw_check.NOT_INSTALLED and result["package"] is False
    assert result["summary"] == "This copy of CRATOR reads handwriting on the processor only: its graphics-card part is not installed."
    assert result["adapters"][0]["note"] == "Automatic would use this one with the graphics-card part"
    assert result["todo"] == ""


def test_the_card_part_is_found_by_its_library_without_importing_onnxruntime(tmp_path, monkeypatch):
    """onnxruntime-directml's capi folder holds DirectML.dll; plain onnxruntime's does not. Found from the package's
    folder (importlib's finder, or beside a frozen build's executable), never by importing the package."""
    import importlib.util
    import sys as real_sys
    from types import SimpleNamespace

    plain, directml = tmp_path / "plain" / "onnxruntime", tmp_path / "directml" / "onnxruntime"
    for folder in (plain, directml):
        (folder / "capi").mkdir(parents=True)
        (folder / "capi" / "onnxruntime_pybind11_state.pyd").write_bytes(b"")
    (directml / "capi" / "DirectML.dll").write_bytes(b"")
    monkeypatch.delitem(real_sys.modules, "onnxruntime", raising=False)  # as in the agent: never loaded
    for folder, want in ((plain, False), (directml, True)):
        monkeypatch.setattr(importlib.util, "find_spec", lambda name, folder=folder: SimpleNamespace(
            submodule_search_locations=[str(folder)], origin=str(folder / "__init__.py")))
        assert hw_check.package_installed() is want
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    assert hw_check.package_installed() is False
    import src.runtime_paths as runtime_paths  # a frozen build: the package beside the executable

    monkeypatch.setattr(runtime_paths, "is_packaged", lambda: True)
    monkeypatch.setattr(real_sys, "executable", str(tmp_path / "directml" / "CRATOR.exe"))
    assert hw_check.package_installed() is True
    assert "onnxruntime" not in real_sys.modules


def test_the_diagnosis_leaves_onnxruntime_unloaded():
    """In a fresh process, as the agent is: Settings' panel (the diagnosis and its words) imports no onnxruntime."""
    import subprocess
    import sys as real_sys
    from pathlib import Path

    code = ("import sys; from src.generic import hw_check; r = hw_check.describe(hw_check.diagnose()); "
            "print('LOADED' if 'onnxruntime' in sys.modules else 'NOT LOADED', r['status'])")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    done = subprocess.run([real_sys.executable, "-c", code], cwd=str(Path(__file__).resolve().parents[1]), capture_output=True,
                          text=True, timeout=60, creationflags=flags)
    assert "NOT LOADED" in done.stdout, done.stdout + done.stderr


def test_on_a_mac_the_processor_reads_and_nothing_is_listed_or_offered():
    result = hw_check.describe(hw_check.diagnose([RTX], True, DRIVERS, windows=False))
    assert result["status"] == hw_check.NOT_INSTALLED and result["adapters"] == [] and result["card"] is None
    assert result["summary"] == "On this computer CRATOR reads handwriting on the processor: the graphics card is used on Windows only."


def test_a_driver_is_matched_by_maker_and_name_or_the_makers_only_one():
    assert hw_check.driver_for(RTX, DRIVERS).version == "32.0.15.6094"
    assert hw_check.driver_for(RTX, [("NVIDIA GeForce RTX 4060 Laptop GPU", 0x10DE, Driver("1.2.3.4", ""))]).version == "1.2.3.4"
    two = [("A", 0x10DE, Driver("1", "")), ("B", 0x10DE, Driver("2", ""))]
    assert hw_check.driver_for(RTX, two) == Driver()  # cannot tell which: nothing said
    assert hw_check._vendor_of("PCI\\VEN_10DE&DEV_2882&SUBSYS_00001") == 0x10DE and hw_check._vendor_of("ROOT\\BasicRender") == 0


def test_the_words_for_memory_dates_and_nvidias_numbers():
    assert hw_check.memory_words(8 * GIB - 50 * (1 << 20)) == "8 GB" and hw_check.memory_words(512 << 20) == "512 MB"
    assert hw_check.date_words("11-5-2024") == "5 November 2024" and hw_check.date_words("") == ""
    assert hw_check.nvidia_version("32.0.15.6094") == "560.94" and hw_check.nvidia_version("32.0.15.7680") == "576.80"
    assert hw_check.nvidia_version("x") == ""
    intel = hw_check.describe(hw_check.diagnose([INTEL], True, DRIVERS))["adapters"][0]
    assert intel["nvidiaVersion"] == "" and intel["driverDate"] == "12 January 2024"


def test_this_computers_drivers_are_read_without_error_or_a_console_program(monkeypatch):
    import subprocess

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("a program was started"))
    for name, vendor, driver in hw_check.drivers():  # empty off Windows
        assert isinstance(name, str) and isinstance(vendor, int) and isinstance(driver.version, str)
    hw_check.diagnose()  # this computer's own listing, read the same way


# ---------------------------------------------------------------------------------------- the words after a check


FOUND = hw_check.diagnose([RTX], True, DRIVERS)


def _read(card_rate, cpu_rate, **extra):
    return {"outcome": "read", "when": "15 November 2026 at 19:20", "sheets": 128, "values": 1536, "processes": 16,
            "cardRate": card_rate, "processorRate": cpu_rate, "audits": 14, "detail": "", **extra}


def test_a_card_that_read_faster_says_how_much():
    result = hw_check.describe(FOUND, _read(41.0, 21.5))
    assert result["status"] == hw_check.READY
    assert result["summary"] == "NVIDIA GeForce RTX 4060: CRATOR can read handwriting on it, about 1.9 times as fast as the processor on CRATOR's test sheets."
    assert "Checked 15 November 2026 at 19:20." in result["details"]
    assert any("read 128 test sheets twice and the processor once: every one of the 1536 values the same on the graphics "
               "card as on the processor" in line for line in result["details"])
    assert any("41.0 on the graphics card, 21.5 on the processor (16 reader processes" in line for line in result["details"])
    assert result["todo"] == ""
    assert "about 4 times as fast" in hw_check.describe(FOUND, _read(43.0, 10.2))["summary"]


def test_a_card_about_as_fast_or_slower_is_said_so():
    same = hw_check.describe(FOUND, _read(20.0, 21.0))
    assert same["status"] == hw_check.SAME and same["summary"].endswith("about as fast as the processor on CRATOR's test sheets.")
    slower = hw_check.describe(FOUND, _read(9.0, 21.0))
    assert slower["status"] == hw_check.SLOWER
    assert slower["summary"] == "NVIDIA GeForce RTX 4060: it works, but it read CRATOR's test sheets more slowly than the processor."
    assert "set Off above" in slower["todo"]


@pytest.mark.parametrize("outcome, reason", [
    ("refused", "the graphics card could not be used"),
    ("refused", "the graphics card reader did not start"),
    ("failed", "the graphics card stopped answering"),
    ("failed", "its results did not match the processor's closely enough"),
    ("different", "its readings of the test sheets were not the processor's"),
    ("timeout", "the check did not finish within 120 seconds"),
])
def test_a_card_that_cannot_be_used_says_the_reason_crator_got_and_to_update_the_driver(outcome, reason):
    result = hw_check.describe(FOUND, {"outcome": outcome, "reason": reason, "when": "15 November 2026 at 19:20",
                                       "detail": "RuntimeError: D3D12 device removed (0x887A0005)"})
    assert result["status"] == hw_check.FAILED
    assert result["summary"] == f"NVIDIA GeForce RTX 4060: CRATOR could not use it ({reason})."
    assert result["todo"].startswith("Update the graphics driver from the maker's site (nvidia.com)")
    assert "Check now again" in result["todo"]
    assert "D3D12" not in _said(result)  # the driver's own words are kept for support, never on screen


def test_a_card_in_use_by_another_reading_says_check_after_it():
    result = hw_check.describe(FOUND, {"outcome": "busy", "reason": hw_check.REACHING_CARD, "when": "now"})
    assert result["status"] == hw_check.BUSY
    assert result["summary"] == "NVIDIA GeForce RTX 4060: in use by another reading; check again after it ends."


def test_no_jargon_on_screen():
    for result in (hw_check.describe(FOUND, _read(41.0, 21.5)), hw_check.describe(FOUND),
                   hw_check.describe(hw_check.diagnose([BASIC], True, [])), hw_check.describe(hw_check.diagnose([RTX], False, []))):
        said = _said(result).lower()
        for word in ("directml", "gpu", "onnx", "dxgi", "provider", "luid", "exception"):
            assert word not in said, (word, said)


# ---------------------------------------------------------------------------------------- Check now on the run's card path


@pytest.fixture()
def one_card(monkeypatch):
    """This computer as the check sees it: the card package and one NVIDIA card (never the real listing)."""
    monkeypatch.setattr(hw_card, "provider_available", lambda: True)
    monkeypatch.setattr(hw_adapters, "list_adapters", lambda: [RTX, BASIC])


def _check(knobs=None, sheets=4, **extra):
    """run_check with the reader processes as threads of this process and the fake card (tests/fake_card.py)."""
    from fake_card import ThreadLink

    made = {}

    def link(setup):
        made["link"] = ThreadLink({**setup, **(knobs or {})})
        return made["link"]

    pools = []

    def pool(processes):
        pools.append(ThreadPoolExecutor(max_workers=2))
        return pools[-1]

    said = []
    facts = hw_check.run_check(2, sheets=sheets, pool_factory=pool, link_factory=link, say=said.append, **extra)
    return facts, made.get("link"), pools, said


pytestmark_reader = pytest.mark.skipif(not hl.available(), reason="the offline reader is not installed")


@pytestmark_reader
def test_a_healthy_card_reads_every_value_as_the_processor_and_gives_both_speeds(one_card):
    facts, link, pools, said = _check()
    assert facts["outcome"] == "read", facts
    assert facts["card"] == "NVIDIA GeForce RTX 4060" and facts["differ"] == 0 and facts["values"] == 4 * hw_check.SHEET_VALUES
    assert facts["audits"] >= 1 and facts["shapes"] >= 1 and facts["lines"] > 0  # every batch shape checked before use
    assert facts["cardRate"] > 0 and facts["processorRate"] > 0 and facts["output"] == "columns"
    assert said[0] == "Starting the reader processes and the graphics card"
    assert not link.alive() and all(pool._shutdown for pool in pools)  # the card and the readers ended
    assert hw_check.describe(hw_check.diagnose([RTX], True, []), facts)["status"] in (hw_check.READY, hw_check.SAME, hw_check.SLOWER)


@pytestmark_reader
def test_a_card_whose_numbers_differ_slightly_still_reads_as_the_processor(one_card):
    facts, _link, _pools, _said = _check({"noise": 1e-4, "seed": 3})
    assert facts["outcome"] == "read" and facts["differ"] == 0, facts


@pytestmark_reader
@pytest.mark.parametrize("knobs, outcome, reason", [
    ({"busy": True}, "busy", "the graphics card is in use by another reading"),
    ({"wrong_provider": True}, "refused", "the graphics card could not be used"),
    ({"die_after": 1}, "failed", "the graphics card reader stopped"),
    ({"error_after": 1}, "failed", "the graphics card reported an error"),
    ({"bad_after": 0, "bad_noise": 0.3}, "failed", "its results did not match the processor's closely enough"),
    ({"nan_at": 0}, "failed", "its answer held values that are not numbers"),
])
def test_a_card_that_fails_is_said_with_the_reason_crator_got(one_card, knobs, outcome, reason):
    facts, link, pools, _said = _check(knobs)
    assert (facts["outcome"], facts["reason"]) == (outcome, reason), facts
    assert link is None or not link.alive()
    assert all(pool._shutdown for pool in pools)


@pytestmark_reader
def test_the_drivers_own_words_are_kept_for_support(one_card):
    facts, _link, _pools, _said = _check({"error_after": 0})
    assert facts["outcome"] == "failed" and facts["detail"] == "DirectML device removed"


@pytestmark_reader
def test_a_card_that_stops_answering_ends_within_the_checks_time(one_card, monkeypatch):
    monkeypatch.setattr(hw_card, "FIRST_SHAPE_TIMEOUT", 3.0)
    started = time.monotonic()
    facts, link, pools, _said = _check({"hang_after": 0})
    assert facts["outcome"] == "failed" and facts["reason"] == "the graphics card stopped answering", facts
    assert time.monotonic() - started < 20 and not link.alive()


@pytestmark_reader
def test_a_check_that_runs_out_of_time_says_so_and_ends_everything(one_card, monkeypatch):
    facts, link, pools, _said = _check({"hang_after": 0}, pass_seconds=2.0)
    assert facts["outcome"] == "timeout" and facts["reason"] == "the check did not finish within 2 seconds", facts
    assert not link.alive() and all(pool._shutdown for pool in pools)


@pytestmark_reader
def test_a_reading_that_is_not_the_processors_is_said(one_card):
    """A card wrong where nothing checked it (the one case the checks cannot rule out, ADR-059 step 4): the test sheets'
    values are compared one by one. Played here by a processor reading that differs in one value."""
    from fake_card import ThreadLink
    from src.generic import handwriting as hw

    class Pool(ThreadPoolExecutor):
        def submit(self, fn, *args):
            if fn is not hw._local_read:
                return super().submit(fn, *args)
            return super().submit(lambda *a: [dict(row, text=row["text"] + "x") if i == 0 else row for i, row in enumerate(fn(*a))], *args)

    facts = hw_check.run_check(2, sheets=2, pool_factory=lambda n: Pool(max_workers=2), link_factory=ThreadLink)
    assert facts["outcome"] == "different" and facts["differ"] == 2 * 2, facts  # one value a sheet, in both card readings
    assert facts["reason"] == "its readings of the test sheets were not the processor's"
    result = hw_check.describe(FOUND, {**facts, "when": "now"})
    assert result["status"] == hw_check.FAILED and "(its readings of the test sheets were not the processor's)" in result["summary"]


def test_no_card_or_no_card_part_starts_nothing(monkeypatch):
    monkeypatch.setattr(hw_card, "provider_available", lambda: False)
    started = []
    facts = hw_check.run_check(2, pool_factory=lambda n: started.append(n), link_factory=lambda s: started.append(s))
    assert facts["outcome"] == "refused" and started == []
    monkeypatch.setattr(hw_card, "provider_available", lambda: True)
    monkeypatch.setattr(hw_adapters, "list_adapters", lambda: [BASIC])
    facts = hw_check.run_check(2, pool_factory=lambda n: started.append(n), link_factory=lambda s: started.append(s))
    assert (facts["outcome"], facts["reason"], started) == ("refused", hw_adapters.NO_CARD, [])


@pytestmark_reader
def test_the_real_card_process_is_ended_when_the_check_ends(one_card):
    """The card as a real child process (hw_card.ProcessLink with the fake card): no process is left behind."""
    from fake_card import fake_card

    made = {}

    def link(setup):
        made["link"] = hw_card.ProcessLink({**setup, "process": True}, target=fake_card)
        return made["link"]

    facts = hw_check.run_check(2, sheets=2, pool_factory=lambda n: ThreadPoolExecutor(max_workers=2), link_factory=link)
    assert facts["outcome"] == "read", facts
    assert not made["link"].alive()


def test_the_speed_is_taken_over_the_middle_of_a_reading():
    assert hw_check.rate([0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 100.0]) == pytest.approx(1.0)  # a slow end left out
    assert hw_check.rate([0.0, 0.1]) == 0.0
    assert hw_check.sheets_for(16) == 128 and hw_check.sheets_for(2) == 48 and hw_check.sheets_for(40) == 160


def test_the_test_sheets_are_generated_never_read_from_a_scan():
    charsets, sheets = hw_check.generated_sheets(6)
    assert len(sheets) == 6 and len(charsets) == hw_check.SHEET_VALUES and all(len(crops) == len(charsets) for crops in sheets)
    assert sheets[0] is sheets[4]  # four kinds of sheet, repeated
