---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-29
tags: [crator, decision/adr, silverzone, printed-details, correction, ai, google-batch, result-files, template, privacy, cost]
---

# ADR-068: The corrected values of five printed details, read by AI on the sheets it marks

- Status: built and tested in source on 29 November 2026 (branch `wp-v` from `launch` 95c18cd = 2.5.1; work package
  WP-V); the values prompt replaced by round 2 (frozen 919e2c66) the same day, after its held-out check. **SilverZone
  only**: the correction window and its AI are SilverZone's (ADR-064, ADR-066), so this is not in `Update_this.md`.
- Builds on ADR-064 (the correction window), ADR-065 (the local check and its finder), ADR-066 (AI's verdict on the
  sheets the finder flags), ADR-067 (the Process tab, its one clock and run panel).
- Supersedes, for corrected details only, ADR-055/064's rule "nothing of the printed details is read with AI": the owner
  lifted it on 29 November 2026 for the corrected value of five details.

## Context

The owner, 29 November 2026, after his ERP programmer: "The printed columns above, should also show what was fixed,
therefore now we can simply send the upper part to the AI ... our results will be much more authentic and less false
positives ... new columns will be there, if there is any corrected value, for every printed value except school name
and barcodes. This means name, class, section, subject, printed parent's name, if there is."

His answers the same morning: the column holds the WHOLE corrected value (the detail as it should read after the fix:
printed `TAVISH MORVETH` with `OLVEN` written over `MORVETH` gives `TAVISH OLVEN`; class 7 changed to 8 gives `8`; a
blank filled in gives what is written); five columns right after `Correction`, blank when nothing was corrected:
`Name_Corrected`,
`Class_Corrected`, `Section_Corrected`, `Subject_Corrected`, `Parent_Name_Corrected` (the parent's name and its second
line, one column); a correction of the serial number, paper type, school name or a printed code: `Correction` 1 and no
value; a correction AI cannot read: `Correction` 1, the column blank, the column named in `Handwriting To Check`.
`Correction` stays 1/0 as in 2.5.1. Both AI timings give values. The window stays a request of its own; the contact
request and readings unchanged.

## Decisions

1. **Which sheets go to AI: unchanged** (the finder's any-mark flag, ADR-066). Measured on the DEV sets (OLD and FRESH1,
   12,844 aligned sheets, 486 labelled corrections; the shipped finder, the owner's template), recall of the labelled
   corrections against the share of sheets sent:

   | gate | sheets sent | corrections reaching AI | per 15 lakh: windows / Rs (batch, v3 price) / GB |
   |---|---|---|---|
   | every sheet | 100 % | 486 / 486 | 15,00,000 / 33,600 / 136 |
   | finder at cell 0.3 | 23.0 % | 482 | 3,44,869 / 7,725 / 31 |
   | **today (P1)** | **15.1 %** | **482 (99.2 %)** | **2,26,799 / 5,080 / 20.5** |
   | P1 + second stage >= 0.02 | 11.5 % | 482 | 1,72,143 / 3,856 / 15.6 |

   No looser setting finds any of the 4 corrections today's gate misses (a code extended by hand, a name rewritten in
   neat block capitals the finder takes for print, a section letter on the printed dash, a faint pencil loop); sending
   every sheet wins them at 6.6 times the money and upload, with an unmeasured false-mark risk on the 85 % clean sheets.
   "P1 + second stage >= 0.02" saves a quarter but these labels trained the second stage (in-sample); it is scored on
   the held-out set from the same answers, as information only.
2. **Option B (task master, 29 November 2026): the verdict's request stays the measured v3 byte for byte**; a separate
   **values request** goes only to the sheets whose v3 verdict is "marked". A single request (v3's definition with the
   values asked in it) was measured first on the DEV windows: recall as v3's (91.6 against 91.3 % on 750 windows) but 15
   false marks of 300 sampled negatives against v3's 3 (natural precision 90.8 against 99.4 %), and blank forms filled in
   by hand answered "no correction" by one draft: rejected.
3. **The values request** (`ai_correction.VALUES_PROMPT`, `values_generation_config`, frozen as values round 2,
   sha256 `919e2c66ab9b...`, `tests/fixtures/ai_correction_values.json`, replacing the first frozen values-v2
   `f4efaa3e07f6...`): made from the packed v3 request (`values_request_from`: the very same picture, never cut or
   encoded again), the values text, temperature 0, minimal thinking, at most 400 tokens out, an answer object with all
   five details (every detail answered, so none is passed over: a list let blank forms come back empty), each
   `{printed, written, corrected, value, clear}` in that order (`VALUE_ANSWER_KEYS`): the detail's print, then the
   handwriting that belongs to it and where it goes, then the verdict and the whole value. The text tells print (one
   machine typeface) from handwriting (neat capitals too), and sets the whole value: the printed value with the
   handwritten change in place (struck parts never kept, printed words not replaced kept), capitals, single spaces,
   written spelling kept; a code copied beside a detail, the serial number and other details' handwriting correct none
   of the five; a circle or a strike with nothing written: clear false and no value. Its examples use invented names.
   Measured: 2,441 tokens in, about 235 out: Rs 0.0453 a request in a Google batch, Rs 0.0906 at once (values-v2: 1,813
   and 204, Rs 0.0357).
4. **Parse** (`parse_values`): an answer that does not say for every detail whether it was corrected is no answer (the
   batch reads it again at once, then the columns stay blank); a corrected detail without a value, not clear, or over
   120 characters is unclear; values in capitals with spaces collapsed, a "PARENT:" AI copied dropped. Each detail's
   `printed` and `written` are AI's working, never taken: an answer without them (a values request of the build
   before, answered after the update) reads the same, and so does one where they hold anything else. The v3 verdict's
   `fields` (the details it says the correction concerns) are now kept on the row.
5. **Laid over** (`ai_correction.lay_values`, through `ai_batch.merge_answers`, the same locks and skip rules) on the
   sheet's handwriting row beside the verdict: `aiCorrection = {state, kind, fields, values: {detail: value}, unclear:
   [detail], unclearByVerdict, valuesRead}`; only on a row whose verdict is "marked" (the values never make a
   Correction). **Safeguard** (measured, section Measured): a detail the verdict's `fields` names that the values request
   gives nothing for is unclear too.
6. **Shown** (`correction.show_values`, the one rule for `runstore.load_run` and `overlay.overlay_base`, so Results, the
   finish's writer and every file): only where AI's verdict made the Correction 1, each detail's value into its column
   (`correction.value_columns`: the AI window's boxes' `detail` -> `column`); an unclear detail adds the issue
   `cr_unclear` ("Corrected by hand, not clear enough to read") to its column, so `Handwriting To Check` names it (its
   format: the files' column names, comma and space), Excel colours it, the sheet is Needs review, Results has the
   filter **Corrected value unclear**. The value columns are in `handwritingColumns`. Anywhere else the columns stay
   blank. Reviewer edits and Verify act on them as on any value.
7. **The template** (`fields._normalize_window`, generic, optional): a print box may carry `detail` (name, class,
   section, subject, parent: the values request's own words) and `column`; both or neither; one column per detail,
   several boxes for one detail share its column (a detail on two lines); the column's name follows the result-title
   rules (Access). `zone_columns(window)` gives the columns, so they are template columns everywhere (record rows,
   Results, Column order, titles, left out, Access). A value column must be its own (WP-REL's review of 2.6.0): one that
   another zone, field or group of the template writes is refused (`fields._refuse_value_columns_taken`, counted before
   the saved order `columns` merges names; the drawer says it under the box): a Parent's name box given the contact
   box's `Parent's_Name_Handwritten` had saved, and AI's value then replaced that reading on every marked sheet, nothing
   flagged. The older gap of two ordinary zones (or a zone and a block) writing one name, which a saved `columns` list
   merges into one column without a word, is not closed: closing it would refuse templates that load today (none of the
   seven templates at hand, the built-in ones and the owner's, has one). The drawer's panel
   (`CorrectionWindowPanel.tsx`): **Corrected value** per box and the column's name, its problems said under the box; a
   new column goes right after `Correction` in the template's column order (`withColumnsAfterCorrection`).
8. **After the reading (Google batch)**: when the verdicts of a part of windows are in and laid over, the marked sheets'
   values requests are made from that part's packed lines (`ai_batch.pack_values`), in parts of their own (`kind`
   "correction-values") added to the manifest and the state (`AiBatches._values_round`; a part's request file is kept
   until then; a stop between the two rounds goes on at the next start, nothing sent twice). The second round is sent,
   checked and merged as any part; the batch, the run panel's AI row and the one clock end, and the files are written,
   only when its answers are in. The run panel says "Google is reading the corrected values (a second round for the
   sheets AI marked)"; the strip counts the values apart. Extra upload: the values requests carry the window again (the
   product uploads each part as one file with its pictures inside; there is no uploaded picture to reuse): about 88 KB a
   marked sheet, about 5 GB per 15 lakh sheets at 3.9 % marked.
9. **During the reading (at once)**: a run that reads its boxes with AI during the reading and has a window set to AI
   now has its windows checked with AI after the reading (before, the local check decided: ADR-066's known gap). The
   agent runs the finish with `--noFiles` and starts the batch machinery in mode "now" (`AiBatches.start(mode="now")`):
   only the windows are packed (`--hwEngine ai-batch-checks`), every part goes straight to the at-once read that exists
   for what Google does not answer (`realtime_answers`, full price, saved one by one, resumed after a stop), then the
   values of the marked sheets the same way, then the files. The run panel's row is **AI check**, the title **Checking
   with AI**. Settings: "Files when the reading ends and AI has checked the corrections."
10. **A With-AI sheet Google gives no answer for** (WP-V's choice, as asked; consistent with the contact box, whose
    offline reading stands and only its own unclear values are named): `Correction` is the local check's, the five
    columns blank, nothing named; the strip counts them. **A values request with no answer at all** (Google failed it
    and the at-once read too, or the batch was cancelled between its two rounds; WP-REL's review of 2.6.0): the verdict
    stands (Correction 1), the columns blank, and the details the verdict's `fields` named among the five are named in
    Handwriting To Check, as the safeguard of decision 5 names them (`ai_correction.VALUES_NOT_READ`, laid at the
    batch's end by `ai_batch.name_values_not_read` through `merge_answers`; `valuesRead` false; never over values that
    were read; the run's record counts them, `correctionValuesNotRead`).
11. **Without AI** (Without AI, Don't read, no key): the local check's Correction, the five columns blank (the Process
    note "Corrections are checked without AI." still says so).
12. **Reading a batch's handwriting again keeps AI's verdict and values** (`handwriting.carried_values`). 2.5.1 dropped
    them: (a) Results' read the handwriting again (every sheet, with either reader) and (b) Retry/Continue of a sheet
    whose earlier handwriting row had failed but held AI's verdict: the sheet's Correction then fell back silently to
    the local check's. Read with AI (the unclear pass) kept them (it copies the rows whole).
13. **Old batches**: their template snapshot has no value columns (2.5.1 compiled the template without them), so Save
    result files rewrites their 70 columns as before; nothing errors.
14. **2.5.1 (the office PCs)**, checked with 2.5.1's own code on the migrated template: it **loads** it (its
    `_normalize_window` rebuilds each print box from name and rect), its check's window is identical, its files have 70
    columns and its Correction is v3's: nothing is misread. But 2.5.1 stores what it compiles: an import or a save there
    strips `detail` and `column` (the five names stay, inert, in `columns`). Update the office PCs before importing the
    template. A batch packed by 2.5.1 and merged after the update has no values (the manifest has no `valueColumns`).
15. **The owner's template** (`mbdl0012332`) is migrated by the task master with `migrate_owner_values.py` (WP-V's work
    folder; dry run by default; `--apply` backs up with `library.backup` and saves over the revision read; a second run
    says "already migrated" and writes nothing): Student's name, Class, Section, Subject, Parent's name and its second
    line get `detail` and `column`; `columns` gets the five; `resultLayout` 70 -> 75 entries, the five right after
    Correction. It refuses any other shape.

## Known limits

- **Going back to 2.5.1 while a batch of this version is open** (from 2.5.1's code, not run): 2.5.1 finishes the batch
  with what it knows. Its verdicts are laid as 2.5.1 lays them; a part of values requests is taken for a part of
  contact boxes, with no value it asks for, so nothing is laid from it (the contact boxes lose nothing, the corrected
  values are lost), and one Google has not answered is read at once at the full price for nothing; its files have the
  70 columns. Let a batch finish before going back to 2.5.1, or read it again after the update.
- **Reading a batch's handwriting again** carries AI's verdict and values over without a fingerprint of the scan, as
  before (decision 12).

## Measured

- **The first values request (values-v2) on the DEV windows v3 marked** (413 sheets labelled by WP-L2 and Codex, 584
  corrected details, 521 read clearly by the labellers; the batch; Rs 15.92 in all for the values prompt): of the 382
  values shown that a
  clear label can judge, **346 exact (90.6 %), 363 right after normalising** (capitals, no spaces, dots, commas, hyphens
  or slashes: 95.0 %). As the product lays them (the safeguard of decision 5): of the 521 clearly labelled corrections,
  **363 get their value right in the files (69.7 %), 19 a wrong one (3.6 %), 128 are blank and named in Handwriting To
  Check (24.6 %), 9 are lost silently (1.7 %)**; 32 details are named that the label says were not corrected. Without
  the safeguard 143 labelled corrections were lost silently. On 148 of the 413 sheets the values request found none of
  the five corrected (the label agrees on 119): the correction is elsewhere. The disagreements, by id and field, are
  listed for the task master (`values_disagreements_dev.csv` in WP-V's work folder); labels are not all right (Codex's
  blind re-read agreed on 45 of 51).
- **Cost per 15 lakh sheets** (Google batch): the windows as before, about Rs 5,080 (2,26,799 windows at Rs 0.0224);
  the values of the sheets AI marks (3.9 % on the clean test: about 58,000) at Rs 0.0453: about Rs 2,630 more
  (values-v2: Rs 0.0357, about Rs 2,100). At once: twice that.
- **The first held-out run** (values-v2 on the 339 FRESH2 sheets v3 marked; scored by the task master after a blind
  Codex adjudication): of 526 sure corrections, right 70.3 %, wrong 22 (4.2 %), blank and named 21.7 %, lost 17
  (3.2 %); 19 values on details that were not corrected; 37 sheets with a wrong or false value. The kinds of error: not
  the whole value (only the handwritten part), a struck part kept, letters slipped, the serial number as the section, a
  class where it was not corrected, the parent's printed name given as corrected, the subject word alone, corrections
  missed.
- **Round 2 of the values prompt** (owner, 29 November 2026: the same model, better prompts only, tested on the sheets
  that fail and a regression sample; every Correction-1 sheet still goes to his team, the values are a help): a new
  values prompt, frozen as sha256 919e2c66 (WP-V's `FROZEN_VALUES_R2.json`; now the product's, decision 3). It tells
  print from handwriting (a blank form's neat capitals were read as print) and
  answers each detail's print, then its handwriting and where it goes, then the value. On 215 DEV sheets (the
  disagreement lists and 60 the first prompt gets right): of 317 sure corrections, right 159 -> 244 (77.0 %), wrong
  19 -> 17, blank and named 128 -> 48, lost 11 -> 8; values where nothing was corrected 21 -> 9; the 60 regression
  sheets: no wrong or false value. Rs 0.0453 a sheet in a batch. A value only for the details v3 names (a what-if) was
  measured and not taken (10 right values fewer for 3 false fewer); the safeguard stays (without it 47 more labelled
  corrections would be lost silently).
- **Round 2 on held-out sheets** (97 FRESH2 sheets: the 37 the first held-out run got wrong and 60 other v3-marked
  ones; scored by the task master after a blind Codex adjudication of every new disagreement): of 146 sure
  corrections, right 94 -> 114 (64.4 -> 78.1 %), wrong 22 -> 12, blank and named 28 -> 17, lost 1 -> 2; values on
  details that were not corrected 19 -> 5; sheets with a wrong or false value 37 -> 17; of the 60 other sheets, one
  became wrong. Accepted. Every sheet with Correction 1 still goes to the owner's team: the values are a help, not
  final data (owner, 29 November 2026).
- **Next candidate** for the values prompt: one sentence that print may be bold or regular. Two DEV sheets (F0374,
  F0455) had the parent's printed name, set in a lighter type than the bold details, taken for handwriting and given
  as a corrected value. Not tested yet; the frozen prompt is unchanged.

## Verification

- **The product's values request is the held-out run's**: for each of the 97 sheets of round 2's held-out run, the
  request the product makes (`values_request_from` on the packed verdict request, written as `ai_batch.pack_values`
  writes it) is byte for byte the request that run sent to Google; the product's sha of the request is 919e2c66.
- `tests/test_ai_correction_values.py` (45): the box properties and their refusals (a value column another box writes,
  with and without a saved column order, refused by the template and by the agent's save); the verdict's request byte
  for byte (v3 fixture) and the values request byte for byte (values fixture, values round 2: sha256 919e2c66, the
  answer's keys in their order) with the verdict's very picture; the answers (whole values, capitals, unclear, a part of
  an answer is no answer, cut answers; `printed` and `written` never taken, an answer without them read the same; eleven
  bad or partial answers: cut JSON with and without the output limit, empty, words, no candidates, a blocked answer,
  null, a detail that is not an object, a true/false given as a word, a detail missing, a part of an answer); the values
  shown only where AI's verdict made Correction 1 (six cases: values, the correction elsewhere, values not read, AI's 0,
  never sent, no AI), in load_run and the streaming writer alike, the CSV's columns, Correction and Handwriting To
  Check; a reviewer's edit; packing from the packed verdicts, once, only marked sheets; the contact lines byte for byte
  int-250's with value columns in the template; values laid only beside a marked verdict, kept when the verdict is laid
  again; the safeguard, and the no-answer marker never over values read; through the agent with a stand-in Google: the
  second round (three Google batches, the files only after it), no answer for the values (verdicts stand, the verdict's
  details named), a cancel between the two rounds (no values request sent, the verdict's details named), the at-once
  mode (no Google batch, verdicts then values at once), a stop between the two rounds (resumed, nothing twice); reading
  the handwriting again keeps AI's verdict (both cases of decision 12).
- `tests/test_ai_correction.py` follows the verdict's kept `fields`.
- Web: `CorrectionWindow.test.tsx` (the panel, the columns, the problems, a value column another box or block
  writes, the layout insert), `AiBatch.test.ts` (the
  second round's words, the at-once batch), `ProcessPlain.test.ts` (the run panel's second round and AI check, the
  Process note); 9 + 155 web tests, `tsc`.
- **Readings against 2.5.1** (WP-V's work folder, `rp_*`): the owner's three old batches (MBDL001, EBDL002, EBDL004)
  read by 2.5.1 (launch 95c18cd) with his template as it is and by this change with it migrated, AI off: the 70
  columns of 2.5.1 equal cell for cell in CSV, Excel and Access, the five new columns blank, the handwriting rows and
  the bubble record equal; each version's CSV, Excel and Access equal.
- **The files with values**: AI's verdicts and values laid on six flagged sheets of a copy of the EBDL002 run (three
  values with letters other than English), written by the product's writer: CSV = Excel = Access cell for cell, every
  sheet's values, Correction 1 and Handwriting To Check as laid.
- **2.5.1 with a migrated template**: 2.5.1's code loads it (its boxes keep only name and rect; the five names stay in
  `columns`, unused) and reads with it (its files keep 70 columns, the window the same); a template imported into
  2.5.1 loses the two box properties.

## For the main CRATOR

Nothing to port: the correction window and its AI are SilverZone's. The generic pieces (a second round of requests in a
Google batch, built from packed lines; the at-once mode of the batch machinery; keeping AI's own record on a re-read)
would carry over if the generic CRATOR ever gets a window.
