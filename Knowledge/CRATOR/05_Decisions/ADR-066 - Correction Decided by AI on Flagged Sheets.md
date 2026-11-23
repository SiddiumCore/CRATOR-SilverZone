---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-23
tags: [crator, decision/adr, silverzone, printed-details, correction, ai, google-batch, privacy, cost]
---

# ADR-066: The Correction of a sheet the finder flags is decided by AI (Gemini, in the Google batch)

- Status: built and tested in source on 23 November 2026 (branch `wp-aic`, built on `int-250` = `dede340`, rebased on
  `00c6a8a` with round 3's local check, for 2.5.0).
  **SilverZone only**: the correction window is SilverZone's (ADR-064), so this is not in `Update_this.md`.
- Builds on ADR-064 (the correction window, the check in the bubble worker, the Correction column) and ADR-065 (the
  local correction check: a finder of marks and a second stage). Uses ADR-051's Google batch unchanged for the contact
  box.

## Context

ADR-065's local check reached, on the owner's clean test set (New_Input2: 8,734 aligned JPG sheets of 9 batches, never
seen by any model or prompt, labelled blind by WP-N), 73.0 % precision at 88.1 % recall (round 3, half-resolution finder,
threshold 0.60): too many sheets for the team to open for nothing. WP-AI measured Gemini on the window (23 November 2026,
the owner's approval, ₹300 cap; work folder `scratchpad\team\wp-ai`):

- **The design measured**: only the sheets the local *finder* flags (any mark of the size floor in the window, policy
  "P1", no second stage: about 15 % of sheets) go to AI, one request each, the window alone; AI answers yes or no.
- **Prompt**: developed on 265 enriched windows of the owner's earlier batches (v1 96.7 / 89.4, v2 94.7 / 94.7,
  v3 96.9 / 95.5 P / R), then FROZEN (v3, sha256 `3454dca2…`): what the window is (red labels, black print), that a blank
  form filled in by hand counts, the six kinds of correction and what is not one, an answer `{kind, correction,
  fields}`; temperature 0, minimal thinking, JPEG quality 88 of the colour window at one pixel per template unit.
- **Measured once** on 1,200 other windows of the old and first fresh sets: precision 96.0 % (CI 93.1-97.7), recall
  89.6 % (CI 85.8-92.5) on 1,100 flagged sheets; 0 of 100 unflagged sheets marked; the same verdict on 50 of 50 windows
  in two batches and in ordinary requests.
- **The clean test** (scored by the task master as pre-registered, `wt\_team\PREREG-FRESH2.md`): AI on the 1,388
  finder-flagged sheets **96.8 % precision, 91.1 % recall** (328 of 360 corrections; 11 false of 1,028 flagged sheets
  without one), 3.88 % of all sheets marked; against the local check alone 73.0 / 88.1 (4.97 % marked). The
  pre-registered rule (highest recall with precision >= 90 %) chose AI alone on the flagged sheets.
- **Alternatives measured and rejected**: the window stitched into the contact box's picture (one picture, saves 0.011
  ₹ a sheet) lost recall (87.1 against 89.6) and changed the contact readings on 75 of 300 sheets (the contact request
  repeated: 0 of 300); two pictures in one request cost the same as two requests (3,268 against 3,277 tokens).

**The owner's decision (23 November 2026)**: "Gemini now, local keeps improving": Correction = Gemini's verdict (the
frozen v3 prompt and settings, the window alone, a separate request) for the sheets the local finder flags; 0 for the
others; the local check's own answer when no AI is used for a run (Offline only, no key) or Google gives no answer for a
sheet. The contact request stays byte for byte as it was. His program uses the Google batch only: the release ships with
the batch path and its fallback for unanswered sheets.

## Decisions

1. **The finder's own verdict is recorded** (`correction.FLAG_KEY` = `printedFlag` in the record row, beside
   `printedCheck`; `CorrectionCheck.state`): `true` when the finder found a mark of the size floor in a window. It comes
   from the same pass as the check's verdict (`correction.correction_verdicts`: the detector module's own pieces in
   `marks`' order; a test holds both equal to `correction_marks.marks` under the policy and under "P1"), so it costs
   nothing. Set whenever the check ran; a run recorded before has none (nothing is sent for it).
2. **"Check with AI"** (`ai: true` on the correction window, `fields._normalize_window`: stored only when on; the drawer
   creates a new window with it and its side panel has the switch; the owner's template gets it from the migration
   script, `scratchpad\team\wp-p\migrate_owner_window.py`, which now sets it and checks it survives). A printed-details
   zone of a template made before (a legacy window) is never sent: the prompt is written for the correction window.
   Only the template's first window set to AI is sent (the owner's template has one).
3. **The request** (`src/generic/ai_correction.py`): the window cut from the scan in colour with the straightening the
   run recorded (`M`: an upside-down sheet's turn is in it, ADR-063) by `printed_check.page_crop`, JPEG quality 88; the
   frozen text and settings, byte for byte the measured request (`tests/fixtures/ai_correction_v3.json`). Model:
   `handwriting.GEMINI_MODEL` (`gemini-3.1-flash-lite`). AI copies no text of the window; the answer's `correction`
   decides (`parse`: an answer without a boolean verdict is no answer).
4. **The Google batch** (`ai_batch.prepare_batch`, `_pack_checks`): a sheet is sent when its record row has
   `printedFlag: true` and a checked verdict, it is not verified and not an error, and its scan is the one the run
   straightened (the recorded fingerprint): one request, key `s<i>c`, in **parts of their own** (`kind:
   "correction"`, up to 250 a part) after the contact box's parts, which are packed exactly as before (a test against a
   fixture made with int-250's code: every contact line byte for byte). Its answer is read with the others
   (`parse_answers`), Google's unanswered and error lines are read at once at the full price with the same request (the
   batch's own fallback, `realtime_answers`), and laid over in the same single write of `handwriting.jsonl` (and its
   checkpoint) as the contact answers (`merge_answers`), under the same locks and skip rules (a sheet verified, made an
   error or rescanned meanwhile keeps the local verdict). The verdict is kept on the sheet's handwriting row:
   `aiCorrection: {"state": "marked" | "clean", "kind": ...}` (`correction.AI_KEY`), the record's marker of who decided.
5. **The Correction column** (`correction.sheet_state` through `ai_state`; `runstore.load_run`, `overlay`, so Results,
   the finish's writer and Export alike): AI's verdict where it answered on a flagged, checked sheet; otherwise the local
   check's (`1`/`0`), blank only when the check could not run. A sheet the finder did not flag keeps `0`: the local
   check counts only marks the finder found (a test holds "marked implies flagged"). `correctionBy: "ai"` on the sheet
   says AI decided (Results may show it later; the list's note `pr_marked` follows the verdict now). The answer columns,
   barcodes and contact values are not touched.
6. **Counted apart** (`agent/ai_batches.py`): the batch's `checks` (packed) and `checksNotSent`; `stages.checks`
   (total, sent, read by Google, in); the result's `checks`, `checksMarked`, `checksNow`, `checksFailed`,
   `checksSkipped`; the sheets' own counts and stages are the contact box's as before. The cost (`result.costUsd`)
   holds the windows' tokens. The run's summary records `correctionChecks` and `correctionMarked`. The Results and
   Process strip (`lib/aiBatch.ts`) say "AI checked the correction window of n sheets the check found a mark on: m with
   a correction" and the windows read so far while Google reads.
7. **What does not use AI**: a run read with **Offline only**, **Off**, without an AI key, or whose boxes set to AI are
   read at once instead of in a Google batch (the unsure pass, "As set in the template" with AI read now): the local
   check decides, as in ADR-064/065. The at-once paths are a next step (the owner's program uses the Google batch only).
8. **Privacy**: for every sheet the finder flags (about 15 in 100 on the owner's batches) the picture of the printed
   details window goes to Google (Gemini API, under Google's terms), with the printed school, the student's and parent's
   names, class, section, serial, subject and codes on it. Before, only the handwritten contact box was sent. The Guide
   says so (Settings, What is sent; the correction window; the Google batch), and the drawer's switch says it under its
   name. Nothing of the window is read into the files; the answer holds no text of it.

## Cost and upload (measured, WP-AI, `gemini-3.1-flash-lite`, Google's price of 9 November 2026, ₹93.98 / $)

- A window request: 1,738 input tokens (1,098 the picture: Gemini 3 charges a fixed number of tokens per image whatever
  its size, the default "high" media resolution) and 27.6 output tokens: **₹0.0224 a sheet sent in a Google batch**
  (₹0.0448 at once); the contact request beside it, unchanged, ₹0.0235.
- 15 lakh sheets, 15 % flagged (2.25 lakh sent): **about ₹5,000** in Google batches (about ₹10,100 read at once).
- Upload: the window JPEG about 62 KB (about 89 KB as a request line): about 14 GB of pictures for 2.25 lakh sheets.
  On 23 November 2026 106 MB went up in 24 s; Google answered every test batch 104-230 s after it was created.
- Not taken: `mediaResolution` MEDIUM (516 image tokens) or LOW (270) would cut the picture's cost by half or more;
  their accuracy was not measured.

## Verification

- `tests/test_ai_correction.py` (29): the request is the measured one byte for byte; answers with and without a
  verdict; only a window set to AI, never a legacy one; which sheets are sent; one finder pass equal to `marks` under
  both policies on six windows (and marked implies flagged); the Correction column's rules (9 cases); packing: only
  flagged, checked, unverified, readable sheets, parts of their own, the bodies found again for a reading at once; the
  contact lines byte for byte int-250's (fixture `ai_correction_contact_lines.json`, made with dede340's code); an
  upside-down sheet's window cut upright; a template without the switch, a run recorded before and a template without a
  window send nothing more; a rescanned sheet is not sent; answers laid over in one write with the contact answers
  (idempotent), the files' Correction, `correctionBy` in `load_run` and the streaming writer alike; a sheet verified
  meanwhile keeps the local verdict; a run without AI keeps it; through the agent with a stand-in Google: the whole way
  (a window Google dropped read at once, counts, cost, files, record); no answer even then keeps the local verdict; a
  batch stopped with its correction parts half in (one window part merged, two at Google) goes on at the next start with
  nothing sent or paid twice.
- `tests/test_correction_window.py`: the check's state carries `printedFlag`; the one entry point now goes through
  `correction_verdicts`, equal to `correction_marks` and to `marks` under "P1".
- Web: `CorrectionWindow.test.tsx` (the switch, what it says, on and off), `AiBatch.test.ts` (the windows counted
  apart, the waiting line); 9 + 139 web tests, `tsc`, the Guide check (16 chapters, 656 ids).
- The real end-to-end and the full suite: see Integration below.

## Integration

- **Real end-to-end** (23 November 2026, the owner's approval; WP-AI's `e2e.py`): 100 sheets of New_Input2's EBDL006 (its
  6 upside-down sheets, 64 sheets of the finder's list, 36 others) processed by a private agent of `wp-aic` (port 5931,
  AI blocked, Offline only), then the run's Google batch through the product's own machinery (`create_app()`'s
  `AiBatches`: the packing worker, upload, Google, download, merge, the result files), in a process that held the real
  key in memory only (the packing worker never has it). The record's finder verdict matched the finder's list exactly
  (64 = 64). Two parts (100 contact requests, 64 windows), every answer in about 150 s, nothing read at once. **The
  Correction of the 64 flagged sheets is AI's verdict on all 64 and equals WP-AI's frozen blind answers of the clean test
  on all 64** (12 marked); the 36 others `0`; the 3 flagged upside-down sheets' windows cut upright (their verdicts equal
  too). Cost ₹3.77 (265,132 tokens in, 9,291 out; the windows about 111,000 of the input).
- **Before against after on the same 100 sheets**: the first attempt of the batch step ran, by a path mistake in the test
  script, `int-250`'s code (the packing found no window to send): with the same record and real AI, its contact values
  and flags are identical to this branch's on 100 of 100 sheets and every cell of the CSV is the same but `Correction`,
  which differs on 6 sheets (the local check's 1 and AI's 0 on 4, 0 and 1 on 2). Its cost (₹2.34) is in the same cap.
- **The full suite** on the rebased branch (4 shards, dummy key, dead proxy): 12,891 tests, 12,851 passed, 29 skipped,
  2 xfailed, 9 failed: the 8 updater redirect tests that fail under a dead proxy (pass alone without it) and
  `test_upside_down::test_a_copy_made_again_while_the_folder_is_read_is_never_seen_broken`, a timing test under the
  4-shard load (its file passes alone, 19 of 19). Web 9 + 139, `tsc`, the Guide check clean. A headless check on a
  private agent (Edge, port 5932, AI blocked): the drawer shows **Check with AI** on for the migrated template and it
  switches; the Results strip of the end-to-end run says *AI checked the correction window of 64 sheets the check found a
  mark on: 12 with a correction.*

## Known limit: the finder that sends sheets to AI changed after the clean test

The clean test sent the sheets the round-2 finder (v6, `wp-q` 5e47a60) flags; 2.5.0 ships round 3's half-resolution
finder (ADR-065, `wp-q` 31ac6d8), and the sheets sent follow it. Measured by WP-K with frozen copies of both finders
(policy "P1", each window cut as `correction.py` cuts it with the runs' own matrices; the evidence, with the sheets'
names, stays in WP-K's work folder): on New_Input2 the round-3 finder flags 1,530 of the 8,734 aligned sheets against
v6's 1,388 (1,069 by both): **about 10 % more sheets sent**. Of the 360 sheets labelled with a correction it flags 356
(v6: 360), so **at most 4 of 360 corrections cannot reach AI** (at most 1.1 points of the measured 91.1 % recall). The 39
of its extra flags that fell in the labelled random sample are all sheets without a correction. On the labelled
corrections of the old three batches it flags 278 of 280 (v6: 280); of the first fresh set 215 of 217 (v6: 215; each
finder flags one the other misses). Accepted for 2.5.0 (23 November 2026).

## Next steps

- **AI at once** (the unsure pass and "As set in the template" with AI read now): the same request for the flagged
  sheets, one shared post-step (`ai_correction`, `realtime_answers`, `merge_answers`) before the files are written.
- **Results**: show "checked by AI" on a sheet (`correctionBy`; the Results index does not carry it yet).
- **Cheaper picture**: measure `mediaResolution` MEDIUM / LOW and a shorter prompt on the frozen test windows.
- **The local check keeps improving** (ADR-065): when its precision reaches AI's, the owner may drop AI here.
- The finder that sends sheets is round 3's since the swap (see the known limit above); a finder that misses fewer
  corrections than v6 did would win those sheets back.

## For the main CRATOR

Nothing to port: the correction window and its check are SilverZone's (ADR-064, ADR-065). If the generic CRATOR ever
gets a window, the pattern (a local finder flags, AI decides the flagged ones in the batch, parts of their own, the
verdict on the handwriting row) carries over, the prompt does not (it describes the owner's sheet).
