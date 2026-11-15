"""This computer's graphics card (Settings, ADR-059 item 36): which graphics card CRATOR found, whether it can read
handwriting on it, why not when it cannot, and what to do.

Two parts:

* **The diagnosis** (``diagnose``: cheap, no card process, a fraction of a second): every adapter Windows lists (DXGI,
  ``hw_adapters.list_adapters``, in the order DirectML uses), its maker, its own memory, its driver's version and date
  (the registry's display class key, read with ``winreg``: no package, no console program), which one Automatic would
  use (``hw_adapters.choose``) and why each other one is not used, and whether this copy has the graphics-card part
  (``hw_card.provider_available``).
* **The check** (``run_check``, "Check now"; run by the agent in a worker process, ``python main.py --hwCheck``): the
  REAL card path a run uses, nothing of its own: ``hw_card.decide`` and ``hw_card.start_card`` (the card process and its
  named lock, ready with the graphics card and not the processor, its first batches' columns bit for bit its full
  output), ``CardReader`` with the run's reader-process functions (``prepare_in_worker``, ``read_groups_in_worker``,
  ``audit_in_worker``: every batch shape's first batch checked against the processor before use, the answer checks, the
  guard). It reads generated test sheets (invented words drawn with a font: never a scan, never real data) three times:
  on the card (the card prepares its batch shapes), on the processor alone with the reader processes a run uses here
  (exactly as a run without the card), and on the card again; every value of the card's readings must be the
  processor's, and the speeds are the sheets finished a second over the middle of each reading (its start and end left
  out). The card process and the reader processes are ended however the check ends; each step has a deadline.

``describe`` turns the diagnosis and a check's facts into the status, a one-line summary, details and what to do, in the
words of the Settings screen and the Guide. Standard library, NumPy and OpenCV only (OpenCV draws the test sheets).
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

# The statuses (``describe``): after a check READY / SAME / SLOWER / FAILED / BUSY; before one FOUND / WEAK; and NONE /
# NOT_INSTALLED, which no check can change (nothing to start).
READY, SAME, SLOWER, FAILED, BUSY = "ready", "same", "slower", "failed", "busy"
FOUND, WEAK, NONE, NOT_INSTALLED = "found", "weak", "none", "not-installed"

PASS_SECONDS = 120.0  # one reading of the test sheets (the card's start has hw_card.START_TIMEOUT of its own)
FASTER = 1.1  # the card "about N times as fast" from here; SAME down to SLOWER_BELOW; below that, slower
SLOWER_BELOW = 0.9
FIRST_SHARE, LAST_SHARE = 0.2, 0.9  # the middle of a reading, where the speed is taken (its start and end left out)
SHEET_VALUES = 12  # values on a test sheet (the owner's template has 14 values, 13.7 lines a sheet)
CHECK_LINE = "CRATOR_HW_CHECK message="  # the worker's progress lines, followed by the agent's job
REACHING_CARD = "the graphics card is in use by another reading"  # hw_card's own words (the card's named lock)

_DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_SITES = {"NVIDIA": "nvidia.com", "AMD": "amd.com", "Intel": "intel.com"}
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")


# --------------------------------------------------------------------------------------------- the diagnosis


@dataclass(frozen=True)
class Driver:
    version: str = ""
    date: str = ""  # as Windows keeps it: month-day-year


def drivers() -> List[Tuple[str, int, Driver]]:
    """Each display driver Windows has installed: ``(its name, its maker's PCI id, Driver)``. Read from the registry's
    display class key (``winreg``, the standard library); empty off Windows or when the key cannot be read."""
    if sys.platform != "win32":
        return []
    try:
        import winreg
    except ImportError:
        return []
    found: List[Tuple[str, int, Driver]] = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAY_CLASS)
    except OSError:
        return []
    with root:
        for index in range(64):
            try:
                name = winreg.EnumKey(root, index)
            except OSError:
                break
            if not name.isdigit():
                continue  # "Properties" and the like (and often not readable)
            try:
                with winreg.OpenKey(root, name) as key:
                    values = {}
                    for wanted in ("DriverDesc", "DriverVersion", "DriverDate", "MatchingDeviceId"):
                        try:
                            values[wanted] = str(winreg.QueryValueEx(key, wanted)[0])
                        except OSError:
                            values[wanted] = ""
            except OSError:
                continue
            found.append((values["DriverDesc"].strip(), _vendor_of(values["MatchingDeviceId"]),
                          Driver(values["DriverVersion"].strip(), values["DriverDate"].strip())))
    return found


def _vendor_of(device_id: str) -> int:
    """The maker's PCI id in a driver's ``MatchingDeviceId`` (``pci\\ven_10de&dev_2882...``), 0 when there is none."""
    text = device_id.lower()
    at = text.find("ven_")
    if at < 0:
        return 0
    try:
        return int(text[at + 4: at + 8], 16)
    except ValueError:
        return 0


def driver_for(adapter, installed: Sequence[Tuple[str, int, Driver]]) -> Driver:
    """The driver of a listed adapter: the one of its maker with its name, else its maker's only one."""
    same_maker = [entry for entry in installed if entry[1] == adapter.vendor]
    named = [entry for entry in same_maker if entry[0].casefold() == adapter.name.strip().casefold()]
    if named:
        return named[0][2]
    if len(same_maker) == 1:
        return same_maker[0][2]
    return Driver()


def memory_words(size: int) -> str:
    """A card's own memory as Windows counts it: "8 GB", "128 MB"."""
    if size >= 1 << 30:
        return f"{round(size / (1 << 30))} GB"
    return f"{max(0, size) >> 20} MB"


def date_words(date: str) -> str:
    """A driver's date (Windows keeps month-day-year) in the app's words: "5 November 2024"; "" when unknown."""
    try:
        month, day, year = (int(part) for part in date.split("-"))
        return f"{day} {_MONTHS[month - 1]} {year}"
    except (ValueError, IndexError):
        return ""


def nvidia_version(version: str) -> str:
    """NVIDIA's own driver number from Windows' (32.0.15.6094 is NVIDIA 560.94): the number NVIDIA's site shows."""
    parts = version.split(".")
    if len(parts) != 4 or not all(part.isdigit() for part in parts):
        return ""
    digits = (parts[2] + parts[3].rjust(4, "0"))[-5:]
    return f"{int(digits[:3])}.{digits[3:]}"


DIRECTML_LIBRARY = "DirectML.dll"  # in onnxruntime-directml's capi folder; plain onnxruntime ships none


def _onnxruntime_folders() -> List[Path]:
    """Where this copy's onnxruntime package lies, found without importing it: importlib's finder (a top-level name is
    looked up, not loaded), and in a frozen build the package folder beside the executable (Nuitka's standalone layout:
    CRATOR.exe and CRATORRunner.exe in one folder with ``onnxruntime\\capi`` beside them)."""
    folders: List[Path] = []
    try:
        import importlib.util

        spec = importlib.util.find_spec("onnxruntime")
    except (ImportError, ValueError):
        spec = None
    if spec is not None:
        folders.extend(Path(location) for location in (spec.submodule_search_locations or []))
        if spec.origin and spec.origin not in ("built-in", "frozen"):
            folders.append(Path(spec.origin).parent)
    from src.runtime_paths import is_packaged

    if is_packaged():
        folders.append(Path(sys.executable).resolve().parent / "onnxruntime")
    return folders


def package_installed() -> bool:
    """Whether this copy has the graphics-card part (``onnxruntime-directml``), without importing onnxruntime: the agent
    does not load it otherwise, and Settings' first open would pay its memory and a second for it. The package's
    ``capi`` folder holds DirectML's library beside the runtime in that package and never in plain ``onnxruntime``
    (Windows' own copy in System32 is not looked at). A file, not the package's metadata: a frozen build has no
    metadata, and the packaging step puts the library there explicitly (ADR-059, Packaging). Once onnxruntime is loaded
    in this process anyway, its own answer is taken (``hw_card.provider_available``). The worker of Check now imports
    it for real (``hw_card.decide``), so a library present but not usable is found there."""
    if "onnxruntime" in sys.modules:
        from src.generic.hw_card import provider_available

        return provider_available()
    return any((folder / "capi" / DIRECTML_LIBRARY).is_file() for folder in _onnxruntime_folders())


def diagnose(adapters=None, provider: Optional[bool] = None, installed=None, windows: Optional[bool] = None) -> Dict[str, Any]:
    """The adapters Windows lists, the one Automatic would use and why each other one is not used, and whether this
    copy has the graphics-card part (``package_installed``: onnxruntime is not imported). ``adapters`` / ``provider`` /
    ``installed`` (the drivers) / ``windows``: given by tests."""
    from src.generic.hw_adapters import MIN_DEDICATED, choose, list_adapters

    windows = sys.platform == "win32" if windows is None else bool(windows)
    if not windows:  # DirectML is Windows' own: on a Mac the processor reads, nothing to list or check
        return {"package": False, "adapters": [], "card": None, "windows": False}
    adapters = list_adapters() if adapters is None else list(adapters)
    provider = package_installed() if provider is None else bool(provider)
    installed = drivers() if installed is None else list(installed)
    chosen, _why = choose(adapters)
    listed = []
    for adapter in adapters:
        driver = driver_for(adapter, installed) if not adapter.software else Driver()
        listed.append({
            "name": adapter.name or "(no name)",
            "maker": adapter.maker,
            "memory": memory_words(adapter.dedicated),
            "memoryBytes": int(adapter.dedicated),
            "driverVersion": driver.version,
            "driverDate": date_words(driver.date),
            "nvidiaVersion": nvidia_version(driver.version) if adapter.maker == "NVIDIA" else "",
            "used": chosen is not None and adapter.index == chosen.index,
            "note": _adapter_note(adapter, chosen, provider),
        })
    card = None
    if chosen is not None:
        card = {"name": chosen.name, "maker": chosen.maker, "memory": memory_words(chosen.dedicated),
                "weak": chosen.dedicated < MIN_DEDICATED}
    return {"package": provider, "adapters": listed, "card": card, "windows": True}


def _adapter_note(adapter, chosen, provider: bool) -> str:
    """Why Automatic uses this adapter, or why not (``hw_adapters.choose``'s rules, said)."""
    if adapter.software:
        return "Windows' own display without a graphics card driver: not used"
    if not adapter.maker:
        return "a virtual or remote display, not a graphics card: not used"
    if chosen is None:
        return ""
    if adapter.index == chosen.index:
        return "Automatic uses this one" if provider else "Automatic would use this one with the graphics-card part"
    if (adapter.vendor, adapter.name, adapter.dedicated) == (chosen.vendor, chosen.name, chosen.dedicated):
        return "the same card again (a display it draws for): used once"
    if adapter.dedicated < chosen.dedicated:
        return f"less memory of its own than the {chosen.name}: not used"
    return f"the {chosen.name} comes first (as much memory of its own): not used"


# --------------------------------------------------------------------------------------------- the words


def describe(diagnosis: Dict[str, Any], check: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The status, a one-line summary, details and what to do (``todo``, "" when nothing), from the diagnosis and the
    facts of a check of this same card (None: not checked)."""
    card = diagnosis.get("card")
    out = {**diagnosis, "checked": check, "details": [], "todo": ""}
    if diagnosis.get("windows") is False:
        out.update(status=NOT_INSTALLED, summary="On this computer CRATOR reads handwriting on the processor: the graphics card is used on Windows only.")
        return out
    if not diagnosis.get("package"):
        out.update(status=NOT_INSTALLED,
                   summary="This copy of CRATOR reads handwriting on the processor only: its graphics-card part is not installed.")
        out["details"] = ["Handwriting is read on the processor, as in every copy without that part; only the speed differs."]
        return out
    if card is None:
        out.update(status=NONE, summary="No graphics card CRATOR can use was found: handwriting is read on the processor.")
        out["todo"] = ("If this computer has a graphics card, install or update its driver from the maker's site (NVIDIA, "
                       "AMD or Intel), then press Check now. Through Remote Desktop Windows shows no graphics card: run "
                       "CRATOR at the computer itself.")
        return out
    name = card["name"]
    weak_line = (f"The {name} is graphics built into the processor or a card with less than 2 GB of its own memory: "
                 "Automatic tries it in runs of 300 sheets or more and switches it off when a run is slower with it.")
    if not check:
        if card.get("weak"):
            out.update(status=WEAK, summary=f"{name}: Automatic tries it in runs of 300 sheets or more; not checked yet.")
            out["details"] = [weak_line]
        else:
            out.update(status=FOUND, summary=f"{name}: Automatic reads handwriting on it in runs of 300 sheets or more; not checked yet.")
        out["todo"] = "Press Check now to test it on this computer (it takes about a minute)."
        return out
    when = check.get("when") or ""
    outcome = check.get("outcome")
    details = [f"Checked {when}." if when else "Checked."]
    if outcome == "busy":
        out.update(status=BUSY, summary=f"{name}: in use by another reading; check again after it ends.")
        out["details"] = details
        return out
    if outcome != "read":
        reason = check.get("reason") or "the check could not be finished"
        out.update(status=FAILED, summary=f"{name}: CRATOR could not use it ({reason}).")
        details.append("Handwriting is read on the processor until the check passes.")
        out["details"] = details
        out["todo"] = _update_driver(card)
        return out
    sheets, values = int(check.get("sheets") or 0), int(check.get("values") or 0)
    details.append(f"The graphics card read {sheets} test sheets twice and the processor once: every one of the {values} "
                   "values the same on the graphics card as on the processor.")
    if check.get("audits"):
        details.append(f"Every kind of batch it read was checked against the processor before use ({check['audits']} "
                       "checks, all within the limit).")
    card_rate, cpu_rate = float(check.get("cardRate") or 0.0), float(check.get("processorRate") or 0.0)
    factor = card_rate / cpu_rate if cpu_rate > 0 else 0.0
    details.append(f"Test sheets read a second: {card_rate:.1f} on the graphics card, {cpu_rate:.1f} on the processor "
                   f"({check.get('processes')} reader processes, as a run uses here).")
    if card.get("weak"):
        details.append(weak_line)
    details.append("A run measures its own speed as it goes and switches the card off if the run is slower with it.")
    if factor >= FASTER:
        # What was measured, uncorrected (task master, 15 November): a template with printed values read once narrows
        # the gap in a run (hw_card.READ_ONCE_GAIN); the Guide says so.
        out.update(status=READY, summary=f"{name}: CRATOR can read handwriting on it, about {_times(factor)} as fast as "
                                         "the processor on CRATOR's test sheets.")
    elif factor >= SLOWER_BELOW:
        out.update(status=SAME, summary=f"{name}: CRATOR can read handwriting on it, about as fast as the processor on "
                                        "CRATOR's test sheets.")
    else:
        out.update(status=SLOWER, summary=f"{name}: it works, but it read CRATOR's test sheets more slowly than the "
                                          "processor.")
        out["todo"] = "Nothing needs doing: a run switches it off when it is slower. To keep it out of every reading, set Off above."
    out["details"] = details
    return out


def _times(factor: float) -> str:
    return f"{factor:.0f} times" if factor >= 3 else f"{factor:.1f} times"


def _update_driver(card: Dict[str, Any]) -> str:
    maker = card.get("maker") or ""
    site = f" ({_SITES[maker]})" if maker in _SITES else ""
    return (f"Update the graphics driver from the maker's site{site}, restart the computer if it asks you to, then press "
            "Check now again. Until then CRATOR reads handwriting on the processor.")


def when_words(moment: Optional[float] = None) -> str:
    """"15 November 2026 at 19:20" (local time)."""
    local = time.localtime(moment if moment is not None else time.time())
    return f"{local.tm_mday} {_MONTHS[local.tm_mon - 1]} {local.tm_year} at {local.tm_hour:02d}:{local.tm_min:02d}"


# --------------------------------------------------------------------------------------------- the test sheets


# Invented words only (checked against the owner's readings with names_check.py; tests/test_hw_card.py has the first).
_WORDS = ("Tolvane", "Brisk", "Zerith", "Quolm", "Vexmor", "Dalin", "Orlu", "Penvast", "Kestrine", "Wolde")
_LAYOUT = ("name", "name", "text", "digits", "mobile", "name", "alnum", "digits", "text", "name", "digits", "email")


def generated_sheets(count: int, variants: int = 4) -> Tuple[List[str], List[List[Any]]]:
    """``count`` generated sheets of SHEET_VALUES values each (``variants`` different ones, repeated): the charsets and
    each sheet's crops. Invented words drawn with a script font on a boxed, slightly noisy background."""
    import cv2
    import numpy as np

    charsets = list(_LAYOUT[:SHEET_VALUES])
    made: List[List[Any]] = []
    for variant in range(max(1, variants)):
        rng = np.random.default_rng(1000 + variant)
        crops = []
        for k, charset in enumerate(charsets):
            if charset in ("digits", "mobile"):
                length = 10 if charset == "mobile" else 3 + (k + variant) % 5
                text = "".join(str(int(d)) for d in rng.integers(0, 10, length))
            elif charset == "alnum":
                text = f"QX{int(rng.integers(100, 999))}"
            elif charset == "email":
                text = f"{_WORDS[(k + variant) % len(_WORDS)].lower()}{int(rng.integers(1, 99))}"
            else:
                words = 3 if charset == "text" else 2
                text = " ".join(_WORDS[(k * 3 + variant + j) % len(_WORDS)] for j in range(words))
            width = 760 if charset == "text" else 520
            image = np.full((70, width), 255, np.uint8)
            cv2.rectangle(image, (4, 6), (width - 5, 62), 0, 2)
            cv2.putText(image, text, (14 + 4 * variant, 46), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.0, 30, 2, cv2.LINE_AA)
            noise = rng.integers(0, 18, image.shape, dtype=np.uint8)
            crops.append(cv2.subtract(image, noise))
        made.append(crops)
    return charsets, [made[s % len(made)] for s in range(count)]


def sheets_for(processes: int) -> int:
    """Test sheets per reading: enough for every reader process to read several (the speed is taken over the middle)."""
    return max(48, min(160, 8 * max(1, int(processes))))


# --------------------------------------------------------------------------------------------- the check


class _Deadline(Exception):
    pass


def _strip(rows: Sequence[Dict[str, Any]]) -> List[Tuple[Any, ...]]:
    """What a reading writes of a value: its text and its unclear / blank / crossed-out flags."""
    return [(row.get("text"), bool(row.get("low")), bool(row.get("blank")), bool(row.get("crossed"))) for row in rows]


def _read(futures: List[Future], deadline: float) -> Tuple[List[Any], List[float]]:
    """Every sheet's rows, and when each sheet finished (in the order they finished)."""
    finished: List[float] = []
    lock = threading.Lock()

    def done(_future: Future) -> None:
        with lock:
            finished.append(time.perf_counter())

    for future in futures:
        future.add_done_callback(done)
    rows = []
    for future in futures:
        left = deadline - time.monotonic()
        if left <= 0:
            raise _Deadline()
        try:
            rows.append(future.result(timeout=left))
        except (FutureTimeout, TimeoutError):  # the same class from Python 3.11 on
            raise _Deadline() from None
    with lock:
        return rows, sorted(finished)


def rate(finished: Sequence[float]) -> float:
    """Sheets finished a second over the middle of a reading (from the FIRST_SHARE-th to the LAST_SHARE-th sheet)."""
    if len(finished) < 3:
        return 0.0
    first = int(len(finished) * FIRST_SHARE)
    last = max(first + 1, int(len(finished) * LAST_SHARE) - 1)
    seconds = finished[last] - finished[first]
    return (last - first) / seconds if seconds > 0 else 0.0


def _reader_pool(processes: int):
    """The run's reader processes (``handwriting.LocalZoneReader._add_pool``): spawned, each with the reader loaded."""
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    from src.engine.template_documents import registered_codec
    from src.generic import handwriting as hw

    return ProcessPoolExecutor(max_workers=processes, mp_context=multiprocessing.get_context("spawn"),
                               initializer=hw._local_init, initargs=(registered_codec(),))


def run_check(processes: int, *, sheets: Optional[int] = None, pass_seconds: float = PASS_SECONDS,
              pool_factory: Optional[Callable[[int], Any]] = None, link_factory=None,
              say: Callable[[str], None] = lambda _text: None) -> Dict[str, Any]:
    """Check now: the card read as a run reads it, against the processor (see the module docstring). Returns the
    facts ``describe`` words: ``outcome`` "read" (with the readings compared and the speeds), "busy" (another reading
    has the card), "refused" (the card could not start; ``reason``), "failed" (dropped while reading; ``reason``),
    "different" (a value not the processor's) or "timeout". ``detail``: the card's or driver's own words, for support
    (kept in the agent's record, never on screen). ``pool_factory`` / ``link_factory``: the reader processes and the
    card process (tests give stand-ins)."""
    from src.generic import handwriting as hw
    from src.generic import hw_card

    processes = max(1, int(processes))
    count = sheets or sheets_for(processes)
    facts: Dict[str, Any] = {"outcome": "refused", "processes": processes, "sheets": count}
    setup, record = hw_card.decide("auto", hw_card.MIN_SHEETS)  # the run's choice (a check is never "a small reading")
    facts["card"] = record.name
    if setup is None:
        facts["reason"] = record.reason or "this copy has no graphics-card part"
        return facts
    charsets, made = generated_sheets(count)
    say("Starting the reader processes and the graphics card")
    pool = (pool_factory or _reader_pool)(processes)
    card = None
    started = time.monotonic()
    try:
        card = hw_card.start_card(
            setup, record,
            prepare=lambda crops, scales: pool.submit(hw_card.prepare_in_worker, crops, charsets, scales, None),
            read_groups=lambda prep, groups: pool.submit(
                hw_card.read_groups_in_worker, {i: prep["lines"][i] for _w, members in groups for i in members}, groups,
                {i: prep["charsets"][prep["owners"][i]] for _w, members in groups for i in members}),
            on_change=lambda _record: None,
            audit=lambda packed, widths, rows, cols: pool.submit(hw_card.audit_in_worker, packed, widths, rows, cols),
            processes=lambda: processes, link_factory=link_factory)
        facts["startSeconds"] = round(time.monotonic() - started, 1)
        if card is None:
            facts["outcome"] = "busy" if record.reason == REACHING_CARD else "refused"
            facts["reason"], facts["detail"] = record.reason, record.detail
            return facts
        scales = [1.0] * len(charsets)

        def on_card() -> Tuple[List[Any], List[float]]:
            return _read([card.submit(crops, scales) for crops in made], time.monotonic() + pass_seconds)

        say("Reading test sheets on the graphics card")
        first, _times_first = on_card()
        if not card.failed:
            say("Reading the same sheets on the processor")
            processor, times_processor = _read([pool.submit(hw._local_read, crops, charsets, scales) for crops in made],
                                               time.monotonic() + pass_seconds)
            say("Reading them on the graphics card again, for its speed")
            second, times_card = on_card()
        if card.failed or record.dropped:
            facts["outcome"] = "failed"
            facts["reason"], facts["detail"] = record.reason, record.detail
            return facts
        want = [_strip(rows) for rows in processor]
        differ = sum(1 for got in (first, second) for rows, ref in zip(got, want)
                     for a, b in zip(_strip(rows), ref) if a != b)
        facts.update(values=sum(len(rows) for rows in want), differ=differ,
                     cardRate=round(rate(times_card), 2), processorRate=round(rate(times_processor), 2),
                     audits=record.audits, largestDrift=float(f"{record.largestDrift:.3g}"), shapes=record.shapes,
                     lines=record.lines, linesReread=record.linesReread, output=record.output,
                     outputReason=record.outputReason)
        if differ:
            facts["outcome"] = "different"
            facts["reason"] = "its readings of the test sheets were not the processor's"
            return facts
        facts["outcome"] = "read"
        return facts
    except _Deadline:
        facts["outcome"] = "timeout"
        facts["reason"] = f"the check did not finish within {int(pass_seconds)} seconds"
        return facts
    except Exception as exc:  # a test sheet's reading failed in a reader process
        facts["outcome"] = "failed"
        facts["reason"] = "a test sheet could not be read"
        facts["detail"] = f"{type(exc).__name__}: {exc}"[:240]
        return facts
    finally:
        facts["seconds"] = round(time.monotonic() - started, 1)
        _end(card, pool, clean=facts["outcome"] in ("read", "different"))


def _end(card, pool, clean: bool) -> None:
    """End the card process and the reader processes, each in a thread with a time limit, so a stuck one cannot hold
    the check (the agent ends the whole process tree as well). ``clean``: every reading came back, so the card is
    stopped as a run's end stops it (``CardReader.close``); otherwise it is dropped first (``CardReader._fail``, as the
    run's speed probe drops it), which kills its process without a word to it: a card that stopped answering does
    not read its pipe, and a "stop" sent into a full pipe would wait for ever."""
    def close_card() -> None:
        if card is not None:
            if not clean and not card.failed:
                card._fail("the check is over")
            card.close()

    def close_pool() -> None:
        try:
            pool.shutdown(wait=True, cancel_futures=True)
        except TypeError:  # an executor without cancel_futures
            pool.shutdown(wait=True)

    for job in (close_card, close_pool):
        thread = threading.Thread(target=job, daemon=True)
        thread.start()
        thread.join(timeout=20.0)


# --------------------------------------------------------------------------------------------- the worker's entry


def check_main(argv: Sequence[str]) -> int:
    """``main.py --hwCheck <result.json> [--processes N]``: the check, its facts written to the file (whole, then
    renamed). Progress goes to standard output (``CHECK_LINE``) for the agent's job."""
    args = list(argv)
    if not args:
        print("CRATOR: --hwCheck needs the file to write the result to", file=sys.stderr)
        return 2
    target = Path(args[0])
    processes = 1
    if "--processes" in args:
        try:
            processes = max(1, min(16, int(args[args.index("--processes") + 1])))
        except (IndexError, ValueError):
            processes = 1

    def say(text: str) -> None:
        print(CHECK_LINE + text, flush=True)

    try:
        facts = run_check(processes, say=say)
    except Exception as exc:  # anything else: said as a failed check, the words for support
        facts = {"outcome": "failed", "reason": "the check stopped with an error", "detail": f"{type(exc).__name__}: {exc}"[:240]}
    facts["detail"] = str(facts.get("detail") or "")[:240]
    temp = target.with_name(target.name + f".{os.getpid()}.tmp")
    temp.write_bytes(json.dumps(facts, ensure_ascii=False).encode("utf-8"))
    os.replace(temp, target)
    say("Done")
    return 0
