"""Evaluate's previews from the Results index (results_index.IndexSheets, ADR-056 stage 2): every student's checked
sheet and the header preview are the same bytes as when the whole batch was loaded (load_run, the oracle), also after
the batch's scans were moved (ADR-057)."""

import shutil

from src.generic import results_index as ri
from src.generic import runstore
from src.scoring.checked_sheets import header_preview, render_student
from tests.test_checked_sheets import graded  # noqa: F401  (fixture)


def _index(output, where):
    target = where / "index.sqlite"
    if target.exists():
        target.unlink()
    ri.build(output, target)
    return ri.Index(output, ri.connect(target))


def test_checked_sheets_and_the_header_preview_are_the_same_from_the_index(graded, tmp_path):
    output, _outcome, result = graded
    copy = tmp_path / output.name
    shutil.copytree(output, copy)
    index = _index(copy, tmp_path)
    _summary, sheets = runstore.load_run(copy)
    indexed = ri.IndexSheets(index)
    assert len(indexed) == len(sheets)
    assert [dict(item, M=item.get("M")) for item in indexed][0]["file"] == sheets[0]["file"]
    for student in result["students"]:
        old = render_student(copy, result, student["index"], sheets=sheets)
        new = render_student(copy, result, student["index"], sheets=ri.IndexSheets(index))
        assert old == new
    columns = ["Roll"]
    assert header_preview(copy, columns, sheets=sheets, result=result) == header_preview(copy, columns, sheets=ri.IndexSheets(index), result=result)
    index.conn.close()
