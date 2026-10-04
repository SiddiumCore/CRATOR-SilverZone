---
type: product
status: current
platforms: [shared]
last_verified: 2026-10-04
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
   (Gemini and/or offline). **Stop handwriting only** keeps the sheets already
   read; Results continues from there.
2. **Review** — open the results; filter to sheets that need attention (each
   flagged sheet lists why under "Needs review because"); click a value and the
   sheet zooms to that field; correct with the keyboard; select many sheets for
   bulk verify, set value, revert, export selected or copy file names (each
   with Undo); edits are audited; re-export.
3. **Evaluate** — enter or import the answer key (sets supported), choose
   marking (right/wrong/missed, negative, partial, sections), grades and ranks;
   export the results workbook and an in-depth PDF analysis to the results
   folder or a chosen output folder. From a student, Results opens the scan and
   offers "Back to <student>".
4. **Make a template** — "Draw on a scanned template" (align, auto-detect,
   adjust bubble blocks and code/ICR/handwriting zones, including zones outside
   the marker frame) or "Design a new template" (printable sheet); test it on
   sample sheets; the library shows every template with its picture.
5. **Print** — N blank sheets with automatic unique IDs, or one sheet per row of
   an Excel/CSV list (names, barcodes, QR codes printed per student).
6. **Read handwriting later** — Results offers **Read handwriting**, **Continue
   reading handwriting (n left)** after a stopped reading, **Retry handwriting
   (n)** for failed sheets and, in the menu, **Read handwriting again…**; **Stop
   reading** keeps what was read, a failed re-read keeps a sheet's earlier
   value, and the screen re-attaches to a reading still running after you leave
   and return (checkpointed; [[Knowledge/CRATOR/03_Architecture/Gemini Contact Pipeline|Gemini Contact Pipeline]]).
7. **Learn the app** — the **Guide** (sidebar, or F1 for the current screen's
   chapter) explains every screen, button and option with screenshots, search
   and print; "?" links beside titles open the matching section. In the editors
   and an open Evaluate batch it opens in a new tab so unsaved work stays
   ([[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020]]).
8. **Tools** — JPG compression and file-name matching.

## UI promises

- Seven sidebar entries: Process, Results, Evaluate, Templates, then under
  "More" Guide (F1), Tools and Settings; the active run's progress stays visible
  and understandable even when OMR and handwriting speeds differ.
- Nothing destructive happens silently: replacing reviewed results, leaving an
  editor with unsaved changes and deleting templates all ask first.
- Built-in templates are read-only; changes are saved as copies.
- A lost agent connection shows a reconnecting overlay instead of losing work.
- The download surface shows explicit Windows and Apple Silicon macOS downloads.

See [[Knowledge/CRATOR/02_Product/Output Data Contract|Output Data Contract]] and [[Knowledge/CRATOR/03_Architecture/Process and Concurrency Model|Process and Concurrency Model]].
