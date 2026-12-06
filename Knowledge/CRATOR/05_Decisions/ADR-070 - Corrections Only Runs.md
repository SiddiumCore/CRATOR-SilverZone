---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-12-06
tags: [crator, decision/adr, silverzone, correction, ai, google-batch, template, process]
---

# ADR-070: "Corrections only": a template with no handwriting box whose correction window is checked with AI

- Status: built and tested in source on 6 December 2026 (branch `wp-co` from `launch` 967b742 = 2.6.1 published; work
  package WP-C; the branch name `wp-c` was taken by an older package), for SilverZone 2.6.2; the release review's fixes
  (F1-F4, B1: the screens' counts and words of a windows-only batch, every window failed said, box and plain templates'
  files as in 2.6.1) on the same branch the same day (WP-V2). **SilverZone only** (the
  correction window and its AI: ADR-064, ADR-066, ADR-068), so not in `Update_this.md`.
- Builds on ADR-066 (AI's verdict on the sheets the finder flags), ADR-067 (the one choice, the run panel), ADR-068 (the
  corrected values), ADR-069 (titles in the cells).

## Context

The owner, 6 December 2026: Correction, the five corrected values and Handwriting_To_Check for his OLD 1.27 lakh sheets,
read months ago on 2.3.x and 2.4.0, without reading anything else again; the new columns are added to his old result
files by matching the file name; the original scans are used ("Small update 2.6.2"). He made a copy of his template
with everything but the upper part removed: AI was never called.

Why (the task master's reading, confirmed): `web/src/lib/handwriting.ts` `runPlan` made a template with no handwriting
box "Don't read" (`effective = "off"` when `offer.zones` is 0; `batchPossible` needs `offer.offline > 0`), so the run
asked for nothing after the reading and the window fell back to the check on this computer. And on the agent, every step
of the AI correction path assumed a handwriting box:

- `agent/app.py` `start_run`: the AI key was fetched only for boxes set to AI (`ai_boxes(meta)`); the Google batch after
  the reading started only after a reading of boxes (`combined_mode`); the at-once check of "During the reading" only
  with handwriting zones read (`bool(handwriting_zones)`).
- `agent/api.py` `begin_ai_batch`: a batch of a template without handwriting zones was refused ("This run's template has
  no handwriting zones."), and so was a batch with no handwriting value to ask (the index's `batch_columns`).
- `agent/ai_batches.py`: a batch with nothing to send said "No sheet has a value to read with AI".
- The run panel (`web/src/lib/runParts.ts`): a Google batch's AI row counted sheets of boxes (0 here).

Not assumptions after all: the packing (`ai_batch.prepare_batch`) packs the flagged windows with no box (`selected`
empty, `checks` from the finder); the verdicts and values live on the sheet's handwriting row, which `merge_answers`
makes when a sheet has none (the record then holds rows only for the flagged sheets); `load_run` reads a missing
`handwriting.jsonl` as none; the Handwriting To Check column is there because the value columns are in
`handwritingColumns` (ADR-068); Results shows no handwriting card (it needs `ai_unsure_zones`); the worker split of a
run with no reader beside the bubble workers is the plain one, as for any template without boxes.

## Decision

1. **Corrections only** (`handwriting_plan.corrections_only(meta)`; the web's `correctionsOnly(template)`): a template
   with a correction window set "Check with AI" (`ai_correction.ai_window`) and no handwriting or boxed-character (ICR)
   zone, so no value is ever asked of AI. Barcodes, QR codes and bubbles are read by the bubble reading as always.
2. **The Process screen** shows the choice under **Corrections** with the three rows (ADR-067's):
   - **With AI check**: "Google AI checks the corrections. Paid; files a few minutes later." (After the reading: the
     request `handwritingEngine` "template", `aiAfter` "batch"); with During the reading: "Google AI checks the
     corrections right after the reading. Paid." (`aiAfter` "off": the at-once pass of ADR-068). Without a key: greyed,
     "Needs an AI key on this computer.", the run reads as Without AI.
   - **Without AI**: "Free. The corrections are checked on this computer." (`handwritingEngine` "off").
   - **Don't read**: "As Without AI: this template has no handwriting box." (the same request).
   No note under them. The worker split asked for is the plain one (no reader beside the bubble workers). **Use
   defaults** puts back With AI check here too, and the choice list is named "Corrections" for a screen reader.
3. **The agent** (`start_run`): the key is fetched for a corrections-only template too; with it and With AI check
   (`checks_only`), the windows go to AI exactly as on a template with boxes: the Google batch after the reading (the
   finder's flagged windows, v3; then the values round for the marked sheets), or at once right after the reading
   (`checks_now`). The AI batch follows the reading (`batch_after`) for a run that read its boxes or a corrections-only
   run with AI, and the result files wait for it. `begin_ai_batch` takes a batch of a corrections-only template in
   batch mode (the packing knows the flagged windows; none: nothing is sent, the batch ends "nothing" and writes the
   files) and starts it with `windows_only`: the batch's state says `windowsOnly` from the start (the screens get it;
   at once too). The manifest says `windowsOnly` as well. The batch's own words name the windows: "Packing the
   correction windows for Google", "Sending the correction windows to Google", "Sending 353 correction windows to Google".
4. **The screens count and name the windows** of a windows-only batch, never its 0 sheets:
   - The run panel: a Google batch of windows only counts windows ("Google is checking the correction windows. Usually a
     few minutes"; done: how many corrections it found), as the at-once check does; while packing, "Packing the
     correction windows for Google" (at once: "... for AI").
   - When AI could check none of the windows (every one refused or not answered: it happened, 41 of 41; or none could be
     packed), the AI row says so under it: "AI could not check the correction windows: Correction is this computer's own
     check, and the corrected values are blank." (Without value columns, the second half is left out.) Never a quiet
     "AI check 0 · Done".
   - The Results list, its bar, the review screen's steps and the Process screen's recent list ("AI 44%") count the
     windows' requests, then their corrected values' (the second round asks the same pictures again: 353 windows, then
     394 with 41 values). "At Google · 120/353 read"; the detail "Google is checking 353 correction windows at half
     price; 0 are in." and the values' round as for a template with boxes; "Laying answers in · 200/353".
   - The done message (the toast and the Results list) is the windows' and the values' ("AI checked the correction
     window of 353 sheets the check found a mark on: 41 with a correction. ..."), never "AI read 0 sheets (0 values
     from AI)."
   A batch without `windowsOnly` (every template with a box) shows exactly what 2.6.1 shows (Verification).
5. **Fixed on the way, for a corrections-only template only**: a run whose request asked for a Google batch with
   nothing for it to send (With AI check asked but no key on the agent, or Without AI; the Process screen never sends
   it) wrote no result files in 2.6.1 (`--noFiles`, then no batch). It writes them at once now
   (`files_after_ai = ai_follows and (combined_mode or checks_only or not checks_template)`). A template with a box and
   a plain one keep 2.6.1's rule exactly (review B1): such a request still waits for a batch that never comes and
   writes no files, as it did.
6. **Nothing changes for a template with a handwriting box**, nor for one with no box and no window (plain bubbles):
   their requests, worker split, packing, AI requests, files and the screens' words and counts of their batches are
   those of 2.6.1 (Verification).
7. **The owner's template "Corrections_Only"** (WP-V's work folder `corrections_only\`, a template zip; made by
   `make_corrections_only.py` from a COPY of his live Final_Template, revision 483d2decb1f51c40, with the product's
   library): his markers, page, processing size and reference pictures; the correction window exactly as it is (11 print
   boxes, `detail`/`column`, Check with AI, its ignore areas); the three barcodes; his titles. No bubble block, no contact
   box. Its files: FILENM, FILE, Folder, Subject S Code, Paper Type, Class S No, Error, OMRStatus, Review_Notes,
   Handwriting_To_Check, Correction, Name_Corrected, Class_Corrected, Section_Corrected, Subject_Corrected,
   Parent_Name_Corrected (16 columns). For a run over his original scans, **Move the scans out when the batch is done**
   (on by default, ADR-057) would move them to Processed_files: to be turned off when they must stay where they are.

## The merge step (design only, not built: waiting for the owner's sample)

A corrections-only run's files carry Folder and FILE, the same values as his old runs' for the same scans (proved on the
three batches here). The step: for each old result file, add the new columns (Correction, the five values,
Handwriting_To_Check) to each row whose Folder + FILE match a row of the new run's file; write CSV, Excel and the `.mdb`
with the product's writers (Access made from the CSV), never over the originals. Its questions:

1. **Replace or append**: an old file from 2.3.x/2.4.0 may already have `Correction` (2.3.x: the printed-details check,
   1/0 or a list?) and `Handwriting To Check` (the contact values to check). Replace Correction with the new one? Keep
   the old Handwriting To Check and add a second column for the corrected values, or one column naming both (the old
   contact names and the new `*_Corrected`)? Under which titles (his ERP names: `Handwriting_To_Check`)?
2. **Where the new columns go**: at the end (safest for an ERP that reads by place), or after the old Correction?
3. **Sheets only in the old file** (a scan missing or moved since): leave the new columns blank, or mark them (a note,
   Correction blank = not checked)? **Sheets only in the new run** (a scan added since): ignore, or list them apart?
4. **Error sheets**: an old Error row (no answers) whose scan the new run reads: add its correction anyway? A sheet the new
   run cannot read: Correction blank (not checked), as the product writes it.
5. **Duplicates**: the same Folder + FILE twice in a file (a rescan "(1)", or two bundles with one folder name): refuse,
   or match in order? Letter case of file names (Windows: one file).
6. **Which files and their names**: per batch folder (before 11 November 2026) or the shared CSV/Excel/Access folders
   (`<batch>_<sheets>` since then); one merged file per old file, beside it with a suffix, or in a new folder? `.accdb`
   (before 23 November 2026) or `.mdb`?
7. **Review_Notes**: add the new notes (for example "Name_Corrected: Corrected by hand, not clear enough to read"), or
   leave the old notes as they are?
8. **How it is run**: a Tools action in CRATOR, or a script the task master runs per bundle; 1.27 lakh sheets in how many
   files.

## Verification

- `tests/test_corrections_only.py`: which templates are corrections only (a handwriting or ICR box, or no AI on the
  window: not); without AI the files have Correction (the check on this computer) and Handwriting To Check; a Google batch
  of a corrections-only run sends only the flagged windows (no sheet of boxes), then the values of those AI marked, and
  the files have AI's Correction, the values and the unclear naming; During the reading reads them at once; with no window
  flagged nothing is sent and the files are written. The review's fixes: the batch says `windowsOnly` from its start and
  every message it is saved with names windows ("Packing the correction windows for Google", "Sending the correction
  windows to Google", "Sending 3 correction windows to Google"; none "the sheets"); a batch of boxes keeps 2.6.1's
  messages ("Packing the sheets for Google", "Sending 4 sheets to Google") and no `windowsOnly`; flagged windows none of
  which could be packed (their scans gone): nothing sent, the files written, `windowsOnly` and 3 not sent told.
- `tests/test_corrections_only_runs.py`, through the Process run on the olympiad samples with a corrections-only copy of
  the olympiad template (the batch recorded, not sent): With AI check after the reading starts the Google batch (no
  handwriting reading, the files waiting); During the reading the at-once check; Without AI, Don't read and a run with no
  key write the files at once, with Correction and Handwriting To Check. Review B1: a template with a box (handwriting
  off) and a plain template (handwriting "template" and off), each with a Google batch asked for: as in 2.6.1, no files
  and no batch.
- `web/tests/ProcessPlain.test.ts`: the plan and the rows of a corrections-only template (each choice's request, the
  plain worker split, no key), templates with a box, plain bubbles or an ICR box as before; the run panel's windows; its
  packing words (windows only, at once, boxes as 2.6.1, also before the batch's state arrives); every window refused said
  (at once and at Google, without value columns, none packed), some checked not said, a template with a box all refused
  as in 2.6.1 (nothing said).
- `web/tests/AiBatch.test.ts`: a windows-only batch's Results line in each state, its bar (44 %), its steps, the values'
  round (365/394), its done message; a batch of boxes with the same words and counts as 2.6.1.
- 2.6.1 against wp-co on the screens: the Results list's line, bar, steps, done message and the run panel (`aiBatch.ts`,
  `runParts.ts` of 967b742, of 7530459 and of the review's fixes, bundled side by side) on 25,920 made-up batches of
  boxes (every state, 0, 1 or 2,727 sheets, no window, 0, 3 or 353 windows, values, at once, queue full, parts, stages
  early to all in, with and without a result; 630,728 outputs): the review's fixes change none of them against 7530459.
  Against 2.6.1 the Results list, bar, steps and done message are all equal; the run panel differs only in 7530459's
  own counting of windows (ADR-070 decision 4, left as it is): a batch of boxes with 0 sheets and some windows at Google
  counts windows, and an at-once batch in "sending" or "waiting" (a state the agent never gives it) shows no total.
- The Corrections_Only template on the owner's MBDL001, EBDL002, EBDL004 (7,138 sheets), read on a private agent (no
  AI), against his full template's runs (WP-V's readings proof, the same template in every part that reads the window,
  checked): the same error sheets, the straightening (record matrix) equal on every sheet, the local check and the
  finder's flag equal on every sheet, so the same flagged set (353, 262, 336), the request's window picture byte for
  byte the same on every flagged sheet, the barcodes equal, and FILE, Folder and Correction equal by FILE. The engine
  reads it with no bubble block (36, 27, 30 s at 4 workers).
- Nothing changes for his full template (2.6.1 = 967b742 against wp-co on the three batches' records, each in a process
  of its own): every request line of the Google batch byte for byte (MBDL001 3,432: 2,726 contact, 353 windows, 353
  values; EBDL002 2,491; EBDL004 3,096), the same parts with the same kinds and sizes, the manifests equal (but for which
  of two parts holds a sheet at a part's edge: the packing writes lines as its threads finish, so two packings by any
  code differ there; 2 sheets on EBDL004); the result files rewritten byte for byte (CSV), cell for cell (Excel, Access).
- The Process run itself, 2.6.1 against wp-co on private agents, 30 of EBDL002's scans, each with the request the screen
  sends: his full template with With AI check after the reading, and a plain copy of it (bubbles and barcodes only, no
  window, no box) with what the screen sends for it (Don't read): the same worker split (13 bubble workers recommended
  beside the offline reader for the full one, 18 for the plain one), the same handwriting record, the same AI batch (the
  full one's started, the plain one none), the record (`sheets.jsonl`, `handwriting.jsonl`) and the result files equal.
