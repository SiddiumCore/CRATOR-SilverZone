---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-14
tags: [crator, decision/adr, handwriting, offline-reader, printed-details, performance, silverzone]
---

# ADR-061: A value set "Do not read", and printed values read once per print

> **Superseded in part by ADR-064 (22 November 2026):** printed values are not read any more, so nothing is read once:
> steps 2 to 5 are unreachable (the drawer's tick, Settings > Printed values read once, the agent's `printedReadOnce` and
> the worker's `--hwReadOnce` are removed; the modules are deleted in a later cleanup, ADR-064 Next steps). Step 1,
> "Do not read this value", stays.

- Status: built and tested in source on 14 November 2026 (branch `wp-f`, on `wp-d`). Step 1 ("Do not read") ships
  without the rest; the read-once layer does nothing for a template that ticks no value.
- Builds on ADR-055 (printed details and their check), ADR-059 (the offline reader's parts, the graphics card and its
  checks, the revocation of what a wrong card read).

## Context

The owner, 14 November 2026: the school name printed on his sheets is not needed; the subject is needed because
people cut it and write another; "This is a very good fix ... perform all the testing you need and make this feature
perfect". His template reads 14 values a sheet offline, 9 of them printed details, on about 15 lakh sheets.

Measured on his three batches the template fits (MBDL001, EBDL002, EBDL004; 7,138 sheets): the model's time a sheet is
about 280 ms, of which the school name 21-24 % and the subject 19-23 %. A line's reading depends on the other lines of
its batch: the reader pads every line of a batch to the batch's width (multiples of 32 px), and 32 px more padding
changed the text of 11 lines in 300. Removing the school's box therefore changes 503 OTHER values (other batch widths),
while keeping its lines in the plan and only not reading them changes none.

## Decisions

### Step 1: "Do not read this value" (generic)

1. A value of a template can be set "Do not read this value" (`doNotRead: true` on the output, stored only when on).
   Its box stays: the printed-details check and every other value work exactly as before.
2. The offline reader cuts and analyses the box as before (`handwriting_local._analyse(skip=...)`), so its lines stay
   in the sheet's batch plan and every batch keeps its padded width; the model runs each batch without those lines
   (`LocalTextReader.read_groups_skipping`). A smaller batch moves the other lines' outputs by at most 8.5e-6 (300
   production batches); a batch that lost lines and holds a line within `SKIP_EPS` = 1e-3 of a decision
   (`near_decision`) is read again whole, exactly as production reads it (about 0.4 % of lines). So every decision is
   production's.
3. The graphics card (ADR-059): `hw_card.lines_for_the_model` leaves the lines out; they are taken as given (blank),
   neither checked nor revoked; a sheet read again on the processor reads production's batches whole, so the guard's
   and the drop's re-reads are production's too. A sheet with no line for the model never waits for the card.
4. AI is never asked about it: a box set to AI asks only its other values (not sent at all when none is left;
   `handwriting_plan.without_not_read`), and the unsure pass and the Google batch leave it out, also when an earlier
   reading flagged it.
5. The row: the value blank, never unclear, never crossed out, and marked `notRead`; an earlier reading's value or
   flag for it is not kept (a re-read after the setting was made blanks it).
6. In the owner's template: set on School_Name_Printed (the integration step), its column left out of the files.
7. With the e-mail hint (ADR-062): a value set "Do not read" never gets doubtful letters and its `hintFrom` is not
   taken (the offline reader is not told it takes a hint; the AI pass takes no hint for it). The skip side's guard
   sees the doubtful letters' margin of the lines it still reads (`decode_merged` gives those lines' `CharProbs` to
   `near_decision`), so their doubtful letters are production's too. Tested on invented e-mail addresses, on the
   processor and on the graphics card; on the owner's sheets wp-f's `handwriting.jsonl` is byte for byte wp-a's
   (bd5438c) with the template as it is and with the e-mail value taking a hint.

How the two guards relate: `SKIP_EPS` (1e-3) guards one thing, the last digits a batch's arithmetic moves when it is
smaller (8.5e-6 measured, so 1e-3 is over 100 times that); the card's `EPS` (0.016 since wp-d `2ab6390`) guards the
card's own drift against the processor. They do not add: the card never reads a batch without its given lines on the
processor's behalf; a card batch is the card's, its decisions are guarded by `EPS`, and the processor's re-reads of a
sheet are production's whole batches (no skipping), so `SKIP_EPS` applies only to batches the processor reads with
lines left out.

The AI picture changes: on 107 of 7,138 sheets the unsure pass sent the school name's box with the contact box when
it was flagged; with the school name not read it is never flagged and never sent, so those sheets' AI requests no
longer hold that box.

### Step 2: is a printed box the same print, with nothing written on it? (SilverZone)

`src/generic/print_compare.py`. A new box against a stored print: placed to a fraction of a pixel (a long line piece by
piece), then five differences in pixels, all of which must be 0: ink added anywhere in the box (more than 1 px from
the stored print's ink, in pieces of 3 px or more), the print's core missing (whitener, a sticker, a cut print), a solid
patch darker or lighter (a character changed: 6 against 8), and two pieces of the print joined by one piece of new ink
(a pale stroke across a 2-3 px gap made the model read an "I" as "!" or drop a space). Scanner streaks are not ink:
thin faint columns over 40 % of the box, upright lines outside the reading area, and the page's own streaks
(`page_streaks`: columns darker than their neighbours down the whole page), the last only as dark as the box shows
the streak above and below the print: a mark on a streak is darker and counts.

What it guarantees, measured (the harm measure below, 200,432 tampered boxes of the four values on the owner's three
batches, every tampering in seven inks): wherever a reading is given, it has every letter and digit of the model's
own reading of that very box; the only difference seen is a space, on 5 subject boxes where a hairline was traced
exactly on a letter's edge (the model's reading of the marked box dropped a space; the text given is the print's own).
The reading given is the print's, made from readings equal to the processor's (step 4), never that box's own.

`admission(name, kind, reference)`: names are never read once; a print with letters under 30 px only as a line of 3
words or more. On the owner's template: class, section, serial (34 px) and the subject (a line of words) are admitted;
the school code, the class / section / serial code and the paper type (20-21 px, one word) are refused: a 6 against an
8 is 4 px there, which a re-scan's rims also show.

### Step 3: the library, audits, the record (SilverZone)

A printed value is read once per print and its reading given to the other boxes of that print when it is set "The
same print on many sheets: read it once" (`readOnce: true`), is a value of a printed-details zone (the check covers
it), is not set "Do not read", is admitted, the Settings switch is on, the check found no writing on the sheet's zone,
and the box is the same as an established print (`print_library.py`, one library per reading: a stop, a continue and a
re-read start empty):

- a print is established after 5 model readings, 75 % of them the same and not empty; its uses 1 and 2 after that and
  every 20th are audits (the model reads the box and keeps its own reading for it);
- a letter or digit read otherwise on a box the same as a print retires it at once (learned again from new boxes);
  spaces only are counted; a print under 60 % after 8 readings is retired too;
- a box read because nothing matched is compared again when its reading is back, so one print is not made many times.

Per sheet, in the sheet's thread (never the reading's main thread): the printed-details check first (its answer is the
row's: the scan is not opened twice), then each box compared, the page's streak map made only when a box is not the
same as the first print of its shortlist without it (the same decisions: the map only leaves pixels out); the page is
let go before the sheet is read. The boxes given are skipped by the model as in step 1 and filled with the print's
reading; the row lists them in
`reused`. `handwriting.reuse.json` beside `handwriting.jsonl`: per value, boxes reused, audited, read, blank, written
on, prints, established, retired and why; the values ticked and refused, with why.

### Step 4: the graphics card

**Superseded in part by ADR-059 item 35 (rule R and R2, 15 November 2026): read once only where the card is not in
use.** While the card is in use (it reads new sheets, or a speed probe's stretch reads them on the processor), a sheet
is planned without this layer (every value read; nothing compared, audited, taught or given); with no card in the
reading, or after the card is dropped, it is planned with it, exactly as below for the processor (the probe's verdict
counts the layer by a factor, READ_ONCE_GAIN). Measured: with the card the layer never paid (-12 to -24% on 6, 8 and 16 readers, a wash on
4). The rules below still hold for the sheets the processor reads; the card paths they describe (a card-unchecked
reading, `notTaughtByCard`, an audit read on the processor while the card reads) are no longer reached.

The lines given never go to the card. Only readings equal to the processor's teach a print (task master, 14 November
2026, after WP-D's review): a reading made on the processor (the reader processes beside the card, a dropped card's
sheets, the guard's re-reads) or one the card gave in a batch the processor checked (ADR-059: every batch shape's
first, then one in 20). A reading the card gave unchecked neither makes a print nor counts for one, nor retires one
(`CardRows.card_unchecked_crops`; counted as `notTaughtByCard` in the record). A sheet holding an audit is read on the
processor (`LocalZoneReader.submit(processor=True)`), so every audit is a reading equal to the processor's. So a value
given to many sheets comes from readings equal to the processor's, whatever the card does: a card wrong only on
batches never checked, and never caught, still cannot decide a value given to other sheets. (Before this rule a print
learned from any reading, and was let go if the card was caught; WP-D showed a card never caught could teach it.)

Its cost, measured (the first 800 sheets of MBDL001 and EBDL004, the RTX 4060, 4 readers): values given 1,795 ->
1,369 and 1,583 -> 1,063; the subject from the same sheet as before (#81, #69), the class, section and serial 50 to 220
sheets later (class #92 -> #313 and #100 -> #241, serial #217 -> #265 and #132 -> #261); 115 and 114 of the 800 sheets
read on the processor for an audit; the same reading time (36-37 s). With the card a reading also keeps about 270
sheets in flight (64 on the processor), so prints are established later in a batch than on the processor alone.

### Step 5: the drawer, Settings, Results, the record

- The drawer (`web/src/editor/ReadOnceChoices.tsx`, under each value in `Inspector.tsx`): **Do not read this value**
  (every value; ticked, the line says it is never read, its column blank and marked, every other value read exactly
  as before) and, for a printed detail with its own box, **The same print on many sheets: read it once**. CRATOR looks
  at the value's print in the template's picture (`POST /api/drawer/read-once`, `print_reuse.admission_of`): a ticked
  value it refuses says "Always read:" and why (names; a print too small; no print in the box; no box of its own).
- Settings > Processing defaults: **Printed values read once**, **As set in the template** (the default) or **Off**
  (`prefs.printedReadOnce`), sent with every reading (`printedReadOnce` to the agent, `--hwReadOnce on|off` to the
  worker, `read_once` to `run_handwriting_extraction`), from the Process screen and from Results' Read handwriting.
- Results: a column set "Do not read" shows *not read* in its blank cells, its heading says so
  (`summary.notReadColumns`, from the template, in `runstore.load_run` and the Results index alike). A row given a
  print's reading is an ordinary row (its value in `values`, the columns in `reused`), so the index folds it in as any
  other (tested: a batch with values not read and values read once answers through the index exactly as through
  `load_run`).
- run.json: the handwriting record gets `readOnce` (per value: reused, audited, read, blank, written on, prints,
  established, retired; sheets read on the processor for an audit; the values refused and why) from the reading's
  `handwriting.reuse.json`: for a run with the record (`with_read_once`), for Results' Read handwriting under
  `runstore.summary_lock` (`record_read_once`); a reading with nothing read once leaves none (an earlier reading's
  record file is removed).

### The owner's paper-type box

Bottom 302 (`[1107, 257, 121, 45]`): 22 values better, 1 worse (MBDL0012144, Correction 0 there because the paper
area is left out of the check), 2 wrong both ways (Correction 1). The owner, 14 November 2026: "We can worry less about
the Paper type boxes, because the team can handle them when the barcodes are not there, and when there are, then
barcode handles priority. So yes, the taller box is fine." The check's left-out area stays as it is.

## Measurements

(This PC: i7-14700K, 28 logical processors. The owner's batches; launch's readings as the reference.)

- Step 1, school name set "Do not read", 4 readers: 0 of 35,438 / 25,571 / 31,512 values changed; the school name blank
  and marked on every sheet read. Template unchanged: `handwriting.jsonl` byte for byte launch's on all three.
- The harm measure (the acceptance for tampering): each tampering drawn twice, on the grey box the reader reads and on
  the colour zone the check reads; where the comparison says "same print" and the check says "not written on" (reuse
  would apply), the whole sheet is read by the model with the tampered box in place. HARM is a difference in a letter
  or a digit between the reused text and that reading (task master, 14 November 2026: a difference in spaces only is
  the model's own noise, it drops the subject's spaces on 3-15 % of unmarked sheets today, and is counted and said
  separately, never hidden; the same rule as for establishing a print). Suites: phase 1's (strikes, strokes beside a
  character, dots, words, whitener, stickers; 7 inks: black, blue, red, green, light red, pencil, faint pencil), what
  a person does to a subject (strikes of 1-5 px at three heights, over one word, slanted, wavy, scribbled; another
  title written above, below, beside, across; a word whitened and another written or stuck in its place; whitener; a
  sticker with another title; ticks; circles), and pen lines along each scanner streak through the box.
  On the comparison as committed (cb2ddb7), the three batches:

  | Value | Tampered boxes | Reuse would apply | Harm (a letter or a digit) | Spaces only |
  |---|---|---|---|---|
  | Subject | 140,747 (36,138 phase 1 suite, 87,809 subject suite, 16,800 streak suite) | 853 | 0 | 5 |
  | Class | 19,453 | 695 | 0 | 0 |
  | Section | 20,114 | 11 | 0 | 0 |
  | Serial | 20,118 | 242 | 0 | 0 |

  The 5 are the known limit below: a hairline traced exactly on a letter's edge. Where reuse would apply on class,
  section and serial, every box is one of the streak suite's lines, and the model read the print's text on each. The
  paper type (1 harmful box in 12,739) is not read once.
- The owner's template as it will be (school name not read; subject, class, section, serial read once; the paper
  type's box to bottom 302), a whole reading, 4 readers, against launch: values given from a print read once 8,241 /
  5,655 / 6,586; differences 60 / 161 / 228, every one listed and judged: 415 subject values given back a space the
  model dropped on that sheet (each has more spaces than launch's reading and is a reading launch gave on 10 sheets or
  more; MBDL001's 52 looked at); 5 subject values where launch read a letter wrong (a dropped first letter 3 times, a
  "." once, an "I" printed to look like "!" once): the print's text given; 4 sections where launch read "1" and the
  barcode says "I": the print's text given; 25 paper types from the taller box (22 better by the barcode,
  MBDL0012144 worse as accepted, 2 wrong both ways, both with Correction 1). Correction and Error: 0 differences.
- The graphics card (RTX 4060, 4 readers, the first 800 sheets of MBDL001 and EBDL004, prints learned only from
  readings equal to the processor's): the card read, never dropped (largest difference 8.1e-4); values given 1,369 /
  1,063; differences against launch 8 / 65, all of the kinds above (subject spaces, the taller paper box). With a fake
  card (tests/fake_card.py) wrong on every batch it is not checked on and never caught, no value given differs from the
  processor's in a letter or digit; with one caught later (on time, and with the checks 3 s late), the sheets read
  again are exactly those it read unchecked and every value ends as the processor reads it.
- The scanner-streak fix (MBDL001's scanner draws faint streaks down the page): subject read once on 1,640 of 2,627
  sheets of MBDL001 (734 before), the other batches unchanged; a first version that left out all faint ink in streak
  columns let pale strokes beside a character pass on 18 class, 2 section, 36 serial and 89 more subject boxes (none
  read otherwise by the model); the rule kept (only ink as faint as the streak itself) brings them back to 0.
- Simulation of the library against launch's readings: subject read once on 62 / 63 / 58 % of the sheets of the three
  batches, class 80-85 %, section 60-71 %, serial 69-81 %.
- Cost, one sheet thread (this PC, warmed library): page streak map 18 ms (made only when a box needs it: 17-23 ms a
  sheet in all), comparisons 12 ms; 4 threads 2.4 times one. Whole readings at 4 readers: 145 / 99 / 128 s for the
  three batches (not a timing benchmark: other work ran on the PC; the window's runs give the timings).

## Consequences and risks

- What a person would have to do to a printed value for CRATOR not to notice: draw a hair-thin line (1 px at 150 dpi,
  about 0.17 mm) exactly along the edge of a printed letter, changing no letter. Two scans of the same sheet differ
  along a letter's edges by as much (measured on 264 subject boxes of one print: runs of pixels darker by 0.3 of the
  print's ink down a stem's edge, median 15 rows, up to 23), so no comparison can see it without giving up the subject.
  On the owner's sheets such a line made the model drop a space on 5 boxes of 835; the text given is the print's own.
  The same line 2 px or more from the letter is seen. `tests/test_print_compare.py` keeps this as a KNOWN LIMIT with
  its expected outcome, so that nobody "fixes" it by weakening something else. Also not ink to the comparison: ink
  paler than grey 195 (paler than the check's pencil). Every cut, overwrite, word written over, beside, above or below
  the print, whitener and sticker is noticed, in every ink, and that sheet's value is read by the model.
- With the graphics card the first few hundred sheets of each batch are read in full (about 270 sheets in flight
  before the first print can be established; 64 on the processor).
- The read-once work runs in the handwriting process's sheet threads and shares its processor time and Python's lock
  with the aligning and cutting: 17-23 ms of a thread a sheet; 4 threads 2.4 times one. Should the last window show
  the handwriting process as the limit with the card, the comparison moves into the preparation workers: a print is
  never changed once made, so the workers can hold a read-only copy (each new print written once to a file they
  read), compare a sheet's boxes with its shortlist and return the print each box matched; the coordinator keeps the
  plan (reuse, audit, read), the learning and the counts, as now (`PrintLibrary.match` is the part that moves; `plan`
  and `learn` stay). Not built before it is measured.
- The model's time a sheet falls from about 280 ms to about 155-160 ms with the school name not read and the four
  values read once (simulated).

## For the main CRATOR

- Port: "Do not read this value" with the batches kept (step 1), with its tests; it is generic.
- Know: a line's reading depends on the other lines of its batch (padding). Any change that adds, removes or resizes
  a box changes other values; a change meant to leave readings alone must keep the batch plan.
- Known weakness, not fixed: a printed value in a 36 px box read as three lines when barcode bars touch it
  (`_ink_analysis`: the upright-line rule, 85 % of the box's height, removes a "B"'s stems joined to the bars), so the
  paper type is split. A reader-side fix (keep stems that continue into letters) was not built.
- Not to port: reading printed values once (printed details are SilverZone's).
