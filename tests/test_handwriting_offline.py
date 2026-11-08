"""Offline handwriting zones (engine "local"): template model, handwriting process, full run.

The olympiad sheets' four contact boxes are drawn as four offline zones (one
value per box, with a text kind each), exactly as a template author would in
the drawer, then read by the same code paths the batch run uses.
"""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.generic.fields import TemplateModelError, compile_template, local_text_targets, normalize_zone
from tests.test_generic_api import ORIGIN, ROOT, _inputs, _wait_done
from tests.test_icr_real_sheet import CONTACT, TRUTH

BUILTIN = ROOT / "templates" / "library" / "olympiad-50"
COLUMNS = {"name": "Parent_Name", "mobile": "Mobile_No", "email": "Email", "whatsapp": "Whatsapp_Username"}

hw = pytest.importorskip("src.generic.handwriting_local")
needs_reader = pytest.mark.skipif(not hw.available(), reason="onnxruntime or the PP-OCR model is not installed")


def _offline_document() -> dict:
    document = json.loads((BUILTIN / "template.json").read_text(encoding="utf-8"))
    meta = document["crator"]
    meta.pop("builtin", None)
    meta["name"] = "Olympiad offline"
    zones = [zone for zone in meta["zones"] if zone["kind"] != "handwriting"]
    for key, (rect, charset) in CONTACT.items():
        zones.append({"id": f"hw_{key}", "kind": "handwriting", "name": COLUMNS[key], "rect": list(rect), "engine": "local", "charset": charset})
    meta["zones"] = zones
    return document


def _template_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "template"
    shutil.copytree(BUILTIN, folder)
    (folder / "template.json").write_text(json.dumps(_offline_document()), encoding="utf-8")
    return folder / "template.json"


# ---------------------------------------------------------------- model


def test_offline_zone_defaults_and_validation():
    zone = normalize_zone({"id": "z1", "kind": "handwriting", "name": "Name", "rect": [10, 10, 200, 40], "engine": "local"})
    assert zone["charset"] == "text" and zone["outputs"] == [{"name": "Name", "hint": ""}]
    assert local_text_targets(zone) == [("Name", [10, 10, 200, 40], "text")]
    with pytest.raises(TemplateModelError, match="text kind"):
        normalize_zone({"id": "z1", "kind": "handwriting", "name": "N", "rect": [0, 0, 50, 20], "engine": "local", "charset": "klingon"})
    # Several values need a box each: the offline reader cannot split one box.
    two = {"id": "z2", "kind": "handwriting", "name": "Contact", "rect": [0, 0, 400, 80], "engine": "local", "outputs": [{"name": "A"}, {"name": "B"}]}
    with pytest.raises(TemplateModelError, match="one value per box"):
        normalize_zone(two)
    two["outputs"] = [{"name": "A", "rect": [0, 0, 200, 40], "charset": "digits"}, {"name": "B", "rect": [200, 0, 200, 40]}]
    zone = normalize_zone(dict(two, charset="name"))
    assert local_text_targets(zone) == [("A", [0, 0, 200, 40], "digits"), ("B", [200, 0, 200, 40], "name")]
    # A zone set to AI keeps several values in one box, and each value's own box and kind (owner, 8 November
    # 2026: the offline reader reads those boxes, AI the whole zone); it has no kind of its own unless chosen.
    gemini = normalize_zone(dict(two, engine="gemini"))
    assert "charset" not in gemini
    assert [(output.get("rect"), output.get("charset")) for output in gemini["outputs"]] == [([0, 0, 200, 40], "digits"), ([200, 0, 200, 40], None)]
    # Without a box for every value it stays a box only AI can read; a box outside its zone is refused.
    from src.generic.handwriting_plan import readable_offline

    assert readable_offline(gemini) and not readable_offline(normalize_zone(dict(two, engine="gemini", outputs=[{"name": "A", "rect": [0, 0, 200, 40]}, {"name": "B"}])))
    with pytest.raises(TemplateModelError, match="must lie inside the zone"):
        normalize_zone(dict(two, engine="gemini", outputs=[{"name": "A", "rect": [0, 0, 200, 40]}, {"name": "B", "rect": [300, 0, 200, 40]}]))


def test_zones_may_lie_outside_the_marker_frame():
    """Zones may reach ZONE_MARGIN (half the page) beyond the marker frame."""
    from src.generic.fields import ZONE_MARGIN

    assert ZONE_MARGIN == 0.5
    document = _offline_document()
    width, height = document["pageDimensions"]
    below = {"id": "z_date", "kind": "icr", "name": "Exam date", "rect": [713, height + 40, 301, 36], "boxes": 8, "charset": "digits"}
    document["crator"]["zones"].append(below)
    compile_template(document)  # boxes printed below the bottom markers are fine
    below["rect"] = [713, int(height * 1.6), 301, 36]
    with pytest.raises(TemplateModelError, match="too far outside"):
        compile_template(document)


# ---------------------------------------------------------- handwriting process


def _check_rows(rows: list) -> None:
    by_file = {Path(row["path"]).name.replace("copy_", ""): row for row in rows}
    for name, truth in TRUTH.items():
        row = by_file[name]
        assert row["error"] == "", row
        assert set(row["values"]) == set(COLUMNS.values())
        assert row["values"]["Mobile_No"] == truth["mobile"]  # digits read exactly
        assert "@" in row["values"]["Email"]
        for key, column in COLUMNS.items():
            if row["values"][column].lower().replace(" ", "") != truth[key].lower().replace(" ", ""):
                assert column in row["uncertain"], (name, column, row)  # every misread goes to review


@needs_reader
def test_handwriting_process_reads_offline_zones(tmp_path):
    from src.generic.handwriting import run_handwriting_extraction

    template_path = _template_folder(tmp_path)
    sheets = _inputs(tmp_path)
    result = run_handwriting_extraction(sheets, tmp_path / "out", template_path, local_processes=0)
    assert result == {"total": 2, "failed": 0}
    rows = [json.loads(line) for line in (tmp_path / "out" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2
    _check_rows(rows)


@needs_reader
def test_handwriting_process_reader_pool(tmp_path):
    """Four or more sheets start the spawned reader processes; results match the in-process reader."""
    from src.generic.handwriting import run_handwriting_extraction

    template_path = _template_folder(tmp_path)
    sheets = _inputs(tmp_path)
    for name in ("Input_1.jpeg", "Input_2.jpeg"):
        shutil.copy(sheets / name, sheets / f"copy_{name}")
    result = run_handwriting_extraction(sheets, tmp_path / "out", template_path, local_processes=2)
    assert result == {"total": 4, "failed": 0}
    rows = [json.loads(line) for line in (tmp_path / "out" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 4
    _check_rows([row for row in rows if not Path(row["path"]).name.startswith("copy_")])
    copies = {Path(row["path"]).name.replace("copy_", ""): row["values"] for row in rows if Path(row["path"]).name.startswith("copy_")}
    originals = {Path(row["path"]).name: row["values"] for row in rows if not Path(row["path"]).name.startswith("copy_")}
    assert copies == originals


# ------------------------------------------------------------- through the agent


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _save_offline_template(client) -> str:
    duplicated = client.post("/api/templates/olympiad-50/duplicate", json={"name": "Offline contact"}, headers=ORIGIN)
    assert duplicated.status_code == 200, duplicated.text
    template_id = duplicated.json()["template"]["id"]
    document = client.get(f"/api/templates/{template_id}").json()["document"]
    offline = _offline_document()
    document["crator"]["zones"] = offline["crator"]["zones"]
    saved = client.post("/api/templates", json={"document": document, "id": template_id}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    summary = saved.json()["template"]
    assert summary["handwritingEngines"] == {"gemini": 0, "local": 4}
    return template_id


@needs_reader
def test_template_test_shows_offline_handwriting(client):
    template_id = _save_offline_template(client)
    paths = [str(ROOT / "inputs" / name) for name in TRUTH]
    result = client.post("/api/templates/test", json={"templateId": template_id, "paths": paths, "imageWidth": 200}, headers=ORIGIN).json()
    for sheet, truth in zip(result["sheets"], TRUTH.values()):
        assert sheet["values"]["Mobile_No"] == truth["mobile"]
        assert "@" in sheet["values"]["Email"]


@needs_reader
def test_full_run_reads_offline_handwriting_without_gemini(client, tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    template_id = _save_offline_template(client)
    folder = _inputs(tmp_path)
    output = tmp_path / "results"
    session_id = client.post("/session", headers=ORIGIN).json()["sessionId"]
    started = client.post(
        f"/session/{session_id}/run",
        data={
            "templateId": template_id,
            "inputDirPath": str(folder),
            "outputDirPath": str(output),
            "numThreads": "2",
            "outputFormats": "csv",
            "extractContactInfo": "true",
        },
        headers=ORIGIN,
    )
    assert started.status_code == 200, started.text
    status = _wait_done(client, session_id, timeout=240)
    assert status["state"] == "done", status
    assert status["mode"] == "combined" and status["contactState"] == "done", status
    # The bubble workers handed over how they straightened each sheet: the reader straightened none again.
    working = Path(client.get(f"/session/{session_id}").json()["workingDir"])
    log = (working / "contact_run.log").read_text(encoding="utf-8", errors="replace")
    assert f"Handwriting sheets: {len(TRUTH)} straightened by the bubble reading, 0 straightened here" in log, log[-2000:]
    with open(output / "results.csv", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    mobiles = sorted(row["Mobile_No"] for row in rows)
    assert mobiles == sorted(truth["mobile"] for truth in TRUTH.values())
    # Unclear handwriting flags a sheet after the bubble run finished: the
    # finished-run panel and the run list count sheets as the CSV reports them.
    review = sum(1 for row in rows if row["Status"] != "OK")
    assert review >= 1  # misread contact fields are flagged (CER ~5%)
    assert status["counts"]["review"] + status["counts"]["error"] == review, status["counts"]
    listed = next(item for item in client.get("/api/runs").json()["runs"] if Path(item["dir"]) == output.resolve())
    assert listed["counts"]["review"] + listed["counts"]["error"] == review
