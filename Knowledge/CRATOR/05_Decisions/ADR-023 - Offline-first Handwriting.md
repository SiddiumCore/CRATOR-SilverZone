---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-05
tags: [crator, decision/adr, handwriting, ui]
---

# ADR-023 — Offline-first handwriting, AI optional

- Status: accepted
- Date: 2026-10-05
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261005-04)

## Context

The owner found the Process screen's "Read handwriting" slider confusing and
asked for: offline reading as the default, applied only when the template
supports it; a clear choice between offline and AI; and "Gemini" removed from
the UI ("AI" instead), with the Gemini models and set-up steps shown only once a
user configures a key ("till then local it is"). Each template zone carried its
own engine (`"gemini"` or `"local"`), so a template set to AI silently made AI
the path for every run.

## Decision

- **One choice per run, never a template edit:** Process screen **Handwriting:
  Offline | AI | Off**, shown only for templates with handwriting boxes; Offline
  is the default; AI is offered only when a key exists. `POST /session/{id}/run`
  takes `handwritingEngine` (`local` / `ai` / `off`); the worker gets
  `main.py --handwritingOnly --hwEngine template|local|gemini`.
- **Mapping** in `src/generic/handwriting_plan.py` (standard library only):
  `local` reads offline zones and AI zones that hold one value (as text); AI zones
  that hold several values in one box (the Silverzone contact band) cannot be
  split offline and are skipped, and the screen says so before and after the run;
  `gemini` reads every zone with AI (an offline zone becomes one image covering its
  value boxes, its text kinds become hints); `template` is each zone's own engine
  (old runs, and API callers that do not send the choice).
- **Recorded:** `run.json` gains `handwriting: {choice, offline, ai, skipped}`.
  A reading started from Results follows it: AI only after an AI run or when
  chosen explicitly (`engine`), offline after an Offline or Off run, template
  engines for runs made before this change. Nothing falls back to AI on its own.
  A reader chosen in Results becomes the batch's reader only if it read at least
  one sheet; values only AI read are carried into later offline readings, so
  switching readers never loses paid values.
- **Results:** a line names boxes only AI can read, with **Read with AI**
  (confirmation with the box, sheet and request counts) or a **Set up AI in
  Settings** link; the ⋯ menu has **Read handwriting again offline…** / **with
  AI…**.
- **Editors:** the designer and the drawer offer "Offline (on this computer)" /
  "AI (most accurate)"; AI is unavailable ("Set up AI in Settings first.") until a
  key exists; new zones start on Offline.
- **Test on samples** follows the Process choice (Offline when nothing is sent);
  with AI, one request per sample sheet, said before Run test, and the answers
  are reused while calibrating (cache keyed on the sheet file, its alignment and
  the zones before the calibration offset).
- **Wording:** "Gemini" appears only in Settings → **AI handwriting (optional)**
  once a key exists (provider and model, requests at once, how to change or remove
  the key) and in the guide's **Set up AI (optional)** section. Internal names
  (`gemini_config.json`, `engine: "gemini"`) are unchanged.
- **Same round, same screen:** **Processing performance** Balanced (the
  recommended worker count, default) / Maximum / Custom (the stepper appears only
  for Custom); stored counts migrate (equal to the recommendation → Balanced,
  else Custom). Template facts as chips, a live **Ready** checklist, arrows on
  **Recent results**, and an optional **New dated folder for each run**
  (`<results folder>/<scans folder> YYYY-MM-DD HH.MM`, created atomically, " (2)"
  in the same minute; offered only when the agent lists the feature in
  `/system/paths` `features`).

## Alternatives considered

- **Keep the per-zone engine as the only switch:** that is the confusion the owner
  reported, and it needs a template edit to change a run.
- **Fall back to AI when offline cannot read a zone:** a silent paid call; rejected.
- **Carry the old "Read handwriting" setting over:** the owner asked for Offline
  by default; templates that need AI (Silverzone contact band) need AI picked once.

## Consequences and risks

- An Offline run leaves boxes that hold several values blank, and says so.
- The owner's Silverzone set-up needs AI chosen once on the Process screen.
- A stored "AI" choice without a key shows and runs as Offline and returns when a
  key is added again (the daily key-file rotation does not wipe it).
- Test on samples with AI costs up to 12 requests per test (reused afterwards).

## Invariants

- No AI request without an explicit AI choice and a key.
- The template is never edited by the run choice.

## Validation

`tests/test_handwriting_choice.py` (45, AI mocked), `tests/test_results_round3.py`,
`tests/test_recent_logs.py`; packaged self-test `check_handwriting_plan` (both
executables). Full suite 5 October 2026: 780 collected, 777 passed, 3 skipped.

## Related code and notes

`src/generic/handwriting_plan.py`, `src/generic/run_folders.py`,
`src/generic/handwriting.py`, `src/generic/review.py`, `agent/api.py`,
`agent/app.py`, `main.py`, `web/src/pages/ProcessPage.tsx`,
`web/src/pages/ResultsPage.tsx`, `web/src/pages/SettingsPage.tsx`,
`web/src/lib/handwriting.ts`, guide chapters 02, 03, 06, 10, 12.

## Amendment (6 October 2026, owner review round 5): each box's own engine wins

The owner found that a box set to Offline in the template was read with AI
when "AI" was chosen on the Process screen. The per-box engine is now the
default truth and the run choice never overrides it:

- **As set in the template** (`template`, the new default): boxes set to
  Offline are read offline, boxes set to AI with AI. Without a key the run
  never fails: AI boxes with one value are read offline, boxes with several
  values stay blank, and the finished panel says so (run record: no-key flag).
- **Offline only** (`local`): no AI in this run (one-value AI boxes offline,
  several-value boxes blank). **Off**: none.
- When the template has no box set to AI, only one reading option plus Off is
  shown.
- The former all-AI mode is removed; `ai`/`gemini` from older callers normalise
  to `template`. Worker engines are `template | local` (`--hwEngine`).
- Results "Read with AI" and ⋯ "Read the boxes set to AI with AI…" use
  `template` (Offline boxes re-read offline: same free reader); "Read
  handwriting again offline…" stays all offline; no silent AI fallback. Test on
  samples follows the choice.
- The UI preference migrates stored `ai`/`local` to `template` once
  (`handwritingRules: 5` marker); the agent advertises `handwritingTemplate`.
- Tests: `tests/test_handwriting_choice.py` covers every combination of
  choice × key × box kind, old clients, Results and Test on samples, and the
  owner's case (an Offline box is never sent to AI, the worker does not even
  get the key).

## Amendment (6 October 2026, owner review round 7): AI requests at once

- The owner's AI key allows 10,000 requests a minute; he set CRATOR's ceiling
  at 7,000. "AI requests at once" is 1 to 268 (was 1 to 16): at 2.3 s an answer
  (median of the owner-approved 50-sheet test) 268 at once is about 7,000 a
  minute. Settings shows what the chosen number means per minute.
- `src/utils/ai_rate.py` (mirrored in `web/src/lib/aiRate.ts`; a test keeps the
  numbers equal): `clamp_at_once` for every entry point, and `wait_for_slot`, a
  sliding one-minute limiter of 7,000 passed by every attempt (retries
  included) of both Gemini senders. It is per reading process: a run and a
  Results "Read with AI" at the same time are not added together (the UI says
  "each reading").
- Alignment runs on at most `ALIGN_THREADS` (24) threads in both readers, so a
  sheet waiting for an answer holds only its crops (at 268 a page and a
  template copy per waiting sheet would have held gigabytes).
- One request per sheet, unchanged: it carries every AI box of the sheet as
  separate images; one box with several values (each with a hint) is one image.

## Amendment (7 October 2026): a sheet's AI boxes in one picture

- Gemini charges about the same tokens per picture whatever its size (about
  1,120), so three small boxes cost three times one. Two or more AI boxes of a
  sheet are now stacked into one picture, each under a grey "ZONE n" band, and
  the prompt names the zones "ZONE n" (`_JOINED_PROMPT`). One box is sent
  exactly as before.
- A new picture starts only when the next box would make it taller than
  1,400 px or larger than 1 MP, so no box is shrunk more than when sent alone.
- Owner-approved paid test on the 50 hand-labelled EBSR sheets (Mobile, Class,
  Date): 1,355 input tokens a sheet instead of about 3,700, $0.00042 a sheet
  instead of $0.00094, median answer 1.81 s instead of 2.30 s; right 137 of 139
  (separate pictures 134), wrong and not flagged 2 (separate 5). Tests:
  `tests/test_ai_picture.py`.

## Amendment (8 October 2026): read only the unsure boxes with AI, on request

- The offline reader marks values it is unsure of ("Handwriting unclear") and, as a hint,
  writing that is possibly crossed out or overwritten (`hw_crossed`, "Possibly crossed out or
  overwritten"). Measured on 8,400 real Silverzone lines: 92 % of crossed-out lines were
  already flagged unclear, so the hint adds no new flags; it only names the likely reason
  (right about half the time), which is why the wording says "possibly".
- Results shows "N handwriting boxes on M sheets are unsure or crossed out." with **Read with
  AI**. Without a key, a dialog asks for the Gemini key (stored with the same secure setting as
  Settings); then a confirmation states the paid request count (one per sheet with unsure
  boxes). Only then `POST /runs/handwriting` with engine `ai-unsure` runs (worker
  `--hwEngine ai-unsure`). It is never automatic, never a fallback or retry, never a run choice,
  and never changes the batch's reader.
- Each request carries that sheet's handwriting boxes; only the flagged, uncorrected values are
  replaced, and only where AI returned text (an empty answer keeps the offline value and its
  flag). run.json records `handwriting.aiUnsure` (sheets read, boxes replaced, when).
- Every AI prompt now says: "If writing is crossed out or overwritten, ignore the struck-through
  writing and give only the final replacement."
- Tests: `tests/test_ai_unsure.py` (detector, no key, only flagged sheets/values, corrections
  kept, empty answers keep the offline value; AI mocked). Guide: 03-results, 10-settings.

## Amendment (9 October 2026): include unsure boxed-character fields

- The explicit Results AI pass includes `kind: icr` fields with `icr_low`: mobile numbers,
  dates, IDs, letters/alphanumerics and single `format: class` boxes, including templates
  with no `kind: handwriting` zones. Counts include those fields. Each sheet still makes
  one request, containing only flagged fields/outputs; reviewer-corrected columns are excluded.
- `ai_boxed.BoxedAiField` generates the output hint and validates/normalizes the answer:
  remove whitespace, dashes, slashes and dots; enforce ASCII charset, exact length for full/date
  fields or 1 through the box count for ordinary fields; reuse `icr.date_problem` for valid
  calendar dates and the offline year range. Class answers normalize to 1-12. Date values stay
  concatenated digits in the configured order, matching `BoxedIcr`; invalid answers keep the
  offline value and every flag. The existing crossed-out-writing prompt applies to every field.
- Accepted boxed values live beside handwriting values in `.crator/handwriting.jsonl`, with
  `aiBoxed` naming validated boxed columns. `runstore.load_run` overlays them on engine values
  and clears their stale `icr_low`, `icr_date` and `incomplete` reasons before applying AI
  uncertainty and reviewer edits. This reuses the Results/export/Evaluate path and `_BaseView`
  audit/undo baseline; undo of a later correction restores the AI value. Base sheet records
  stay unchanged. Ordinary handwriting rereads carry both boxed values and `aiBoxed` forward.
- `run.json` still records `handwriting.aiUnsure`; `boxesReplaced` counts boxed replacements.
  Tests: `tests/test_ai_unsure.py` (all AI calls faked), including hint/normalization rules,
  crops matching the offline reader, mixed/boxed-only templates, exclusions, API/exports,
  Access input, Evaluate, audit/undo and later ordinary rereading. Guide: 03-results, 10-settings.
