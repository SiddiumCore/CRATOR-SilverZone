---
type: decision
status: accepted
platforms: [windows, macos]
last_verified: 2026-12-01
tags: [crator, decision/adr, result-files, column-titles, erp, generic]
---

# ADR-069: A cell that names a column names it by its title in the result files

- Status: built and tested in source on 1 December 2026 (branch `wp-w` from `launch` 635a0d9 = 2.6.0 published;
  work package WP-W), for SilverZone 2.6.1. **Generic**: `Update_this.md` item 50.
- Builds on ADR-052 (every result column in any order and under any title, `resultTitles`), ADR-068 (the corrected
  values, named in Handwriting To Check when not read for sure).

## Context

The owner, 1 December 2026, for his ERP: "Please change the column name to these, make no mistake." The list is the
last 15 columns of his files: Parent_Name_Handwritten, Mobile_Number_Handwritten, Email_ID_Handwritten,
Whatsapp_Username_Handwritten, FILE, Error, OMRStatus, Review_Notes, Handwriting_To_Check, Correction, Name_Corrected,
Class_Corrected, Section_Corrected, Subject_Corrected, Parent_Name_Corrected. "Correction_Name_Corrected" in his message
is the two columns Correction and Name_Corrected, as today; the other columns with spaces stay as they are (his answers
to the task master). He agreed that only his template changes: titles in the files (`resultTitles`), the columns' own
names unchanged, so AI's requests, the readings and earlier batches are untouched. The task master added the five titles
to his live template (revision 483d2decb1f51c40, backed up first).

2.6.0 already writes those titles in the header. But Handwriting To Check and Review Notes named a column by its own
name (`export.to_check`, `export.notes_for`): the header would say `Parent_Name_Handwritten` and
Handwriting_To_Check `Parent's_Name_Handwritten`, and Review Notes already said "Class/Sec/Serial_No_barcode: Code not
read" under a `Class S No` header. An ERP that matches the cells to the header could not.

## Decision

1. **A cell that names a column names it as the header does**: by its title in the files when it has one
   (`resultTitles` columns, cleaned as the header cleans them: `export.column_titles`), by its name otherwise. In
   Handwriting To Check (`to_check`) and in Review Notes (`notes_for`): "column: note", "Edited: ...", and a settled
   letter's note, which names two columns in its words (`name_hint.titled_note`). AI's unclear corrected values and the
   values with no answer are issues of their columns (`cr_unclear`), so they follow.
2. **One place, every writer**: `export.table_rows` gives both cells their titles, and every result file is made by it:
   the CSV, the Excel workbook, the Access database (made from the CSV), the writer that streams the rows at the end of
   a run and for Save result files (`finish.write_result_files`), the export of selected sheets and of the other
   reading. A batch keeps the titles of its record: Save result files on an earlier batch writes its own header, and its
   Review Notes cells that name a column titled in that batch now name it by that title; every other cell is as it
   was (WP-REL, 1 December 2026: a 2.6.0 batch 16 such cells of 160 sheets, a 2.5.1 batch 17 of 400).
3. **Without titles nothing changes**: the files are those of 2.6.0, byte for byte.
4. **Inside CRATOR a column keeps its name**: Results (the sheet table, its filters, a sheet's issues), the record, the
   corrections, AI's requests, grading. Results on screen shows the columns' names as before (a choice: the screen is
   where the template's own names are worked with; only the files are for the ERP).
5. **The owner's template is changed by the task master, not by code**: the five titles, every other title kept
   (FILENM, FILE, the seven column titles), nothing else. 2.6.0 already writes its new header; 2.6.1 makes the cells
   agree. A batch read with it on 2.6.0 names the columns in those two cells by their old names: update before reading.

## Verification

- `tests/test_titled_cells.py`: without titles the cells as before; with titles every file (CSV, Excel, the streaming
  writer, the export of selected sheets) names the titled columns by their titles in Handwriting To Check and Review
  Notes (an unclear contact value, a value not in its form, a corrected value AI could not read) and a column without a
  title by its name; every name in Handwriting To Check is a column of the header; the record keeps the names; Review
  Notes' "Edited" and a settled letter's note by the titles; the titles the cells use are the header's.
- The owner's three earlier batches (MBDL001, EBDL002, EBDL004; copies of WP-V's readings-proof runs), 2.6.0's code
  against 2.6.1's, each in a process of its own (WP-W's work folder, `w_proof.py`):
  - without titles: CSV byte for byte, Excel and Access cell for cell, on all three;
  - with the titles they were read with (his seven column titles): the header equal, and the only cells that differ
    are Review Notes naming a titled column (20, 7 and 14 cells), each exactly the old one with the name turned into the
    title (`Class S No: Code not read` and the like);
  - with his new titles: the header ends with his list; every name in Handwriting_To_Check is a header column (3,930,
    2,502 and 3,326 names), no note names anything else; CSV = Excel = Access, the Access field names = the header.
- His live template (a copy, revision 483d2decb1f51c40): 2.6.1 compiles it exactly as 2.6.0, the same header, ending
  with his list in both.
- The ERP sample remade with it (WP-V's work folder `erp_sample_261`): the same 12 invented sheets, the header his, its
  cells naming `Class S No`, `Mobile_Number_Handwritten`, `Email_ID_Handwritten`, `Name_Corrected`, all header columns.
