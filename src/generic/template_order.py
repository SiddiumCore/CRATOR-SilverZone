"""A batch's result columns as its template arranges them now (owner, 14 November 2026: "The order and the names set in
the results folder should also reflect in the edit templates too").

A batch keeps the order its result files were written with (``run.json``); its template keeps the order for the next
batches (``crator.resultLayout``, ``resultTitles``, ``resultHidden``). When the two differ, the Results screen's Column
order offers **Use the template's order**: these rows, for this batch's columns. Nothing is written here; the batch
changes only when Column order is saved. Standard library only (with ``result_layout`` and ``fields``).
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

from src.generic import result_layout
from src.generic.fields import output_columns


def rows_key(rows: Sequence[Dict[str, Any]]) -> List[tuple]:
    """What makes two lists of rows the same: the columns in order, their titles and whether each is left out."""
    return [(row.get("fixed") or "", row.get("name"), row.get("title") or row.get("name"), bool(row.get("hidden"))) for row in rows]


def template_rows(meta: Dict[str, Any], columns: Sequence[str], fixed_keys: Sequence[str], checked: Sequence[str] = ()) -> List[Dict[str, Any]]:
    """The rows (``{name, title, fixed, hidden}``, as ``GET /runs/summary`` lists ``resultColumns``) of a batch with these
    template ``columns`` and these of CRATOR's columns (``fixed_keys``), arranged as the template ``meta`` arranges them
    now: its column order (a column the template no longer has after its own), its layout, titles and left-out columns.
    ``checked``: the batch's handwriting and boxed-character columns (``toCheck``: listed in Handwriting To Check)."""
    checked = set(checked)
    columns = [str(column) for column in columns]
    present = set(columns)
    order = output_columns(meta)
    known = set(order)
    ordered = [column for column in order if column in present] + [column for column in columns if column not in known]
    optional = {key for key in fixed_keys if key in result_layout.OPTIONAL}
    layout = result_layout.resolve(meta.get("resultLayout"), ordered, optional)
    titles = result_layout.titles_for(meta.get("resultTitles"), columns)
    hidden = result_layout.hidden_for(meta.get("resultHidden"), columns)
    return [
        {"name": result_layout.FIXED[key] if key else str(item), "title": result_layout.title(item, titles), "fixed": key,
         **({"hidden": True} if result_layout.is_hidden(item, hidden) else {}),
         **({"toCheck": True} if not key and item in checked else {})}
        for item in layout
        for key in [result_layout.fixed_key(item)]
    ]
