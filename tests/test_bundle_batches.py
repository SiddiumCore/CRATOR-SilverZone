"""SilverZone batches named after their bundles, in shared CSV, Excel and Access folders, with JPG copies
(owner, 11 November 2026; ``src/generic/bundles.py``, ``src/generic/result_files.py``).

* The name: subject letter, bundle number, consecutive numbers as a range (the owner's own example).
* A folder that is not a bundle, or sheets outside the bundle folders, stop the batch (the owner chose "refuse").
* Where the files go: <output>/CSV, Excel, Access/<batch>.*, the record in <output>/Batches/<batch>; an older
  batch keeps its files beside its record.
* Through the agent: a real run on the sample sheets, the same batch again saved as a copy, JPG copies with
  the run and alone, and the refusals. Nothing is opened on screen.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import pytest

from src.generic.bundles import BatchPlan, batch_name, bundle_of, copies_layout, plan_batch
from src.generic.result_files import (
    BATCHES_FOLDER,
    COMPRESSED_FOLDER,
    batch_folder,
    batch_taken,
    free_batch_name,
    is_shared,
    output_folder_problem,
    output_root,
    present_kinds,
    result_dir,
    result_path,
    same_batch_or_copy,
    shared_paths,
)
from src.tools.jpg_compressor import get_compression_tasks
from tests.test_generic_api import ROOT, _wait_done
from tests.test_results_round3 import ORIGIN, _seed_run, client  # noqa: F401  (fixture)

SAMPLES = (ROOT / "inputs" / "Input_1.jpeg", ROOT / "inputs" / "Input_2.jpeg")


def _bundles(base: Path, layout: dict) -> Path:
    """A scans folder: ``{"EBDL002": ["a.jpg"], "": ["loose.jpg"]}`` (copies of a sample sheet)."""
    base.mkdir(parents=True, exist_ok=True)
    for folder, names in layout.items():
        target = base / folder if folder else base
        target.mkdir(parents=True, exist_ok=True)
        for index, name in enumerate(names):
            shutil.copy(SAMPLES[index % 2], target / name)
    return base


# ------------------------------------------------------------------ the name


def test_the_owners_example():
    english = [2, 3, 4, 8, 9, 15, 16, 17]
    maths = [3, 5, 6, 7]
    bundles = [("E", number) for number in english] + [("M", number) for number in maths]
    assert batch_name(bundles) == "E2-E4_E8-E9_E15-E17_M3_M5-M7"
    assert batch_name(list(reversed(bundles))) == "E2-E4_E8-E9_E15-E17_M3_M5-M7"  # any order


def test_the_owners_input_folder(tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "EBDL004": ["b.jpeg"], "MBDL003": ["c.jpeg"], "MBDL005": ["d.jpeg"]})
    plan = plan_batch(scans)
    assert plan.problem is None
    assert plan.name == "E2_E4_M3_M5"
    assert plan.sheets == 4
    assert [(folder, subject, number) for folder, subject, number in plan.bundles] == [
        ("EBDL002", "E", 2), ("EBDL004", "E", 4), ("MBDL003", "M", 3), ("MBDL005", "M", 5)]


@pytest.mark.parametrize("name, expected", [
    ("MBDL001", ("M", 1)), ("EBDL002", ("E", 2)), ("ebdl017", ("E", 17)), ("MBDL-7", ("M", 7)), ("MBDL 7", ("M", 7)),
    ("MBDL_7", ("M", 7)), ("SBDL120", ("S", 120)), ("MBDL000", ("M", 0)), (" MBDL003 ", ("M", 3)),
    ("MBDL005 (2)", None), ("MBDL005A", None), ("Rescan", None), ("1. Input", None), ("005", None), ("", None),
    ("M-BDL-001", None), ("M5", None), ("Part 1", None), ("Day 2", None), ("Section 3", None), ("MBUN001", None),
    ("MMBDL001", None), ("BDL001", None), ("MBDL", None),
])
def test_what_is_a_bundle_folder(name, expected):
    assert bundle_of(name) == expected


def test_subjects_in_letter_order_and_a_bundle_twice_counts_once():
    assert batch_name([("M", 5), ("e", 1), ("M", 4), ("E", 2), ("G", 9), ("M", 5)]) == "E1-E2_G9_M4-M5"
    assert batch_name([("E", 8), ("E", 9)]) == "E8-E9"  # two in a row are a range
    assert batch_name([("E", 8), ("E", 10)]) == "E8_E10"


def test_a_bundle_folder_may_hold_folders_of_its_own(tmp_path):
    scans = _bundles(tmp_path / "in", {"EBDL002/part 1": ["a.jpeg"], "EBDL002/part 2": ["b.jpeg"], "EBDL003": ["c.jpeg"]})
    plan = plan_batch(scans)
    assert plan.name == "E2-E3" and plan.sheets == 3


def test_the_scans_folder_itself_may_be_the_bundle(tmp_path):
    scans = _bundles(tmp_path / "MBDL005", {"": ["a.jpeg", "b.jpeg"]})
    plan = plan_batch(scans)
    assert plan.name == "M5" and plan.bundles == [("", "M", 5)]


def test_a_bundle_folder_chosen_with_its_parts(tmp_path):
    """MBDL005 chosen itself, scanned in parts: its folders belong to it (none of them is a bundle)."""
    scans = _bundles(tmp_path / "MBDL005", {"Part 1": ["a.jpeg"], "Part 2": ["b.jpeg"], "": ["c.jpeg"]})
    plan = plan_batch(scans)
    assert plan.name == "M5" and plan.bundles == [("", "M", 5)] and plan.sheets == 3
    assert copies_layout(scans) == {"under": "MBDL005"}
    # A bundle folder that holds another bundle's folder: the bundle rules apply, and its own sheets lie outside.
    mixed = _bundles(tmp_path / "MBDL006", {"EBDL001": ["a.jpeg"], "": ["b.jpeg"]})
    assert plan_batch(mixed).name is None and "outside the bundle folders" in plan_batch(mixed).problem


def test_where_the_copies_of_a_scans_folder_go(tmp_path):
    assert copies_layout(_bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})) == {"loose_into": "1. Input"}
    assert copies_layout(_bundles(tmp_path / "EBDL003", {"": ["a.jpeg"]})) == {"under": "EBDL003"}
    assert copies_layout(_bundles(tmp_path / "Old scans", {"x": ["a.jpeg"], "": ["b.jpeg"]})) == {"loose_into": "Old scans"}


def test_a_folder_that_is_not_a_bundle_stops_the_batch(tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "Rescan": ["b.jpeg"]})
    plan = plan_batch(scans)
    assert plan.name is None
    assert "“Rescan” in “1. Input” is not a bundle folder" in plan.problem
    assert "for example MBDL001" in plan.problem


def test_several_odd_folders_are_named_then_counted(tmp_path):
    scans = _bundles(tmp_path / "in", {name: ["a.jpeg"] for name in ("A copy", "B copy", "C copy", "D copy", "MBDL001")})
    problem = plan_batch(scans).problem
    assert problem.startswith("“A copy”, “B copy”, “C copy” and 1 more in “in” are not bundle folders")


def test_sheets_outside_the_bundle_folders_stop_the_batch(tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "": ["loose.jpeg"]})
    plan = plan_batch(scans)
    assert plan.name is None
    assert plan.problem.startswith("1 sheet lies directly in “1. Input”, outside the bundle folders")


def test_a_scans_folder_with_loose_sheets_that_is_not_a_bundle(tmp_path):
    plan = plan_batch(_bundles(tmp_path / "1. Input", {"": ["a.jpeg"]}))
    assert plan.name is None and "“1. Input” is not a bundle folder" in plan.problem


def test_folders_without_sheets_do_not_count(tmp_path):
    scans = _bundles(tmp_path / "in", {"EBDL002": ["a.jpeg"]})
    (scans / "Rescan").mkdir()  # empty
    (scans / "Notes").mkdir()
    (scans / "Notes" / "readme.txt").write_text("not a sheet", encoding="utf-8")
    assert plan_batch(scans).name == "E2"


def test_no_sheets_at_all(tmp_path):
    (tmp_path / "empty").mkdir()
    plan = plan_batch(tmp_path / "empty")
    assert plan.name is None and plan.problem.startswith("No sheet images")


def test_plan_as_dict():
    plan = BatchPlan("E2", [("EBDL002", "E", 2)], sheets=3)
    assert plan.as_dict() == {"name": "E2", "problem": None, "sheets": 3, "bundles": [{"folder": "EBDL002", "subject": "E", "number": 2}]}


# ------------------------------------------------------------------ where the files go


def _shared_record(tmp_path: Path, name: str = "E2_M5") -> tuple[Path, Path]:
    """A seeded batch moved to <output>/Batches/<name>, its record saying "shared"."""
    seeded = _seed_run(tmp_path / "seed")
    root = tmp_path / "2. Output"
    record = batch_folder(root, name)
    record.parent.mkdir(parents=True)
    shutil.move(str(seeded), str(record))
    path = record / ".crator" / "run.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["resultFiles"] = "shared"
    summary["outputDir"] = str(record)
    path.write_text(json.dumps(summary), encoding="utf-8")
    return root, record


def test_an_older_batch_keeps_its_files_beside_its_record(tmp_path):
    record = _seed_run(tmp_path)
    assert not is_shared(record)
    assert output_root(record) == record
    assert result_path(record, "csv") == record / "seeded.csv"
    assert result_dir(record, "accdb") == record


def test_a_shared_batch_uses_the_type_folders(tmp_path):
    root, record = _shared_record(tmp_path)
    assert is_shared(record)
    assert output_root(record) == root
    assert result_path(record, "csv") == root / "CSV" / "E2_M5.csv"
    assert result_path(record, "xlsx") == root / "Excel" / "E2_M5.xlsx"
    assert result_path(record, "accdb") == root / "Access" / "E2_M5.mdb"  # the Access file: Jet 4 .mdb (23 Nov 2026)
    assert shared_paths(root, "E2_M5") == {kind: result_path(record, kind) for kind in ("csv", "xlsx", "accdb")}


def test_result_files_are_written_to_the_type_folders(tmp_path, monkeypatch):
    from src.generic.export import build_outputs
    import src.tools.access_export as access_export

    made = {}

    def fake_access(csv_path, accdb_path=None, **_kwargs):
        made["csv"], made["accdb"] = Path(csv_path), Path(accdb_path)
        Path(accdb_path).write_bytes(b"db")
        return access_export.AccessExportResult(ok=True, csv_path=Path(csv_path), accdb_path=Path(accdb_path), message="ok")

    monkeypatch.setattr(access_export, "export_csv_to_access", fake_access)
    root, record = _shared_record(tmp_path)
    assert not (root / "CSV").exists()  # made when first needed
    written = build_outputs(record, formats=["csv", "xlsx", "accdb"])
    assert Path(written["csv"]) == root / "CSV" / "E2_M5.csv" and Path(written["csv"]).is_file()
    assert Path(written["xlsx"]) == root / "Excel" / "E2_M5.xlsx" and Path(written["xlsx"]).is_file()
    assert Path(written["accdb"]) == root / "Access" / "E2_M5.mdb"
    assert made == {"csv": root / "CSV" / "E2_M5.csv", "accdb": root / "Access" / "E2_M5.mdb"}
    assert not list(record.glob("*.csv")) and not list(record.glob("*.xlsx"))  # nothing beside the record
    assert present_kinds(record) == ["csv", "xlsx", "accdb"]
    assert present_kinds(record, exclude=["csv"]) == ["xlsx", "accdb"]


def test_only_the_chosen_types_get_a_folder(tmp_path):
    from src.generic.export import build_outputs

    root, record = _shared_record(tmp_path)
    build_outputs(record, formats=["csv"])
    assert (root / "CSV" / "E2_M5.csv").is_file()
    assert not (root / "Excel").exists() and not (root / "Access").exists()


def test_the_access_warning_lies_beside_the_database(tmp_path):
    from src.tools.access_export import _write_warning

    csv_path = tmp_path / "CSV" / "E2.csv"
    accdb = tmp_path / "Access" / "E2.accdb"
    accdb.parent.mkdir(parents=True)
    assert _write_warning(csv_path, accdb, "no engine") == tmp_path / "Access" / "E2_ACCESS_EXPORT_WARNING.txt"
    # Both in one folder under one name (an older batch): where it always was.
    assert _write_warning(tmp_path / "x.csv", tmp_path / "x.accdb", "no engine") == tmp_path / "x_ACCESS_EXPORT_WARNING.txt"


def test_exports_of_selected_sheets_go_to_the_type_folders(tmp_path):
    from src.generic.export import export_selected
    from src.generic.runstore import load_run

    root, record = _shared_record(tmp_path)
    summary, sheets = load_run(record)
    written = export_selected(record, summary, sheets[:2], len(sheets))
    assert Path(written["csv"]).parent == root / "CSV"
    assert Path(written["xlsx"]).parent == root / "Excel"
    assert written["name"].startswith("E2_M5 - 2 selected - ")
    again = export_selected(record, summary, sheets[:2], len(sheets))
    assert again["name"] != written["name"] or Path(again["csv"]) != Path(written["csv"])


def test_a_copy_name_no_record_or_file_has(tmp_path):
    root = tmp_path / "out"
    assert free_batch_name(root, "E2") == "E2" and not batch_taken(root, "E2")
    (root / "CSV").mkdir(parents=True)
    (root / "CSV" / "E2.csv").write_text("x", encoding="utf-8")
    assert batch_taken(root, "E2") and free_batch_name(root, "E2") == "E2 (2)"
    batch_folder(root, "E2 (2)").mkdir(parents=True)
    (root / "Access").mkdir()
    (root / "Access" / "E2 (3).accdb").write_bytes(b"")
    assert free_batch_name(root, "E2") == "E2 (4)"


@pytest.mark.parametrize("name, ok", [
    ("E2_M5", True), ("E2_M5 (2)", True), ("E2_M5 (13)", True),
    ("E2_M5 (1)", False), ("E2_M5 (02)", False), ("E2_M5 (x)", False), ("E2_M6", False), ("E2_M5(2)", False), ("../E2_M5", False),
])
def test_a_run_is_saved_as_its_batch_or_a_copy(name, ok):
    assert same_batch_or_copy(name, "E2_M5") is ok


# ------------------------------------------------------------------ CRATOR's own folders are not output folders


def test_crators_own_folders_are_not_output_folders(tmp_path):
    """Owner, 11 November 2026: the folder window returned Output\\.crator.prev (highlighted in its list) and the
    batch went into it."""
    output = tmp_path / "Test" / "Output"
    for name in (".crator.prev", ".crator", ".crator.new"):
        problem = output_folder_problem(output / name)
        assert problem == (f"\u201c{name}\u201d is CRATOR's own record of a batch (or its backup), not an output folder. "
                           "Choose the folder above it, \u201cOutput\u201d.")
    assert output_folder_problem(output / ".crator.prev" / "Batches" / "M1").startswith("\u201c.crator.prev\u201d")
    root = tmp_path / "2. Output"
    (root / "Batches" / "E2" / ".crator").mkdir(parents=True)
    for name in ("CSV", "Excel", "Access", "Compressed Files", "Batches", "csv"):
        assert output_folder_problem(root / name) == (f"\u201c{name}\u201d is a folder CRATOR makes inside the output folder. "
                                                      "Choose the folder above it, \u201c2. Output\u201d.")
    assert output_folder_problem(root / "Batches" / "E2").startswith("\u201cBatches\u201d is a folder CRATOR makes")
    assert output_folder_problem(root) is None and output_folder_problem(output) is None
    assert output_folder_problem(tmp_path / "Reports" / "CSV") is None  # a CSV folder of the user's own


def test_the_agent_refuses_crators_own_folders(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    wrong = tmp_path / "Output" / ".crator.prev"
    plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(wrong)}).json()
    assert plan["name"] == "E2" and plan["outputProblem"].startswith("\u201c.crator.prev\u201d is CRATOR's own record")
    assert "dir" not in plan and "existing" not in plan
    assert client.get("/api/batches/plan", params={"input": str(scans), "output": str(tmp_path / "Output")}).json()["outputProblem"] is None
    response = _start(client, _session(client), scans, wrong, compressJpg="true")
    assert response.status_code == 400 and "Choose the folder above it, \u201cOutput\u201d" in response.json()["detail"]
    response = client.post(f"/session/{_session(client)}/compress/start", headers=ORIGIN,
                           data={"inputDirPath": str(scans), "outputDirPath": str(wrong), "bundleLayout": "true"})
    assert response.status_code == 400 and "CRATOR's own record" in response.json()["detail"]
    assert not wrong.exists()  # nothing was made


# ------------------------------------------------------------------ JPG copies


def test_copies_keep_the_bundle_folders(tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg", "b.jpeg"], "MBDL005/part": ["c.jpeg"]})
    dest = tmp_path / "out" / COMPRESSED_FOLDER
    tasks = get_compression_tasks(scans, dest, loose_into="1. Input")
    assert sorted(Path(target).relative_to(dest).as_posix() for _source, target in tasks) == [
        "EBDL002/a.jpg", "EBDL002/b.jpg", "MBDL005/part/c.jpg"]


def test_copies_of_a_bundle_in_parts_stay_under_its_name(tmp_path):
    scans = _bundles(tmp_path / "MBDL005", {"Part 1": ["a.jpeg"], "Part 2": ["b.jpeg"], "": ["c.jpeg"]})
    dest = tmp_path / "out" / COMPRESSED_FOLDER
    tasks = get_compression_tasks(scans, dest, under="MBDL005")
    assert sorted(Path(target).relative_to(dest.resolve()).as_posix() for _source, target in tasks) == [
        "MBDL005/Part 1/a.jpg", "MBDL005/Part 2/b.jpg", "MBDL005/c.jpg"]


def test_scans_lying_in_the_scans_folder_go_to_a_folder_of_its_name(tmp_path):
    scans = _bundles(tmp_path / "EBDL002", {"": ["a.jpeg", "b.jpeg"]})
    dest = tmp_path / "out" / COMPRESSED_FOLDER
    tasks = get_compression_tasks(scans, dest, loose_into="EBDL002")
    assert sorted(Path(target).relative_to(dest).as_posix() for _source, target in tasks) == ["EBDL002/a.jpg", "EBDL002/b.jpg"]
    # Without loose_into (the older Tools screen): as before.
    assert sorted(Path(target).name for _source, target in get_compression_tasks(scans, dest)) == ["a.jpg", "b.jpg"]
    assert all(Path(target).parent == dest.resolve() for _source, target in get_compression_tasks(scans, dest))


# ------------------------------------------------------------------ through the agent


def _session(client) -> str:
    return client.post("/session", headers=ORIGIN).json()["sessionId"]


def _start(client, session_id: str, scans: Path, root: Path, **data):
    form = {"templateId": "olympiad-50", "inputDirPath": str(scans), "outputDirPath": str(root), "numThreads": "2",
            "outputFormats": "csv,xlsx", "handwritingEngine": "off", "bundleLayout": "true"}
    form.update(data)
    return client.post(f"/session/{session_id}/run", data=form, headers=ORIGIN)


def _copies_done(client, session_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/session/{session_id}/compress/status").json()
        if status.get("state") in ("done", "error", "stopped"):
            return status
        time.sleep(0.2)
    raise AssertionError(f"JPG copies did not finish: {status}")


def test_the_agent_offers_the_bundle_layout(client):
    paths = client.get("/system/paths").json()
    assert {"bundleLayout", "processCompress"} <= set(paths["features"])
    assert 1 <= paths["jpgOnlyWorkers"] <= 8


def test_the_plan_names_the_batch_and_says_what_is_there(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "MBDL005": ["b.jpeg"]})
    root = tmp_path / "2. Output"
    plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(root)}).json()
    # Named from the bundle folders at once; the sheets are counted apart (GET /api/batches/count, ADR-056).
    assert plan["name"] == "E2_M5" and plan["problem"] is None and plan["sheets"] is None
    for _ in range(100):
        count = client.get("/api/batches/count", params={"input": str(scans)}).json()
        if count["state"] != "counting":
            break
        time.sleep(0.05)
    assert count == {"state": "done", "found": 2, "sheets": 2}
    assert Path(plan["dir"]) == root / BATCHES_FOLDER / "E2_M5"
    assert Path(plan["compressDir"]) == root / COMPRESSED_FOLDER
    assert "existing" not in plan
    # Only its CSV is there (its Batches folder was removed): still the same batch, offered as a copy.
    (root / "CSV").mkdir(parents=True)
    (root / "CSV" / "E2_M5.csv").write_text("x", encoding="utf-8")
    plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(root)}).json()
    assert plan["existing"]["exists"] and plan["existing"]["filesOnly"]
    assert plan["existing"]["suggestionName"] == "E2_M5 (2)"
    assert Path(plan["existing"]["suggestion"]) == root / BATCHES_FOLDER / "E2_M5 (2)"
    # A folder that is not a bundle: the reason, no name.
    (scans / "Rescan").mkdir()
    shutil.copy(SAMPLES[0], scans / "Rescan" / "x.jpeg")
    plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(root)}).json()
    assert plan["name"] is None and "“Rescan”" in plan["problem"] and "dir" not in plan
    missing = client.get("/api/batches/plan", params={"input": str(tmp_path / "nowhere")}).json()
    assert missing["name"] is None and missing["problem"].startswith("The scans folder was not found")


def test_a_batch_is_read_into_the_shared_folders(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "MBDL005": ["b.jpeg"]})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    response = _start(client, session_id, scans, root)
    assert response.status_code == 200, response.text
    started = response.json()
    record = root / BATCHES_FOLDER / "E2_M5"
    assert Path(started["runDir"]) == record and started["batchName"] == "E2_M5"
    assert Path(started["outputRoot"]) == root and started["compression"] is None
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status
    # Named with the batch's total of sheets (owner, 14 November 2026: "E2_1928").
    assert (root / "CSV" / "E2_M5_2.csv").is_file() and (root / "Excel" / "E2_M5_2.xlsx").is_file()
    assert not (root / "Access").exists() and not (root / COMPRESSED_FOLDER).exists()
    assert not list(record.glob("*.csv")) and not list(record.glob("*.xlsx"))
    summary = json.loads((record / ".crator" / "run.json").read_text(encoding="utf-8"))
    assert summary["resultFiles"] == "shared" and summary["counts"]["total"] == 2 and summary["resultCount"] == 2 and "resultName" not in summary
    assert {Path(item["path"]) for item in status["outputs"]} == {root / "CSV" / "E2_M5_2.csv", root / "Excel" / "E2_M5_2.xlsx"}
    # The Results screen finds the files there and writes them there again.
    files = client.get("/api/runs/summary", params={"dir": str(record)}).json()["files"]
    assert {kind: Path(path) for kind, path in files.items()} == {"csv": root / "CSV" / "E2_M5_2.csv", "xlsx": root / "Excel" / "E2_M5_2.xlsx"}
    before = (root / "CSV" / "E2_M5_2.csv").stat().st_mtime_ns
    time.sleep(0.05)
    exported = client.post("/api/runs/export", json={"dir": str(record), "formats": ["csv"]}, headers=ORIGIN)
    assert exported.status_code == 200, exported.text
    assert Path(exported.json()["files"]["csv"]) == root / "CSV" / "E2_M5_2.csv"
    assert (root / "CSV" / "E2_M5_2.csv").stat().st_mtime_ns != before

    # The same bundles again: the plan says so, and "keep both" saves a copy beside it.
    plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(root)}).json()
    assert plan["existing"]["exists"] and plan["existing"]["sheets"] == 2
    assert plan["existing"]["suggestionName"] == "E2_M5 (2)"
    second = _session(client)
    response = _start(client, second, scans, root, batchName="E2_M5 (2)")
    assert response.status_code == 200, response.text
    assert _wait_done(client, second)["state"] == "done"
    assert (root / "CSV" / "E2_M5 (2)_2.csv").is_file() and (root / "CSV" / "E2_M5_2.csv").is_file()
    assert (root / BATCHES_FOLDER / "E2_M5 (2)" / ".crator" / "run.json").is_file()
    listed = {Path(item["dir"]) for item in client.get("/api/runs").json()["runs"]}
    assert {record.resolve(), (root / BATCHES_FOLDER / "E2_M5 (2)").resolve()} <= listed


def test_a_name_that_no_longer_matches_the_bundles_is_refused(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    root = tmp_path / "2. Output"
    for name in ("E3", "E2 (1)", "../E2"):
        response = _start(client, _session(client), scans, root, batchName=name)
        assert response.status_code == 409, response.text
        assert "now holds the bundles E2" in response.json()["detail"]
    assert not root.exists()


def test_a_folder_that_is_not_a_bundle_is_refused_before_anything_is_made(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "Rescan": ["b.jpeg"]})
    root = tmp_path / "2. Output"
    response = _start(client, _session(client), scans, root, compressJpg="true")
    assert response.status_code == 400
    assert "“Rescan” in “1. Input” is not a bundle folder" in response.json()["detail"]
    assert not root.exists()
    loose = _bundles(tmp_path / "2. In", {"EBDL002": ["a.jpeg"], "": ["c.jpeg"]})
    response = _start(client, _session(client), loose, root)
    assert response.status_code == 400 and "outside the bundle folders" in response.json()["detail"]


def test_copies_need_the_bundle_layout(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    response = _start(client, _session(client), scans, tmp_path / "out", bundleLayout="false", compressJpg="true")
    assert response.status_code == 400


def test_jpg_copies_are_made_while_the_sheets_are_read(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "MBDL005": ["b.jpeg"]})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    response = _start(client, session_id, scans, root, compressJpg="true")
    assert response.status_code == 200, response.text
    started = response.json()
    assert started["compressError"] is None
    reserve = started["cpuBudget"]["jpg_worker_reserve"]
    assert started["compression"]["workers"] == max(1, reserve)
    assert Path(started["compression"]["outputPath"]) == root / COMPRESSED_FOLDER
    copies = _copies_done(client, session_id)
    assert copies["state"] == "done", copies
    assert copies["progress"]["processed"] == copies["progress"]["total"] == 2
    assert (root / COMPRESSED_FOLDER / "EBDL002" / "a.jpg").is_file()
    assert (root / COMPRESSED_FOLDER / "MBDL005" / "b.jpg").is_file()
    assert _wait_done(client, session_id)["state"] == "done"
    assert (root / "CSV" / "E2_M5_2.csv").is_file()
    assert (scans / "EBDL002" / "a.jpeg").is_file()  # the scans are not changed (no move was asked for)


def test_jpg_copies_alone(client, tmp_path):
    scans = _bundles(tmp_path / "EBDL002", {"": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    response = client.post(f"/session/{session_id}/compress/start", headers=ORIGIN,
                           data={"inputDirPath": str(scans), "outputDirPath": str(root), "bundleLayout": "true"})
    assert response.status_code == 200, response.text
    assert response.json()["workers"] == client.get("/system/paths").json()["jpgOnlyWorkers"]
    assert _copies_done(client, session_id)["state"] == "done"
    assert sorted(path.name for path in (root / COMPRESSED_FOLDER / "EBDL002").iterdir()) == ["a.jpg", "b.jpg"]
    assert not (root / BATCHES_FOLDER).exists() and not (root / "CSV").exists()  # nothing is read


def test_copies_of_a_bundle_chosen_with_its_parts(client, tmp_path):
    scans = _bundles(tmp_path / "MBDL005", {"Part 1": ["a.jpeg"], "Part 2": ["b.jpeg"]})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    response = _start(client, session_id, scans, root, compressJpg="true")
    assert response.status_code == 200, response.text
    assert response.json()["batchName"] == "M5"
    assert _copies_done(client, session_id)["state"] == "done"
    assert sorted(path.relative_to(root / COMPRESSED_FOLDER).as_posix() for path in (root / COMPRESSED_FOLDER).rglob("*.jpg")) == [
        "MBDL005/Part 1/a.jpg", "MBDL005/Part 2/b.jpg"]
    assert _wait_done(client, session_id)["state"] == "done"
    assert (root / "CSV" / "M5_2.csv").is_file()
    alone = _session(client)
    other = tmp_path / "3. Output"
    response = client.post(f"/session/{alone}/compress/start", headers=ORIGIN,
                           data={"inputDirPath": str(scans), "outputDirPath": str(other), "bundleLayout": "true"})
    assert response.status_code == 200, response.text
    assert _copies_done(client, alone)["state"] == "done"
    assert sorted(path.relative_to(other / COMPRESSED_FOLDER).as_posix() for path in (other / COMPRESSED_FOLDER).rglob("*.jpg")) == [
        "MBDL005/Part 1/a.jpg", "MBDL005/Part 2/b.jpg"]


def test_copies_never_go_into_the_scans_or_take_scans_from_the_copies(client, tmp_path):
    root = tmp_path / "2. Output"
    inside = _bundles(root / COMPRESSED_FOLDER / "EBDL002", {"": ["a.jpeg"]})
    response = client.post(f"/session/{_session(client)}/compress/start", headers=ORIGIN,
                           data={"inputDirPath": str(inside), "outputDirPath": str(root), "bundleLayout": "true"})
    assert response.status_code == 400 and "where the JPGs are saved" in response.json()["detail"]
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    response = client.post(f"/session/{_session(client)}/compress/start", headers=ORIGIN,
                           data={"inputDirPath": str(scans), "outputDirPath": str(scans / "out"), "bundleLayout": "true"})
    assert response.status_code == 400 and "inside the input folder" in response.json()["detail"]
    response = client.post(f"/session/{_session(client)}/compress/start", headers=ORIGIN,
                           data={"inputDirPath": str(scans), "bundleLayout": "true"})
    assert response.status_code == 400 and response.json()["detail"] == "Choose the output folder first."


@pytest.mark.skipif(__import__("os").name != "nt", reason="a directory junction (Windows)")
def test_a_scans_folder_that_is_a_junction_named_like_a_bundle_is_named_and_read_the_same(client, tmp_path):
    """Review F8: the scans folder MBDL004 is a junction to a folder named o. The quick plan (the folder as chosen)
    named it M4 and Start was accepted; the run's own plan (the folder resolved) refused it ("o is not a bundle
    folder"), so the run ended in error after Start; launch ran it. One rule now: the name of the folder as chosen."""
    import subprocess

    target = _bundles(tmp_path / "elsewhere" / "o", {"": ["a.jpeg", "b.jpeg"]})
    scans = tmp_path / "1. Input" / "MBDL004"
    scans.parent.mkdir(parents=True)
    made = subprocess.run(["cmd", "/c", "mklink", "/J", str(scans), str(target)], capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    assert made.returncode == 0, made.stdout
    from src.generic.bundles import plan_batch_quick
    from src.generic.run_hooks import skip_dir_for
    from src.generic.sheet_list import list_sheets

    resolved = scans.resolve()
    assert resolved.name == "o"
    assert plan_batch_quick(scans, skip_dir_for(scans)).name == "M4"
    root = tmp_path / "2. Output"
    session_id = _session(client)
    response = _start(client, session_id, scans, root)
    assert response.status_code == 200, response.text
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status
    assert (root / BATCHES_FOLDER / "M4" / ".crator" / "run.json").is_file()
    assert plan_batch(resolved, list_sheets(resolved), chosen=scans).name == "M4"
