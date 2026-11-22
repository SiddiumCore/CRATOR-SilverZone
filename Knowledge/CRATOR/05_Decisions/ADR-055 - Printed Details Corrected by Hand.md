---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-11
tags: [crator, decision/adr, silverzone, handwriting, printed-details, results, export]
---

# ADR-055: Printed details a student wrote on: checked offline, flagged in a Correction column for the team

> **Superseded in part by ADR-064 (22 November 2026):** the printed values are not read any more (no column); the zone is a
> correction window (`kind: "correction"`; a printed-details zone saved before is read as one), checked by the bubble
> reading on every sheet, also with Handwriting Off. The check's rules, the note `pr_marked` and the Correction column below
> stay; a batch processed before keeps what its own check wrote.

- Status: built and tested in source on 11 November 2026. First built with AI reading the sheets written on; the same
  evening, after a real AI test, the owner chose **no AI**: the check flags the sheet (1 in the Correction column) and
  the team corrects it. **SilverZone only**: not in `Update_this.md`. Of this day's work only the drawer's rename fix
  goes there (item 36: a column renamed in the drawer keeps its place in the result files), at the owner's word ("Yes,
  add it").
- Builds on ADR-049 (a box for each value, read offline value by value) and ADR-052 (result columns in any order and
  under any title).

## Context

The owner, 11 November 2026: "Sometimes, students names are wrong, so they cut the names or rewrite it, near their
name in the printed section. Can we do something like the Offline reader detects this, that something is wrong, and
it gets send to AI, the AI then knows, that a name has been rewritten and in a new column, indicates it? ... only
send the data of the sheet where these things can be a problem? So that the team can fix these issues. These issues
can also arise in class, section and all. Also there is a parent printed name in the new sheets."

He chose: fields **Student name, Class and Section, Parent name (printed)**; pens "usually pencil, usually pen and
all"; notes ("Absent", "Repeat") ignored. Samples: `EBDL002` (1,986 sheets, the new design with "Parent: NAME" on
some) and `EBDL004` (2,425 sheets). "Test everything, make no mistakes, use your vision."

The first build read the sheets written on with AI (the corrected value in the same column, a Correction column naming
it). Tested the same evening with the real AI at his word ("the accuracy should be the best"; see **Real AI test**),
then: "I think i have it all wrong, we could have just flagged the things which needs correction and showed it to the
team, why did we use AI here and the team would have done the rest ... please remove it so that the program doesn't
bloat. Also fix the template". Asked, he chose: "We have already made a corrections column right, why can't we write
1 on it? so the sheet gets checked for correction only, The handwriting is only for the down written part"; the other
sheets 0, like the Error column; the sheet's status not changed by it.

## Decisions

1. **The template.** A handwriting zone with a box for each value can be ticked **Printed details: check for
   corrections** (`printed: true`; the drawer's panel under the values). Such a zone is **always read offline, never
   with AI**: `src/generic/fields.py` makes it an offline zone (`engine: local`, also for one saved as AI), keeps
   `printed` only when every value has a box, and drops `printed` and `ignore` elsewhere. Each value can have a
   **printed label to leave out** (`label`, up to 40 characters: `Parent:`). A zone can list areas left out of the
   check (`ignore`, rectangles inside the zone; no drawer tool yet, set in the template file; one outside the zone is
   dropped on save). In the drawer, ticking sets **Read with** to Offline and keeps it there; the values, their boxes
   and labels stay editable (AI's instructions are hidden); unticking returns the zone to AI.
2. **Reading.** Printed values are read offline (value by value from their boxes) whatever the run's handwriting
   choice except Off. The offline reader's doubts about print are left out (bold print looked crossed out, a single
   letter unclear: on the owner's sheets every such flag checked by eye was wrong), and so is the printed label
   (`printed_check.clean_printed`: the label's word matched loosely, so `Paent:` and `PaIt.` go too). Printed details
   are never asked of AI: `handwriting_plan.ai_unsure_zones` leaves them out (the AI pass of the unsure sheets, the
   Google batch, Read with AI on Results).
3. **The check** (`src/generic/printed_check.py`, `marks`; `handwriting.PrintedCheck`), on the zone at one pixel per
   template unit, colour:
   - **pen or pencil**: grey with little colour away from black print (pencil), blue or green strokes; not the
     sheet's red labels; pieces of 12 px or more, 20 px in all;
   - **dark ink where nothing is printed**: outside the value boxes and the print every sheet has (the template's
     picture, widened 6 px); pieces of 25 px or more, 40 px in all;
   - **in a value's box**, a word that is not print: after a gap of more than 45 px on its line, taller than 1.4 times
     the print (+2 px), wide (60 px or more) and thin (ink under 0.27 of its rectangle), or **struck through** (its
     middle band, 30-70 % of its height, has ink in every column for 2 times the print's height or more);
   - **other zones** inside the zone (a barcode, the serial number, the school's name) and the `ignore` areas are not
     looked at, by either rule.
   A sheet that meets either total is **marked** (`marked` in its handwriting row).
4. **The result.** A marked sheet gets one note for the sheet, `pr_marked` (*Printed details written on: check for a
   correction*). It is a **note, not a problem** (`assemble.INFORMATION`): it does not make the sheet Needs review, it
   is not listed in `Handwriting To Check` (that column is for the handwriting) nor in the Review Notes, and verifying
   the sheet or typing a value keeps it (`runstore.load_run`, and the Results screen's instant view,
   `saveQueue.withPatch`). The result files get a **Correction** column (CRATOR's optional column `correction`, after
   `Handwriting To Check`, movable and renamable like the others): `1` for a marked sheet, `0` for every other, like
   `Error`; a number in Excel, the 1 light orange (`#FED7AA`). The values stay as read offline. Results has the chip
   **Printed details written on**.
5. **The owner's template** `mbdl0012332`: its four printed boxes became one zone **Printed details** (`z_printed`,
   offline, printed), rect `[0, 140, 1290, 220]`, values `Participant_Name_Printed [11, 218, 849, 64]`,
   `Class_Printed [13, 294, 106, 59]`, `Section_Printed [139, 294, 106, 59]`, `Parent_name_Printed [860, 187, 430,
   69]` (label `Parent:`), the printed paper type left out (`ignore [[1060, 250, 230, 50]]`); its saved column order
   follows his renames, with `Parent_name_Printed` after the student's name. `School_Name_Printed` and
   `Serial_No_Printed` stay offline zones of their own, not checked. Live since the evening of 11 November 2026 (he
   works with the source; the installed app only checks updates, and he exports the template). Kept in
   `template-backups`: his own from before ("mbdl0012332 before printed details went live (11 Nov 2026 evening)") and
   the version read with AI ("mbdl0012332 printed details read with AI (11 Nov 2026 evening)").
6. **The drawer's rename fix** (found on his template; `Update_this.md` item 36): a column renamed in the drawer keeps
   its place and title in the order saved for the template (`model.renamedColumns`, `withRenamedColumns`,
   `DrawerEditor.update`).

## Measurements (owner's EBDL002 and EBDL004, 4,391 aligned sheets, scratchpad only)

- **Where students write.** Corrections beside the name, above the print (often struck through), above the parent's
  line (a first name, a surname, a whole name), a few sheets not printed at all and filled in by hand. The zone
  starts at y 140, above the parent's line, so writing there is checked. The school's name never reaches past x 758 on
  these sheets, but its zone does (x 1194): writing above the parent's line inside it is not seen.
- **Struck words.** Print's longest middle-band run: at most 1.8 times its height (a W, an M); the struck words 2.3 to
  8.9. The rule alone added exactly the three corrections missed before (EBDL004 0738, 0908, 0912) and no other sheet.
- **Other zones.** Counted before, pen inside the barcode (the scanner's colour fringes), circles round the printed
  paper type, the school's thin print (grey, like pencil) marked 126 more sheets; all 126 were looked at: no correction.
- **Result.** EBDL002: 75 of 1,967 marked (3.8 %); EBDL004: 138 of 2,424 (5.7 %). All 67 corrected sheets found by
  eye in the first look (21 and 46, unprinted sheets filled in by hand included) are among them; the closer look at
  the 213 marked sheets during the AI test found 162 changed values on them.

## Real AI test (11 November 2026, evening): why there is no AI

At the owner's word the 213 marked sheets were read with his real key (twice through a private agent as built, then on
a bench with the app's own cut, request and parse, changing the rules, the model and the merge), every answer checked
by eye against an answer key (scratchpad: 839 values; 162 values a student changed). About $10 of AI in all.

| Reading (213 sheets) | Sheets with a wrong value | Corrections named (of 162) |
|---|---|---|
| As first built: gemini-3.1-flash-lite | 75 | 82 |
| gemini-3.1-flash-lite with better rules | 36 | 121 |
| gemini-3.8-flash, low thinking, better rules (the best) | 10-11 (4 flagged unsure) | 153-155 |

Faults as first built: a rewritten word given back alone (a first name without the surname), small spelling
corrections missed, blank forms read as their labels, the serial number taken for a section printed `-`, notes kept in
the offline reading of the print. The best setup cost about ₹0.25 a marked sheet and still left wrong values only a
person could catch. The offline check alone finds every sheet with a correction; the team corrects them better and
for nothing. AI was removed from printed details (no other AI reading changed).

## Consequences

- No AI cost and no AI code for printed details; the AI pass and the Google batch are as in 2.3.2.
- The team checks the sheets with Correction 1 (about 4-6 % of sheets) and corrects the values themselves.
- **Limits.** Black pen written exactly over the print, as tall and as heavy as it, without striking it; black-pen
  writing above the parent's line that stays inside the school's zone and strikes nothing; the school's name and the
  serial number are not checked. A note or a teacher's mark near the details gives Correction 1 too: the team finds
  nothing to correct (a cheap false alarm).

## Verification

- `tests/test_printed_details.py` (36): the check on synthetic sheets (print alone, red labels, pencil, blue pen,
  black pen beside, after a gap, where nothing is printed, a struck word, the template's print and other zones and
  areas, pen in another zone, two printed lines, specks), labels, the template (a printed zone is offline, also one
  saved as AI; a box for each value needed; areas left out), planning (never asked of AI by any engine, nor by an old
  flag on a value), no AI request holds printed details, the note is not a problem, the Correction column (1 / 0, not
  in Handwriting To Check nor the Review Notes, a number in Excel, the 1 orange, movable), and through the agent with a
  stand-in AI: the AI pass sends the sheet's contact box only, the sheet stays OK with Correction 1, editing and
  verifying keep it.
- `web/tests/CorrectionNote.test.ts` (2), `web/tests/RenamedColumns.test.ts` (2), `web/tests/ResultColumns.test.ts`
  (Correction); web tests 44 + 9 passed, `tsc` clean; Guide check clean (16 chapters, 645 ids).
- Full suite: 11,779 passed, 9 skipped; one failure in `test_design_print.py` (a print job's progress polled every
  20 ms; untouched by this work), which passed 3 of 3 alone and its file 13 of 13.
- The owner's sheets without AI (private agent, offline, AI blocked; his template with the zone offline) against the
  run before: 0 of 43,910 values differ on EBDL002 and EBDL004, the same 75 and 138 sheets marked, Correction 1 on
  exactly them and 0 on the 4,198 others (numbers in Excel), printed values never in `Handwriting To Check`, no printed
  note in the Review Notes, every unmarked sheet unchanged; the marked sheets' status now set by their other flags
  (EBDL002: 19 of 75 OK, EBDL004: 35 of 138).
- Headless browser on a private agent (AI blocked, a copy of his template, that run), 17 checks: the drawer shows the
  tick on, **Read with** Offline and fixed ("never sent to AI"), the four values with their boxes and labels
  (`Parent:` under Parent_name_Printed), no AI instructions; unticked it goes back to AI, ticked again Offline; Results'
  chip **Printed details written on** counts 138, the sheet panel says the note once; nothing sent to AI; the template
  copy unchanged.

## 12 November 2026: the drawer's Test, and the owner's template with every printed value

The owner put every printed value in the zone himself (nine: also the serial number, paper type, subject, the subject /
school code and the class / section / serial code) and asked why the drawer's **Test** said a printed code was
"possibly crossed out" while his run did not.

- **The Test** (`review.read_test_handwriting`) read printed values like any handwriting: the offline reader's doubts
  about print (unclear, crossed out) and the printed label stayed. Now it reads them as a run does (the label left
  out, no doubts; `tests/test_printed_details.py::test_a_test_in_the_drawer_reads_printed_details_as_a_run_does`).
  Without the doubts the Test said nothing about a name written beside the print (owner: "its not mentioning the cut
  out names anymore"), so the Test now makes the run's check too (`review._mark_printed`, with the template's picture
  from its folder or draft): a sheet written on gets the run's note, shown above its values (orange, as on Results),
  **Written on** under it in the list of sample sheets and counted above them (`TestDialog`, `ValuesList`). On 48 of
  his sheets (24 marked by the run, 24 not) the Test's note matched the run's mark on every sheet, with the same
  printed values; a headless browser check of the Test window on 5 sheets (20 checks) passed.
- **The sheet's picture** (Results and the Test) drew the printed-details zone green on a sheet written on (owner: "why
  is it showing green here?"): a zone turned orange only for a problem with one of its values, and the note is the
  sheet's. The zones drawn now say which is printed details (`review.overlay_model`, `printed`), and such a zone is
  orange on a sheet with the note (`SheetViewer`); browser check 27 of 27 (orange on a sheet written on, not on
  others, in Results and the Test).
- **Correction blank when not checked** (owner, asked: "yes"). With Handwriting **Off** nothing is read, so no sheet is
  checked, yet the files wrote `0` on every sheet (also on one written on): a `0` that says nothing was written. Now a
  sheet the check did not look at has `Correction` blank (`runstore.printed_checked`: no handwriting row, a row without
  the printed values, a sheet that could not be aligned, or `printed_check.CHECK_FAILED` in its error;
  `sheet["printedUnchecked"]`, `export.correction`; an empty cell in Excel). The column stays where it is (imports
  find it). On his runs: EBDL002 `1` 108, `0` 1,859, blank 19 (the sheets that could not be aligned, `Error` 1);
  EBDL004 150, 2,274, 1. Five sheets with Handwriting Off: blank on all (before `0`); Offline only: `1` and `0` as
  before.
- **In the result files** on the Results screen (owner: "why can't i see the crator added columns?", asked: "yes"):
  the field editor shows CRATOR's own columns `Error`, `Review Notes`, `Handwriting To Check` and `Correction` for the
  open sheet as the files write them, in the files' order and under their titles, read-only (`web/src/lib/fileColumns.ts`,
  the rules of `export.table_rows`; a `1` in `Correction` orange); they change as soon as a value is typed or the sheet
  verified (`printedUnchecked` sent with every sheet). Checked: on all 4,411 sheets of EBDL002 and EBDL004 the screen's
  cells equal the files' (load_run + table_rows) in all four columns; browser check 11 of 11 (a sheet written on, a
  sheet not aligned, typing a value and verifying, then the same as the files); `web/tests/FileColumns.test.ts` (4).
- **Areas left out, also inside a value's box.** The check before signing marked 8 of 200 MBDL001 sheets; looked at
  one by one: 6 written on (a form filled by hand, a surname corrected, a note, stray strokes), one at the pen limit
  (20 px of grey), and one nobody wrote on: his `Paper_Type_printed` box lies inside the area left out round the paper
  type, but the rule for a value's box still looked there, and a speck before "BB" made the print "after a gap". The
  rule for a value's box now leaves out other zones and areas left out too (`printed_check.marks`, as the design says:
  not looked at by either rule; test `test_a_value_box_inside_an_area_left_out_is_not_looked_at_either`). On EBDL002
  and EBDL004 the same 108 and 150 sheets stay marked and every value is the same; that MBDL001 sheet is no longer
  marked.
- **The name box ends above the red labels; red pen counts; a closer gap** (owner: "the participant name printed is
  above the class section and serial no, but it doesn't show, why is this?", then "Show me the lowest a name has
  gone", then "do the best you can ... it should be able to catch all the cut outs"; on red ink: "what if the teacher
  did some correction in red ink?").
  - The name box took in the red labels below it (*CLASS*, *SECTION*, *SERIAL NO.*): usually left out by the offline
    reader (paler than the print, cut by the box), but on 12 of 4,391 sheets read into the name (3 not marked:
    `…SERIALNO` in the result files). On all 4,391 sheets the printed name reaches y 267 at the lowest (one school
    prints lower; 99 % by 262) and the labels start at y 269 at the earliest: his template's name box now ends at
    y 269 (`[11, 218, 849, 51]`; backup "mbdl0012332 before the name box ends above the labels (12 Nov 2026)").
    Checked on all sheets: the label letters gone from every name, the same sheets marked; other changes are the
    offline reader's borderline readings (it reads boxes in batches by width), mostly on marked sheets. Making the
    reader ignore red was refused (owner): the box decides what is read, and a teacher's correction may be red.
  - The check did not count red at all (to leave the sheet's red labels out), so a teacher's red pen went unseen:
    "In Grade 2" beside a name printed class 1, "Absent" on six sheets. Red ink now counts where the template's
    picture has no print of any colour, widened like the print (`printed_check.marks`, `PAPER_MIN`): counting red
    wherever the picture's red is missing first marked 716 sheets (a few pixels of two labels the picture shows in
    another colour), counting it only on blank paper exactly the 7 red-pen sheets; two single red specks (26 and 32
    px) stay below the limits, red counted like dark ink (pieces of 25 px, 40 in all).
  - `GAP_AFTER_PRINT` 45 → 30 px: print's own words are at most 17 px apart on 99 % of 4,133 unmarked sheets (parents
    14 px on 99.9 %); a correction began 38 px after a name. No sheet more is marked on these batches.
  - All 4,411 sheets with the new check and the name box (private run): EBDL002 108 marked as before, EBDL004 157 (the
    7 red-pen sheets more), none lost, every value the same as with the name box alone; MBDL001's 200 sheets 7 as
    before. Tests: `test_red_pen_on_blank_paper_is_writing_the_red_labels_are_not`,
    `test_black_pen_close_after_the_print_is_writing` (fails with the 45 px limit).
- **His run** (EBDL002, 1,986 sheets) had Correction 1 on 1,967 sheets, and the codes read wrong on 91 and 156 sheets
  (against their barcodes). Causes, each measured on his sheets: the zone (from y 69) took in a black dot printed at
  the top right of every sheet, right of the template's picture (x about 1255, y 90-108), so never print to the check;
  the codes are printed 1-9 px lower than on the template's sheet, below their boxes, so the reader saw cut letters
  ("crossed out") and dropped them; a long parent's name wraps to a second line his 44 px box left out (the value cut,
  the line taken for writing); the paper type's barcode bars run up to 4 px past its zone; a box starting about 60 px
  before its print lets a speck of dust at its edge make the print "after a gap".
- **His template, corrected** (backup: "mbdl0012332 all printed values as drawn, before the box fix (12 Nov 2026)"):
  zone `[0, 120, 1290, 342]`; name, class, section, parent and serial on the boxes checked by eye before; the codes
  `[262, 416, 136, 46]` and `[1070, 416, 170, 46]`; paper type and subject as he drew them; a strip under the paper
  type's barcode left out (`[860, 356, 370, 16]`). On EBDL002 and EBDL004 (private agent, offline): Correction 1 on 108
  and 150 sheets (before his change 75 and 138; every new one looked at: stray pen strokes near the codes, and one
  school whose sheets have the class written by hand after the code; the 4 no longer marked were false alarms, not in
  the answer key); the subject / school code right on 1,948 of 1,960 and 2,409 of 2,411 sheets, the class / section /
  serial code on 1,933 of 1,959 and 2,399 of 2,411 (the rest: section I or O read as 1 or 0; the barcode columns hold
  the exact codes); serial and class right on every sheet with a barcode. The four earlier values are unchanged except
  13 borderline readings (a printed dash for no section read as nothing or `1`, O as 0): the offline reader's answer for
  a small box shifts slightly with the boxes read with it.
