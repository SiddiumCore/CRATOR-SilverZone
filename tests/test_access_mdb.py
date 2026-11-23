"""The Access result file is a Jet 4 ``.mdb`` (Access 2002-2003), not an ``.accdb`` (owner, 23 November 2026: "Our ERP
wants mdb file for Access and not accdb"). Its names, the listing of a batch's files (an older batch's ``.accdb`` too),
what a rewrite does with that ``.accdb``, and, on a PC with Access, each of the three Windows ways for real."""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.generic.result_files import (
    batch_files,
    batch_taken,
    existing_result_paths,
    old_access_path,
    present_kinds,
    record_names,
    result_path,
    shared_paths,
)
from src.tools import access_export
from tests.test_bundle_batches import _shared_record
from tests.test_moved_scans_readers import SAMPLES, _bundles, _session, _start, _wait_done
from tests.test_moved_scans_readers import client  # noqa: F401  (fixture)
from tests.test_results_round3 import ORIGIN, _open, _seed_run, _summary

ROOT = Path(__file__).resolve().parents[1]
JET4 = b"\x00\x01\x00\x00Standard Jet DB\x00" + b"\x01"  # the first 0x15 bytes of an Access 2000-2003 .mdb
ACE = b"\x00\x01\x00\x00Standard ACE DB\x00" + b"\x03"  # an .accdb


def _fake_writer(made: list):
    """``export_csv_to_access`` as the real one names its file, writing a Jet 4 header."""

    def fake(csv_path, accdb_path=None, **_kwargs):
        target = Path(accdb_path) if accdb_path else Path(csv_path).with_suffix(".mdb")
        target.write_bytes(JET4 + b"rows")
        made.append(target)
        return access_export.AccessExportResult(ok=True, csv_path=Path(csv_path), accdb_path=target, message="ok")

    return fake


# ------------------------------------------------------------------ names


def test_the_access_file_is_named_mdb_in_both_layouts(tmp_path):
    root, record = _shared_record(tmp_path)
    assert result_path(record, "accdb") == root / "Access" / "E2_M5.mdb"
    assert shared_paths(root, "E2_M5")["accdb"] == root / "Access" / "E2_M5.mdb"
    older = _seed_run(tmp_path / "old")  # a batch from before 11 November 2026: its files beside its record
    assert result_path(older, "accdb") == older / "seeded.mdb"
    assert old_access_path(result_path(older, "accdb")) == older / "seeded.accdb"
    assert access_export.ACCESS_SUFFIX == ".mdb" and ".mdb" in access_export.INSTALL_MESSAGE


def test_the_access_file_carries_the_count_like_the_others(tmp_path):
    root, record = _shared_record(tmp_path)
    run = record / ".crator" / "run.json"
    summary = json.loads(run.read_text(encoding="utf-8"))
    summary["resultCount"] = 2727
    run.write_text(json.dumps(summary), encoding="utf-8")
    assert result_path(record, "csv") == root / "CSV" / "E2_M5_2727.csv"
    assert result_path(record, "accdb") == root / "Access" / "E2_M5_2727.mdb"
    assert record_names(record) == ["e2_m5_2727.csv", "e2_m5_2727.xlsx", "e2_m5_2727.mdb", "e2_m5_2727.accdb",
                                    "e2_m5_2727_access_export_warning.txt"]


def test_mdb_is_a_name_for_the_access_kind(tmp_path):
    import main

    assert main.normalize_formats("csv,mdb") == ["csv", "accdb"]
    assert main.normalize_formats("xlsx,accdb") == ["csv", "xlsx", "accdb"]


# ------------------------------------------------------------------ listing: the new .mdb and an older .accdb


def test_the_batch_files_pattern_takes_mdb_and_the_older_accdb(tmp_path):
    root = tmp_path / "Output"
    (root / "Access").mkdir(parents=True)
    names = ["E2.mdb", "E2_1928.mdb", "E2_1928.accdb", "E2.accdb", "E2_1928_ACCESS_EXPORT_WARNING.txt",
             "E2 (2)_12.mdb", "E2_M3_500.accdb", "E2_1928.ldb", "E2_1928.mdb.bak"]
    for name in names:
        (root / "Access" / name).write_bytes(b"")
    assert [path.name for path in batch_files(root, "E2")] == sorted(
        ["E2.accdb", "E2.mdb", "E2_1928.accdb", "E2_1928.mdb", "E2_1928_ACCESS_EXPORT_WARNING.txt"])
    assert [path.name for path in batch_files(root, "E2 (2)")] == ["E2 (2)_12.mdb"]


@pytest.mark.parametrize("name", ["E2.mdb", "E2_7.accdb"])
def test_an_access_file_alone_takes_the_batch_name(tmp_path, name):
    root = tmp_path / "Output"
    (root / "Access").mkdir(parents=True)
    assert not batch_taken(root, "E2")
    (root / "Access" / name).write_bytes(b"")
    assert batch_taken(root, "E2")


def test_an_older_batch_lists_its_accdb_until_an_mdb_is_there(tmp_path):
    root, record = _shared_record(tmp_path)
    (root / "Access").mkdir()
    assert "accdb" not in present_kinds(record)
    (root / "Access" / "E2_M5.accdb").write_bytes(ACE)  # written by CRATOR before 23 November 2026
    assert existing_result_paths(record)["accdb"] == root / "Access" / "E2_M5.accdb"
    assert "accdb" in present_kinds(record) and "accdb" not in present_kinds(record, exclude=["accdb"])
    (root / "Access" / "E2_M5.mdb").write_bytes(JET4)
    assert existing_result_paths(record)["accdb"] == root / "Access" / "E2_M5.mdb"  # the current one first


# ------------------------------------------------------------------ writing again: the older .accdb goes, nothing else


def test_writing_again_replaces_the_older_accdb_with_the_mdb(tmp_path, monkeypatch):
    from src.generic.export import build_outputs

    made: list = []
    monkeypatch.setattr(access_export, "export_csv_to_access", _fake_writer(made))
    root, record = _shared_record(tmp_path)
    (root / "Access").mkdir()
    (root / "Access" / "E2_M5.accdb").write_bytes(ACE)
    (root / "Access" / "E2_M5_1.accdb").write_bytes(b"the owner's own database")  # another name: never touched
    (root / "Access" / "E2_M5 copy.accdb").write_bytes(b"the owner's own copy")
    written = build_outputs(record, formats=["csv"] + present_kinds(record, exclude=["csv"]))
    assert Path(written["accdb"]) == root / "Access" / "E2_M5.mdb" and made == [root / "Access" / "E2_M5.mdb"]
    assert sorted(path.name for path in (root / "Access").iterdir()) == ["E2_M5 copy.accdb", "E2_M5.mdb", "E2_M5_1.accdb"]
    assert not written.get("fileWarnings")


def test_an_older_batch_beside_its_record_gets_its_mdb_there(tmp_path, monkeypatch):
    from src.generic.export import build_outputs

    made: list = []
    monkeypatch.setattr(access_export, "export_csv_to_access", _fake_writer(made))
    out = _seed_run(tmp_path)
    (out / "seeded.accdb").write_bytes(ACE)
    written = build_outputs(out, formats=["csv", "accdb"])
    assert Path(written["accdb"]) == out / "seeded.mdb" == made[0]
    assert not (out / "seeded.accdb").exists()


def test_the_older_accdb_stays_when_the_mdb_was_not_written(tmp_path, monkeypatch):
    from src.generic.export import build_outputs

    monkeypatch.setattr(access_export, "export_csv_to_access",
                        lambda *_args, **_kwargs: SimpleNamespace(ok=False, accdb_path=None, message="no engine"))
    root, record = _shared_record(tmp_path)
    (root / "Access").mkdir()
    (root / "Access" / "E2_M5.accdb").write_bytes(ACE)
    written = build_outputs(record, formats=["csv", "accdb"])
    assert written["accdb"] is None and written["accessWarning"] == "no engine"
    assert (root / "Access" / "E2_M5.accdb").read_bytes() == ACE


def test_an_older_accdb_open_in_access_is_left_and_said(tmp_path, monkeypatch):
    from src.generic.export import build_outputs

    made: list = []
    monkeypatch.setattr(access_export, "export_csv_to_access", _fake_writer(made))
    root, record = _shared_record(tmp_path)
    (root / "Access").mkdir()
    older = root / "Access" / "E2_M5.accdb"
    older.write_bytes(ACE)
    real_unlink = Path.unlink

    def held(self, *args, **kwargs):
        if self.name == "E2_M5.accdb":
            raise PermissionError(32, "The process cannot access the file because it is being used by another process")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", held)
    written = build_outputs(record, formats=["csv", "accdb"])
    assert Path(written["accdb"]).is_file() and older.is_file()
    assert written["fileWarnings"] == [
        "The older Access file E2_M5.accdb could not be removed (it is open in another program or read-only), so it was "
        "left beside the new E2_M5.mdb. Close it and save the result files again."]


def test_results_lists_and_opens_an_older_batchs_accdb(client, tmp_path):  # noqa: F811
    out = _seed_run(tmp_path)
    (out / "seeded.accdb").write_bytes(ACE)
    run = _open(client, out)
    assert _summary(client, run)["files"]["accdb"] == str(out / "seeded.accdb")
    opened = client.post("/api/runs/open-path", json={"dir": run, "which": "accdb"}, headers=ORIGIN)
    assert opened.status_code == 200, opened.text
    assert client.opened[-1] == out / "seeded.accdb"
    (out / "seeded.mdb").write_bytes(JET4)
    assert _summary(client, run)["files"]["accdb"] == str(out / "seeded.mdb")
    assert client.post("/api/runs/open-path", json={"dir": run, "which": "accdb"}, headers=ORIGIN).status_code == 200
    assert client.opened[-1] == out / "seeded.mdb"


def test_replace_removes_the_replaced_batchs_accdb_and_nothing_of_another_name(client, tmp_path):  # noqa: F811
    """The same bundles again with Replace it (CSV and Excel only): the replaced record's E2_2.accdb (what CRATOR wrote
    before 23 November 2026) goes with its other files; the owner's E2_1.accdb stays and is named."""
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "Output"
    first = _session(client)
    assert _start(client, first, scans, root).status_code == 200
    assert _wait_done(client, first)["state"] == "done"
    (root / "Access").mkdir()
    (root / "Access" / "E2_2.accdb").write_bytes(ACE)
    (root / "Access" / "E2_1.accdb").write_bytes(b"the owner's own database")
    shutil.copy(SAMPLES[0], scans / "EBDL002" / "c.jpeg")
    again = _session(client)
    assert _start(client, again, scans, root, batchName="E2").status_code == 200  # Replace it
    status = _wait_done(client, again)
    assert status["state"] == "done"
    assert sorted(path.name for path in (root / "Access").iterdir()) == ["E2_1.accdb"]
    assert (root / "Access" / "E2_1.accdb").read_bytes() == b"the owner's own database"
    assert any("E2_1.accdb: not CRATOR's files for this batch, left in place." in line for line in status.get("warnings") or []), status


def test_replace_with_the_same_count_removes_the_replaced_batchs_accdb(client, tmp_path):  # noqa: F811
    """The same bundles and the same sheets again with Replace it (CSV and Excel only): E2_2.accdb is no longer the
    batch's Access file's name (that is E2_2.mdb), so it goes with the replaced batch's files instead of staying behind
    with the previous results."""
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "Output"
    first = _session(client)
    assert _start(client, first, scans, root).status_code == 200
    assert _wait_done(client, first)["state"] == "done"
    (root / "Access").mkdir()
    (root / "Access" / "E2_2.accdb").write_bytes(ACE)
    again = _session(client)
    assert _start(client, again, scans, root, batchName="E2").status_code == 200  # Replace it
    assert _wait_done(client, again)["state"] == "done"
    assert not list((root / "Access").iterdir())
    assert sorted(path.name for path in (root / "CSV").iterdir()) == ["E2_2.csv"]


# ------------------------------------------------------------------ the format check


def test_jet_version_reads_the_header(tmp_path):
    (tmp_path / "a.mdb").write_bytes(JET4 + b"\x00" * 64)
    (tmp_path / "b.accdb").write_bytes(ACE + b"\x00" * 64)
    (tmp_path / "c.mdb").write_bytes(b"short")
    assert access_export.jet_version(tmp_path / "a.mdb") == 1
    assert access_export.jet_version(tmp_path / "b.accdb") is None
    assert access_export.jet_version(tmp_path / "c.mdb") is None
    assert access_export.jet_version(tmp_path / "missing.mdb") is None


def test_a_way_that_made_an_accdb_is_not_published(tmp_path, monkeypatch):
    """Should Access make an .accdb in spite of the format asked for, that file is refused and the next way is tried."""
    monkeypatch.setattr(access_export.sys, "platform", "win32")
    tried = []

    def way(header):
        def create(**kwargs):
            tried.append(header[4:19])
            kwargs["temp_accdb_path"].write_bytes(header + b"\x00" * 64)
            return 1
        return create

    monkeypatch.setattr(access_export, "_create_access_database_with_text_isam", way(ACE))
    monkeypatch.setattr(access_export, "_create_access_database_with_access_rows", way(ACE))
    monkeypatch.setattr(access_export, "_create_access_database_with_adox", way(JET4))
    csv_path = tmp_path / "results.csv"
    csv_path.write_text("ID\n001F04\n", encoding="utf-8")
    result = access_export.export_csv_to_access(csv_path)
    assert result.ok and result.accdb_path == tmp_path / "results.mdb"
    assert tried == [b"Standard ACE DB", b"Standard ACE DB", b"Standard Jet DB"]
    assert access_export.jet_version(result.accdb_path) == 1
    assert sorted(path.name for path in tmp_path.iterdir()) == ["results.csv", "results.mdb"]


def test_every_way_asks_for_the_jet4_format():
    source = (ROOT / "src" / "tools" / "access_export.py").read_text(encoding="utf-8")
    assert source.count("NewCurrentDatabase(str(temp_accdb_path), ACCESS_2002_FORMAT)") == 2
    assert "Jet OLEDB:Engine Type={JET4_ENGINE_TYPE}" in source
    assert access_export.ACCESS_2002_FORMAT == 10 and access_export.JET4_ENGINE_TYPE == 5
    assert "CharacterSet=65001" in source and "CharacterSet=ANSI" not in source


# ------------------------------------------------------------------ the real ways, on a PC with Access (Windows)

REAL_WAY = r"""
import csv, json, sys
from pathlib import Path
from src.tools import access_export as ae

way, csv_path, target = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
headers = [h.strip() for h in next(csv.reader(csv_path.open(encoding="utf-8-sig", newline="")))]
mapping = ae._field_mapping(headers)
if way == "export":
    result = ae.export_csv_to_access(csv_path, target)
    if not result.ok:
        print(json.dumps({"skip": result.message}))
        raise SystemExit(0)
    rows = result.rows_exported
else:
    create = {"text_isam": ae._create_access_database_with_text_isam,
              "access_rows": ae._create_access_database_with_access_rows,
              "adox": ae._create_access_database_with_adox}[way]
    try:
        rows = create(csv_path=csv_path, temp_accdb_path=target, table_name=ae.TABLE_NAME, headers=headers, mapping=mapping)
    except ae.AccessExportDependencyError as exc:
        print(json.dumps({"skip": str(exc)[:300]}))
        raise SystemExit(0)
head = target.read_bytes()[:0x15]
import pythoncom, win32com.client
pythoncom.CoInitialize()
connection = win32com.client.Dispatch("ADODB.Connection")
connection.Open(f"Provider=Microsoft.ACE.OLEDB.12.0;Data Source={target};Mode=Read;")
engine = connection.Properties("Jet OLEDB:Engine Type").Value
records = win32com.client.Dispatch("ADODB.Recordset")
records.Open(f"SELECT * FROM [{ae.TABLE_NAME}]", connection, 0, 1)
names = [records.Fields(i).Name for i in range(records.Fields.Count)]
values = []
while not records.EOF:
    values.append(["" if records.Fields(i).Value is None else str(records.Fields(i).Value) for i in range(records.Fields.Count)])
    records.MoveNext()
records.Close()
connection.Close()
print(json.dumps({"rows": rows, "head": head[4:19].decode("ascii", "replace"), "version": head[0x14], "engine": engine,
                  "names": names, "values": values}, ensure_ascii=True))
"""

# Invented words only (checked against the owner's readings): accented Latin, and Devanagari letters with vowel signs.
# The text import (the first way) read its UTF-8 file as ANSI before 23 November 2026 and garbled every one of them.
NON_ENGLISH = ["Brövàk Ñelzüt ✓", "कखगघ केखोगि", "Zéfirôn कोखा"]
INVENTED = [
    ["Roll No", "Note", "Q1", "Long", "E-mail"],
    ["001F04", NON_ENGLISH[0], "A", "L" * 300, "x@example.invalid"],
    ["000123", NON_ENGLISH[1], "", "", ""],
    ["9", "it's \"quoted\", with comma", "B|C", "x", "y@example.invalid"],
    ["000045", NON_ENGLISH[2], "D", "", ""],
]


def _real_way(tmp_path: Path, way: str):
    if sys.platform != "win32":
        pytest.skip("The Windows Access ways need Windows")
    pytest.importorskip("win32com.client")
    csv_path = tmp_path / "invented.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        csv.writer(handle).writerows(INVENTED)
    target = tmp_path / ("invented.mdb" if way == "export" else f".invented.{way}.tmp.mdb")
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    result = subprocess.run([sys.executable, "-c", REAL_WAY, way, str(csv_path), str(target)], capture_output=True,
                            text=True, encoding="utf-8", timeout=300, env=env, cwd=str(ROOT))
    if result.returncode != 0:
        pytest.skip(f"Access or its database engine cannot be used here: {result.stderr.strip()[-300:]}")
    answer = json.loads(result.stdout.strip().splitlines()[-1])
    if "skip" in answer:
        pytest.skip(f"Access or its database engine is not installed here: {answer['skip']}")
    return target, answer


@pytest.mark.parametrize("way", ["text_isam", "access_rows", "adox", "export"])
def test_each_way_writes_a_jet4_mdb_equal_to_the_csv(tmp_path, way):
    target, answer = _real_way(tmp_path, way)
    assert answer["head"] == "Standard Jet DB" and answer["version"] == 1  # Jet 4: Access 2000-2003, not ACE (.accdb)
    assert answer["engine"] == 5  # ACE reads it as a Jet 4.0 database
    assert access_export.jet_version(target) == 1
    assert answer["rows"] == len(INVENTED) - 1
    assert answer["names"] == ["Roll No", "Note", "Q1", "Long", "E-mail"]
    assert [row[1] for row in answer["values"] if any(ord(ch) > 127 for ch in row[1])] == NON_ENGLISH  # not garbled
    assert answer["values"] == INVENTED[1:]  # every value, Unicode and 300 letters included, in the CSV's order
    if way == "export":
        assert sorted(path.name for path in tmp_path.iterdir()) == ["invented.csv", "invented.mdb"]
