---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-12-23
tags: [crator, decision/adr, accuracy, alignment, process-screen, wrong-template]
---

# ADR-073: A sheet printed on another form is an error, and the Process screen warns before the run

- Status: agreed by the owner on 22 December 2026, built in source on 22 and 23 December (branch `wp-other-form`, from
  `launch` at `7a5429b` = 2.6.3). Planned for the update after 2.7.0. Generic: [[Update_this]] item 52.
- Builds on [[Knowledge/CRATOR/05_Decisions/ADR-035 - Wrong Marker Frames Refused or Flagged|ADR-035]] (the frame check
  and its "flag") and [[Knowledge/CRATOR/05_Decisions/ADR-063 - Sheets Scanned Upside Down Read Upright|ADR-063]] (the
  comparison with the template's picture, made for every sheet).

## Context

One sheet of the owner's 22 batches (23,651 sheets), `DBDL0050217.jpg`, is printed on another form of the same family.
Both forms carry the same ring marks, so its frame is square (0.17 degrees off), the frame check said ok and never looked
at the print, and its wrong answers were exported. The upside-down test had compared the print and found it "not clear"
(0.27 upright, 0.20 turned); nothing acted on that.

The same gap made a wrongly chosen template expensive: a whole batch was read with wrong answers and looked finished. With
the check below such a batch becomes nearly all errors, but only after the run. The owner then asked: "can CRATOR also give
like a small warning, by comparing the first input file when the user selects the folder with the template so that the
user knows this before hand only?"

## Decision 1: the sheet is an error (`src/generic/form_check.py`)

- **Asked only when needed.** The template has corner markers, the frame is accepted, and the upside-down test is "not
  clear" (upright below 0.40, or less than 0.15 ahead of turned). The number exists for every sheet, so a usual sheet costs
  nothing more.
- **Compared at the bubbles.** The median picture of one bubble box, over all bubbles, on the page and on the template's
  picture. The sheet is an error only when all three hold: the page has print of its own (ink at least 0.50 of the
  picture's), something is printed in the bubble places (one box at least 2.5 grey levels, or the median box at least 1.0),
  and it does not look like the template's bubbles (likeness below 0.50).
- **The existing "flag" way**: code `frame_check`, status `error`, the answers kept in the record and blank in the result
  files, the scan to Error_files, the reason in Review Notes. No new code or filter.
- **Never asked**: no marker step, no usable picture, fewer than 20 bubbles, or a picture that does not itself show the
  template's bubbles (a wrong picture must not turn a batch into errors).

## Decision 2: a warning before the run (`src/generic/form_look.py`)

- **The run's own judgement.** `SheetProcessor.align` (straighten, frame check, upside down, form check) is one method that
  the run and the look both call, on a copy of the template made as the run makes it and with the marker size learned from
  the same first sheets. So the warning and the run cannot disagree about a sheet.
- **Which sheets.** The first sheet of the folder. If its print clearly fits, that is all. If not, four more, spread over
  the folder and by turns at even and odd places, so that a folder of fronts and backs shows both.
- **When it warns.** At least 3 sheets were looked at (or all of a smaller folder), at least 80 % of them do not fit, and at
  least 2 are seen to be of another form (or at least 80 % would be errors). A pale or damaged sheet of the right form
  cannot clear this bar alone. Sheets without corner marks count too: the run makes them errors as well.
- **Folders of bundles.** Each folder directly in the scans folder is looked at, at most 12, spread. When some fit and some
  do not, the note names those that do not.
- **Naming the right template.** Only after a warning about the whole folder: the other templates of the list are tried on
  up to 3 of the same sheets; one whose print clearly fits every one of them is named (at most 3; built-in ones only when none
  of the user's own fits; with exactly one, a button chooses it).
- **It never disturbs.** A background thread in the agent (`agent/form_looks.py`), asked for by
  `GET /api/batches/form?input=&template=` (feature `formLook`). It ends when nobody asks for 5 seconds, when a run starts
  and when CRATOR exits; it stops looking after 10 seconds and is given up after 15. At most 5,000 file names of a folder
  are listed. The answer is kept 10 minutes for the same folder, template file and template list. Nothing is written into
  the scans folder, one picture is open at a time, no AI, no network.
- **It does not block Start**, and says nothing when the sheets fit, when it cannot tell, for a template it cannot compare,
  while a run is going, or when only JPG copies are made. An older agent without the feature is not asked.

## Evidence

- **The check, right forms**: 22 batches, 23,651 sheets, compared with 2.6.3 sheet by sheet: 23,650 identical, the one
  change is `DBDL0050217.jpg`, review to error. Damaged copies of right sheets (41,040 copies, 38 kinds of damage): of the
  26,702 that still read as before, none becomes an error.
- **The check, other forms**: the owner's template on sheets of the sister form: 2,230 of 2,238 errors. Over 25 folders and
  eight wrong templates: 5,878 of 6,451 readings (91 %; by template 83 to 100 %). The others print too little in the bubble
  places (563) or line up by chance (10); they are read as before. A stricter limit would also refuse pale copies of the
  right form, so it was left.
- **The warning, right pairs**: all 22 folders with the owner's template, two parent folders of 9 and 10 bundles, and the
  sister form with its own templates: no warning. Every one of the 23,651 sheets taken as its folder's first: no warning.
- **The warning, wrong pairs**: 6,383 of 6,451 sheets taken as the first warn (99 %; the lowest pair 80 %).
- **Time** at idle priority on the owner's PC: a right folder 0.1 to 0.8 s, a wrong one 0.2 to 1.4 s, naming 0.3 to 1 s more
  (up to about 3 s when none of the user's own fits);
  the longest single request 15 ms.

## Known, not changed

- The same form printed again with a block moved, or 10 % larger or smaller, is often not caught and is read with wrong
  answers, as before: its bubbles look right and only stand in other places.
- The limits rest on one pair of real sister forms, the built-in designs and drawn forms. "A right sheet does not become an
  error" is well proved; "every other form is caught" is not claimed.
- A folder with a few sheets of another form among many right ones gives no warning (the first sheet fits). The run makes
  those sheets errors.
- `tests/test_other_form.py`, `tests/test_form_look.py`, `web/tests/FormLook.test.tsx` hold the rules. The limits are
  evidence: change them only with a new measurement.
