"""Save readings streamed one sheet at a time (export.export_readings, ADR-056 stage 2): the same files as when each
reading was loaded whole (load_run, the oracle: the old code, kept here); and the AI passes' start checks from the
index give the old answers."""

import zipfile
from datetime import datetime

import pytest

from src.generic import export, results_index as ri, runstore
from src.generic.handwriting_plan import ai_unsure_zones, batch_columns, unsure_columns
from tests.test_overlay import make_record

MOMENT = datetime(2026, 11, 14, 10, 30, 5)


def old_export_readings(output_dir, readings, formats):
    """export_readings as it was before stage 2: each reading through load_run."""
    from src.generic.result_files import result_name

    files = []
    exported_at = MOMENT.strftime("%d %b %Y, %H:%M").lstrip("0")
    for name in [name for name in export.READINGS if name in set(readings)]:
        summary, sheets = runstore.load_run(output_dir, intelligent=export.READINGS[name])
        header, rows = export.table_rows(summary, sheets)
        stem = f"{result_name(output_dir, summary)} - {export.READING_NAMES[name]} - {MOMENT:%Y-%m-%d %H.%M.%S}"
        for kind in [kind for kind in ("xlsx", "csv") if kind in set(formats)]:
            folder = export._type_folder(output_dir, kind, summary)
            if kind == "csv":
                files.append(export.write_csv(folder / f"{stem} old.csv", header, rows))
            else:
                extra = [("Exported", exported_at)] + export.reading_info(summary, export.READINGS[name])
                files.append(export.write_xlsx(folder / f"{stem} old.xlsx", header, rows, summary, sheets, extra_info=extra))
    return files


def parts(path):
    with zipfile.ZipFile(path) as book:
        return {name: book.read(name) for name in book.namelist() if name != "docProps/core.xml"}


@pytest.mark.parametrize("seed", [51, 52])
def test_save_readings_writes_the_files_the_whole_batch_wrote(tmp_path, seed):
    out = make_record(tmp_path, 700, seed, "part")
    new = export.export_readings(out, ["intelligent", "standard"], ["xlsx", "csv"], now=MOMENT)
    old = old_export_readings(out, ["intelligent", "standard"], ["xlsx", "csv"])
    assert [path.rsplit(".", 1)[1] for path in new["files"]] == ["xlsx", "csv", "xlsx", "csv"]
    for made, oracle in zip(new["files"], old):
        if made.endswith(".csv"):
            assert open(made, "rb").read() == oracle.read_bytes()
        else:
            assert parts(made) == parts(oracle)
    assert not list(out.glob("**/*.tmp"))


@pytest.mark.parametrize("seed", [53, 54])
def test_the_ai_start_checks_from_the_index(tmp_path, seed):
    out = make_record(tmp_path, 200, seed, "part")
    target = tmp_path / "index.sqlite"
    ri.build(out, target)
    index = ri.Index(out, ri.connect(target))
    sheets = runstore.load_run(out)[1]
    zones = ai_unsure_zones(runstore.load_template_meta(out)[1])
    assert index.any_sheet(lambda sheet: unsure_columns(sheet, zones)) == any(unsure_columns(sheet, zones) for sheet in sheets)
    assert index.any_sheet(lambda sheet: batch_columns(sheet, zones)) == any(batch_columns(sheet, zones) for sheet in sheets)
    assert index.any_sheet(lambda sheet: False) is False
    index.conn.close()


def test_export_selected_writes_the_files_the_whole_selection_wrote(tmp_path, monkeypatch):
    from src.generic import export as module

    out = make_record(tmp_path, 400, 55, "part")
    sheets = runstore.load_run(out)[1]
    wanted = [sheet["i"] for sheet in sheets[3::7]]
    monkeypatch.setattr(module, "datetime", type("Fixed", (datetime,), {"now": classmethod(lambda cls, tz=None: MOMENT)}))
    summary = runstore.load_run(out)[0]
    old = module.export_selected(out, summary, [sheet for sheet in sheets if sheet["i"] in set(wanted)], len(sheets))
    old_bytes = {"csv": open(old["csv"], "rb").read(), "xlsx": parts(old["xlsx"])}
    for path in (old["csv"], old["xlsx"]):
        __import__("os").remove(path)
    new = module.export_selected_stream(out, wanted, len(sheets))
    assert (new["name"], new["count"]) == (old["name"], old["count"])
    assert open(new["csv"], "rb").read() == old_bytes["csv"] and parts(new["xlsx"]) == old_bytes["xlsx"]