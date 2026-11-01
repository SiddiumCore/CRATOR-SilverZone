"""Result columns follow the drawer's Layers list, and a batch's order can be changed on the Results screen,
for that batch and optionally its template (owner, 1 November 2026)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from src.generic import runstore
from src.generic.fields import layer_order, normalize_crator, output_columns
from tests.test_results_round3 import ORIGIN, PAGE, _open, _seed_run, _summary, client  # noqa: F401  (fixture)


def _choice(fid, name, origin, rows=1):
    return {"id": fid, "kind": "choice", "name": name, "role": "info", "rows": rows, "cols": 2, "origin": origin,
            "bubble": [20, 20], "gap": [30, 30], "values": ["A", "B"], "labels": [name] if rows == 1 else {"prefix": name, "start": 1}}


def _meta(**extra):
    # Created bottom first: the questions, then a box at the top, then a zone between them.
    fields = [_choice("q", "Q", [100, 900], rows=3), _choice("top", "Top", [100, 100])]
    zones = [{"id": "z", "kind": "barcode", "name": "Code", "rect": [100, 500, 300, 60]}]
    return normalize_crator({"fields": fields, "zones": zones, **extra}, PAGE)


def test_columns_follow_the_layers_top_to_bottom():
    meta = _meta()
    assert [item["name"] for _kind, item in layer_order(meta)] == ["Top", "Code", "Q"]
    assert output_columns(meta) == ["Top", "Code", "Q1", "Q2", "Q3"]


def test_items_on_one_row_go_left_to_right():
    fields = [_choice("b", "Right", [600, 105]), _choice("a", "Left", [100, 100])]
    assert output_columns(normalize_crator({"fields": fields, "zones": []}, PAGE)) == ["Left", "Right"]


def test_a_saved_order_still_wins_and_new_columns_follow_it():
    assert output_columns(_meta(columns=["Q3", "Code"])) == ["Q3", "Code", "Top", "Q1", "Q2"]


def test_layers_arranged_by_dragging_set_the_columns():
    """Owner, 1 November 2026: the Layers list can be put in any order by dragging (``layerOrder``)."""
    meta = _meta(layerOrder=["q", "top", "z"])
    assert [item["name"] for _kind, item in layer_order(meta)] == ["Q", "Top", "Code"]
    assert output_columns(meta) == ["Q1", "Q2", "Q3", "Top", "Code"]


def test_items_missing_from_the_arranged_order_follow_in_page_order():
    # An item added after the list was arranged joins the bottom; a deleted item's id is dropped on save.
    fields = [_choice("q", "Q", [100, 900], rows=3), _choice("top", "Top", [100, 100]), _choice("mid", "Mid", [100, 700])]
    zones = [{"id": "z", "kind": "barcode", "name": "Code", "rect": [100, 500, 300, 60]}]
    meta = normalize_crator({"fields": fields, "zones": zones, "layerOrder": ["q", "gone", "q", "top"]}, PAGE)
    assert meta["layerOrder"] == ["q", "top"]
    assert [item["name"] for _kind, item in layer_order(meta)] == ["Q", "Top", "Code", "Mid"]


def test_an_arranged_order_naming_no_item_is_dropped():
    assert "layerOrder" not in _meta(layerOrder=["gone"])
    with pytest.raises(Exception, match="layerOrder"):
        _meta(layerOrder="q,top")


def test_a_saved_results_order_still_wins_over_the_arranged_layers():
    assert output_columns(_meta(layerOrder=["q", "top", "z"], columns=["Code"])) == ["Code", "Q1", "Q2", "Q3", "Top"]


def test_a_group_column_sits_where_its_first_block_is():
    fields = [_choice("q", "Q", [100, 900], rows=2), _choice("top", "Top", [100, 100])]
    meta = normalize_crator({"fields": fields, "zones": [], "groups": [{"column": "Both", "labels": ["Q1", "Q2"]}]}, PAGE)
    assert output_columns(meta) == ["Top", "Both"]


def test_the_batch_order_must_list_each_column_once(tmp_path):
    out = _seed_run(tmp_path, zones=())
    columns = runstore.read_summary(out)["columns"]
    with pytest.raises(runstore.ColumnOrderError):
        runstore.set_column_order(out, columns[:-1])
    with pytest.raises(runstore.ColumnOrderError):
        runstore.set_column_order(out, columns + [columns[0]])
    assert runstore.set_column_order(out, list(reversed(columns))) == list(reversed(columns))
    summary = runstore.read_summary(out)
    assert summary["columns"] == list(reversed(columns)) and summary["columnsOrdered"] is True


def _header(out: Path) -> list:
    with (out / f"{out.name}.csv").open(encoding="utf-8-sig", newline="") as handle:
        return next(csv.reader(handle))


def _template(client, name="Seed template") -> str:
    document = {"pageDimensions": PAGE, "preProcessors": [], "crator": _meta(name=name)}
    saved = client.post("/api/templates", json={"document": document}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    return saved.json()["template"]["id"]


def test_results_saves_the_order_for_the_batch_and_rewrites_its_files(client, tmp_path):
    out = _seed_run(tmp_path, zones=())
    run = _open(client, out)
    assert client.post("/api/runs/export", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    order = ["roll", "Q2", "Q1"]
    response = client.post("/api/runs/columns", json={"dir": run, "columns": order}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    assert response.json()["template"] == {"saved": False}
    header = _header(out)
    assert [column for column in header if column in order] == order
    assert _summary(client, run)["summary"]["columns"] == order
    bad = client.post("/api/runs/columns", json={"dir": run, "columns": ["roll", "Q2"]}, headers=ORIGIN)
    assert bad.status_code == 400 and "each of this batch's columns once" in bad.text


def test_results_can_save_the_order_into_the_template(client, tmp_path):
    template_id = _template(client)
    out = _seed_run(tmp_path, zones=())
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    summary.update(templateId=template_id, columns=["Top", "Code", "Q1", "Q2", "Q3"])
    (out / ".crator" / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    run = _open(client, out)
    order = ["Q3", "Q2", "Q1", "Code", "Top"]
    response = client.post("/api/runs/columns", json={"dir": run, "columns": order, "template": True}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    assert response.json()["template"] == {"saved": True, "name": "Seed template"}
    document = client.get(f"/api/templates/{template_id}").json()["document"]
    assert output_columns(document["crator"]) == order


def test_a_built_in_template_keeps_its_order(client, tmp_path):
    out = _seed_run(tmp_path, zones=())
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    summary["templateId"] = "olympiad-50"
    (out / ".crator" / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    run = _open(client, out)
    response = client.post("/api/runs/columns", json={"dir": run, "columns": ["roll", "Q1", "Q2"], "template": True}, headers=ORIGIN)
    assert response.status_code == 200 and response.json()["template"]["saved"] is False
    assert "read-only" in response.json()["template"]["reason"]
