---
type: product
status: current
platforms: [shared]
last_verified: 2026-10-03
tags: [crator, product/workflow]
---

# Product scope and user workflows

CRATOR is a local, generic OMR platform with a browser UI and a local agent. It
reads any sheet described by a template, lets a reviewer correct results next
to the scan, grades the batch, and designs and prints new sheets, without
installing Python. Screen map: [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]].

## Primary flows

1. **Process** — choose a template, the scans folder and an output folder;
   test on a few sample sheets (calibrate if marks are off-centre); process all;
   CSV + Excel (Access optional). Handwriting zones can be read in the same run
   (Gemini and/or offline).
2. **Review** — open the results; filter to sheets that need attention; click a
   value and the sheet zooms to that field; correct with the keyboard; edits are
   audited; re-export.
3. **Evaluate** — enter or import the answer key (sets supported), choose
   marking (right/wrong/missed, negative, partial, sections), grades and ranks;
   export the results workbook and an in-depth PDF analysis.
4. **Make a template** — draw on an existing scan or PDF (align, auto-detect,
   adjust bubble blocks and code/ICR/handwriting zones), or design a new
   printable sheet; test it on sample sheets; the library shows every template
   with its picture.
5. **Print** — N blank sheets with automatic unique IDs, or one sheet per row of
   an Excel/CSV list (names, barcodes, QR codes printed per student).
6. **Read handwriting later** — from Results, read a run's handwriting zones
   after the fact (checkpointed).
7. **Tools** — JPG compression and file-name matching.

## UI promises

- Six tabs (Process, Results, Evaluate, Templates, Tools, Settings); the active
  run's progress stays visible and understandable even when OMR and handwriting
  speeds differ.
- Nothing destructive happens silently: replacing reviewed results, leaving an
  editor with unsaved changes and deleting templates all ask first.
- Built-in templates are read-only; changes are saved as copies.
- A lost agent connection shows a reconnecting overlay instead of losing work.
- The download surface shows explicit Windows and Apple Silicon macOS downloads.

See [[Knowledge/CRATOR/02_Product/Output Data Contract|Output Data Contract]] and [[Knowledge/CRATOR/03_Architecture/Process and Concurrency Model|Process and Concurrency Model]].
