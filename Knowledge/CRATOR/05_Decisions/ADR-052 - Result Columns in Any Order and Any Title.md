---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-10
tags: [crator, decision/adr, results, export, drawer, columns]
---

# ADR-052: Every result column can be moved and renamed, in Results and in the drawer, and the Layers follow

- Status: built and tested in source on 10 November 2026. To be ported to the main CRATOR (`Update_this.md` item 32),
  without the two columns only this edition writes (`Error`, `Handwriting To Check`).
- Builds on the column order of 1 November 2026 (`Update_this.md` items 9 and 14: the result columns follow the
  drawer's Layers; Results' Column order, saved for the batch or the template).

## Context

The owner, 10 November 2026: "If i want to reorder the file path column or the error column how can i do that? so that
next time the csv or other files be in that order?" Until then only the template's columns could be ordered: `File`
came first and `Error`, `Status`, `Review Notes`, `Folder`, `File Path` and `Handwriting To Check` last, fixed in
`src/generic/export.py`. Asked whether to build it ("Build it and include it in the Update_this.md"), and while it was
being built: "all the ouput columns are reorganisable and also renamable in the template edit and results, and there
should be parity between the results and the layers. Also in the edit template, there should be a pop out layers
button for reorganisation exactly like the results tab. (So essentially they will synchronise)".

## Decisions

1. **CRATOR's own columns move like any other.** A batch keeps the order of all its columns as `run.json`
   `resultLayout`, a template as `crator.resultLayout`: a list of the template's column names and `{"fixed": key}` for
   CRATOR's (`file`, `error`, `status`, `notes`, `folder`, `path`, `check`). A template column may itself be called
   "Error" or "Status", so CRATOR's are never stored by name. The usual order is stored as nothing. A new batch takes
   its template's layout (`runner`).
2. **The template's columns fill their places in their own order.** The layout decides where CRATOR's columns stand;
   the template's columns fill the remaining places in the order of `columns` (`result_layout.resolve`). A column the
   layout does not name (added since) goes after the last one it names; one of CRATOR's it does not name (Handwriting
   To Check once the template has handwriting) goes last, `File` first.
3. **Any column can have another title, in the files only.** `resultTitles` (`{"columns": {name: title}, "fixed": {key:
   title}}`) changes the header of the CSV, Excel and Access files. Inside CRATOR (the review, corrections, AI, the
   template's fields, earlier batches) the column keeps its name, so nothing that refers to it breaks. A title is one
   line of at most 64 characters without `.` `!` `[` `]` `"` or a backtick (Access refuses them); two columns may not share a title
   (letter case aside, as Access); a blank title gives the name back.
4. **One dialog in both places.** Results' **Column order** lists every column (CRATOR's marked *added by CRATOR*), with
   drag by handle, arrows, a title box per column, **Usual places** and **Original titles**; saved for the batch and,
   ticked (the default), for its template. The drawer's Layers panel gets **Columns**, the same dialog for the template
   being edited (**Apply**, then **Save**).
5. **Results and the Layers in step.** An order saved for the template arranges its Layers list the same way (each
   layer where its first column is; `fields.layers_for_columns`, `lib/resultColumns.ts` `layersForColumns`). Dragging a
   layer no longer drops a saved order: the layer's columns move as a block within it, and CRATOR's columns stay right
   after the column they followed (`anchoredLayout`). **Follow this list** and **Sort top to bottom** do the same.
6. **Excel by the column's role, not its place.** `Error` stays a number and `Status` and `Handwriting To Check` keep
   their colours wherever they stand (`export.write_xlsx` reads each column's role from the layout).
7. **The designer keeps it.** Saving a design again keeps `resultLayout` and `resultTitles`, as it keeps the reading
   settings (`agent/api_design.py`).

## Consequences

- With nothing moved or renamed, every result file is byte for byte what it was (`default_layout` gives the old
  header; the tests that read result files pass unchanged).
- An ERP that reads columns by place or by title must be told before columns are moved or renamed (Guide note).
- The sheet table on the Results screen shows the template's columns in the saved order, under their own names.

## Validation

`tests/test_result_layout.py` (14: order, fill, added and missing columns, a template column named "Error", titles,
Access's characters, clashes, what a template keeps), `tests/test_column_order.py` (8 more: the CSV and Excel in the
new order with Error a number and Status red, the default not stored, Handwriting To Check, titles in the files only,
titles refused, the template's order, titles and Layers), `tests/test_handwriting_choice.py` (a template's order gives
a real processed batch that order), `tests/test_eval_design_api.py` (the designer keeps it),
`web/tests/ResultColumns.test.ts` (8, the same rules in the browser, a dragged layer, Layers from a column order).
Headless browser on the synthetic Guide demo: 13 checks (Results: the dialog, moving File Path, a refused title, the
CSV header, the template, reopening; the drawer: Columns, Apply, the Layers follow, Save, the explainer).
