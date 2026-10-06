"""AI requests at once and the per-minute cap (src/utils/ai_rate.py)."""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.utils import ai_rate  # noqa: E402


def test_the_setting_reaches_about_seven_thousand_requests_a_minute():
    assert ai_rate.AI_MAX_PER_MINUTE == 7000
    assert ai_rate.AI_MAX_AT_ONCE == 268
    assert ai_rate.per_minute(ai_rate.AI_MAX_AT_ONCE) <= 7000 < ai_rate.per_minute(ai_rate.AI_MAX_AT_ONCE) + 30
    assert ai_rate.per_minute(8) == 209  # the default: 8 at once, 2.3 s an answer


def test_clamp_keeps_values_in_range_and_falls_back_to_the_default():
    assert [ai_rate.clamp_at_once(v) for v in (1, 8, 200, 268, 269, 100000, -5)] == [1, 8, 200, 268, 268, 268, 1]
    assert [ai_rate.clamp_at_once(v) for v in (None, "", "x", 0, "0")] == [8, 8, 8, 8, 8]
    assert ai_rate.clamp_at_once(None, default=4) == 4


def test_the_ui_uses_the_same_numbers():
    text = (Path(__file__).resolve().parents[1] / "web" / "src" / "lib" / "aiRate.ts").read_text(encoding="utf-8")
    assert "AI_MAX_PER_MINUTE = 7000" in text and "AI_SECONDS_PER_REQUEST = 2.3" in text
    assert f"AI_DEFAULT_AT_ONCE = {ai_rate.AI_DEFAULT_AT_ONCE};" in text


def test_requests_wait_once_the_minute_is_full(monkeypatch):
    monkeypatch.setattr(ai_rate, "_started", type(ai_rate._started)())
    started = []
    lock = threading.Lock()

    def request():
        ai_rate.wait_for_slot(limit=5, window=0.6)
        with lock:
            started.append(time.monotonic())

    t0 = time.monotonic()
    threads = [threading.Thread(target=request) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    starts = sorted(s - t0 for s in started)
    assert len(starts) == 12
    # Never more than 5 starts in any 0.6 s window, so 12 starts need more than two windows.
    for i in range(len(starts) - 5):
        assert starts[i + 5] - starts[i] >= 0.6 - 0.02, starts
    assert starts[-1] >= 1.2 - 0.05


class _Overlap:
    """Counts how many calls of each kind run at the same time (the most at once)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.now = {"align": 0, "ai": 0}
        self.most = {"align": 0, "ai": 0}

    def run(self, kind, wait, call):
        with self.lock:
            self.now[kind] += 1
            self.most[kind] = max(self.most[kind], self.now[kind])
        try:
            time.sleep(wait)
            return call()
        finally:
            with self.lock:
                self.now[kind] -= 1


def _sheets(folder: Path, count: int) -> Path:
    import shutil

    root = Path(__file__).resolve().parents[1]
    folder.mkdir()
    for i in range(count):
        shutil.copy(root / "inputs" / ("Input_1.jpeg" if i % 2 else "Input_2.jpeg"), folder / f"s{i:02d}.jpeg")
    return folder


def test_many_requests_at_once_align_few_pages_at_a_time(tmp_path, monkeypatch):
    """Sheets waiting for AI hold only their crops: pages are aligned on at most ALIGN_THREADS threads."""
    import json
    import shutil

    from src.generic import handwriting as hw

    root = Path(__file__).resolve().parents[1]
    folder = tmp_path / "template"
    shutil.copytree(root / "templates" / "library" / "silverzone-olympiad", folder)
    document = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    document["crator"].pop("builtin", None)
    (folder / "template.json").write_text(json.dumps(document), encoding="utf-8")
    assert any(z.get("kind") == "handwriting" and z.get("engine") != "local" for z in document["crator"]["zones"])
    sheets = _sheets(tmp_path / "sheets", 16)

    overlap = _Overlap()
    real_align = hw._Aligner.align
    monkeypatch.setattr(hw, "ALIGN_THREADS", 3)
    monkeypatch.setattr(hw._Aligner, "align", lambda self, path: overlap.run("align", 0.05, lambda: real_align(self, path)))

    class FakeAI:
        def extract(self, crops):
            assert crops and all(crop.ndim == 2 and max(crop.shape) <= hw.MAX_ZONE_SIDE for crop in crops)
            return overlap.run("ai", 0.3, lambda: ({}, []))

    result = hw.run_handwriting_extraction(sheets, tmp_path / "out", folder / "template.json", info_threads=16, extractor=FakeAI())
    assert result == {"total": 16, "failed": 0}
    assert overlap.most["align"] <= 3 < overlap.most["ai"]


def test_contact_only_reading_aligns_few_pages_at_a_time(tmp_path, monkeypatch):
    """The contact-details-only reading (Silverzone templates) aligns on the same small pool."""
    import src.standalone_contact as sc
    from src.contact_info import GeminiContactExtractor, normalize_contact_info

    root = Path(__file__).resolve().parents[1]
    sheets = _sheets(tmp_path / "sheets", 12)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-sent")
    read = normalize_contact_info({"parent_name": "Example Parent", "mobile_no": "9876543210", "email": "", "whatsapp_username": "", "uncertain_fields": []})

    overlap = _Overlap()
    real_prepare = sc._prepare_contact_crop
    monkeypatch.setattr(sc, "ALIGN_THREADS", 3)
    monkeypatch.setattr(sc, "_prepare_contact_crop", lambda path, main, default: overlap.run("align", 0.05, lambda: real_prepare(path, main, default)))
    monkeypatch.setattr(GeminiContactExtractor, "extract_safely", lambda self, crop: overlap.run("ai", 0.3, lambda: read))

    result = sc.run_standalone_contact_extraction(sheets, tmp_path / "out", root / "templates" / "main" / "template.json",
                                                  root / "templates" / "default" / "template.json", info_threads=12, skip_access_export=True)
    assert result["total"] == 12 and result["failed"] == 0
    assert overlap.most["align"] <= 3 < overlap.most["ai"]
