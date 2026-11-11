---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-11
tags: [crator, decision/adr, silverzone, handwriting, ai, printed-details, results, export]
---

# ADR-055: Printed details a student corrected by hand: checked offline, read with AI only where written on

- Status: built and tested in source on 11 November 2026. **SilverZone only**: not in `Update_this.md`. Of this day's
  work only the drawer's rename fix goes there (item 36: a column renamed in the drawer keeps its place in the result
  files), at the owner's word ("Yes, add it").
- Builds on ADR-049 (a box for each value, read offline value by value), ADR-051 (the AI pass of the unsure sheets,
  the Google batch) and ADR-052 (result columns in any order and under any title).

## Context

The owner, 11 November 2026: "Sometimes, students names are wrong, so they cut the names or rewrite it, near their
name in the printed section. Can we do something like the Offline reader detects this, that something is wrong, and
it gets send to AI, the AI then knows, that a name has been rewritten and in a new column, indicates it? ... only
send the data of the sheet where these things can be a problem? So that the team can fix these issues. These issues
can also arise in class, section and all. Also there is a parent printed name in the new sheets."

Then: "we update the new name in the same column, no need to write the old name, and we will just flag ... Can we
just make a single column Correction, and write name, section or anything else with a comma?" Asked, he chose:
fields **Student name, Class and Section, Parent name (printed)**; pens "usually pencil, usually pen and all"; the
corrected cells **coloured in Excel**; notes ("Absent", "Repeat") **ignored**; a corrected value **in the same column**
also after he renamed his columns `..._Printed` / `..._Handwritten` for the ERP. Samples: `EBDL002` (1,986 sheets, the
new design with "Parent: NAME" on some) and `EBDL004` (2,425 sheets). "Test everything, make no mistakes, use your
vision."

Later the same day he asked whether reading the printed part with AI on every sheet would be better ("i like the
current configuration. Just a thought"). Answered no (see Consequences).

## Decisions

1. **The template.** A handwriting zone set to AI, with a box for each value, can be ticked **Printed details: check
   for corrections** (`printed: true`; the drawer's panel under the values). Each value can have a **printed label to
   leave out** (`label`, up to 40 characters: `Parent:`). A zone can list areas left out of the check (`ignore`,
   rectangles inside the zone; no drawer tool yet, set in the template file; one outside the zone is dropped on save).
   `src/generic/fields.py` keeps `printed` only for an AI zone whose values all have a box, and drops `printed`,
   `ignore` and labels elsewhere.
2. **Reading.** Printed values are always read offline (`handwriting_plan.plan_zones` treats the zone as an offline
   zone), whatever the run's handwriting choice except Off. The offline reader's doubts about print are left out (bold
   print looked crossed out, a single letter unclear: on the owner's sheets every such flag checked by eye was wrong),
   and so is the printed label (`printed_check.clean_printed`: the label's word matched loosely, so `Paent:` and
   `PaIt.` go too).
3. **The check** (`src/generic/printed_check.py`, `marks`), on the zone at one pixel per template unit, colour:
   - **pen or pencil**: grey with little colour away from black print (pencil), blue or green strokes; not the
     sheet's red labels; pieces of 12 px or more, 20 px in all;
   - **dark ink where nothing is printed**: outside the value boxes and the print every sheet has (the template's
     picture, widened 6 px); pieces of 25 px or more, 40 px in all;
   - **in a value's box**, a word that is not print: after a gap of more than 45 px on its line, taller than 1.4 times
     the print (+2 px), wide (60 px or more) and thin (ink under 0.27 of its rectangle), or **struck through** (its
     middle band, 30-70 % of its height, has ink in every column for 2 times the print's height or more);
   - **other zones** inside the zone (a barcode, the serial number, the school's name) and the `ignore` areas are not
     looked at, by either rule.
   A sheet that meets either total is **marked**: all the zone's values get the flag `pr_marked`.
4. **AI only where written on.** A marked sheet goes to AI: right away when the run reads as set in the template with
   a key (`read_printed_now`), else with the AI pass of the unsure sheets or the Google batch (`pr_marked` counts as
   unsure), or from Results. Printed values are never in the values asked of every sheet (`whole_ai_columns`). The
   request marks the zone `(PRINTED)` and adds the rules `_PRINTED_RULES`: give each value as printed; a value the
   student crossed out, wrote over or corrected (beside, above or below), or that is not printed and handwritten: what
   the student wrote, listed in `corrected_fields`; notes are not corrections; crossed out with nothing readable: the
   print, as uncertain.
5. **Merging** (`handwriting._merge_printed`). A corrected value replaces the print in the same column
   (`row["corrected"]`; the offline reading kept in `row["printedWas"]`); any other printed value keeps the offline
   reading of the print (AI's reading of print never replaces it, unless the offline reader read nothing). The mark is
   resolved either way.
6. **The result.** `hw_corrected` (*Corrected by hand on the sheet*) names a corrected value. It is a **note, not a
   problem** (`assemble.INFORMATION`): the sheet does not need review for it, and verifying the sheet or typing another
   value keeps it; typing the printed value back removes it (`runstore.load_run`, and the Results screen's instant
   view, `saveQueue.withPatch`). The result files get a **Correction** column (CRATOR's optional column `correction`,
   after `Handwriting To Check`, movable and renamable like the others): the corrected values by their titles,
   comma-separated. Corrected cells and that Correction cell are light orange in Excel (`#FED7AA`). A marked sheet not
   read with AI yet lists the zone's values in `Handwriting To Check` (*Written on by hand, possibly corrected*).
   Results has the chips **Printed details written on** and **Corrected by hand**.
7. **The owner's template** `mbdl0012332`, the version for this check (kept ready in
   `%APPDATA%\CRATOR\template-backups\mbdl0012332 with printed details (for the build after 2.3.2)`): its four
   printed boxes became one zone **Printed details** (`z_printed`, AI,
   printed), rect `[0, 140, 1290, 220]`, values `Participant_Name_Printed [11, 218, 849, 64]`, `Class_Printed [13, 294,
   106, 59]`, `Section_Printed [139, 294, 106, 59]`, `Parent_name_Printed [860, 187, 430, 69]` (label `Parent:`), the
   printed paper type left out (`ignore [[1060, 250, 230, 50]]`); its saved column order follows his renames, with
   `Parent_name_Printed` after the student's name. `School_Name_Printed` and `Serial_No_Printed` stay offline zones of
   their own, not checked. **Not his live template yet**: his installed 2.3.2 keeps `printed` but does not act on it,
   so it would read the zone with AI (on every sheet with "As set in the template", and on every sheet sent to AI) and
   keep "Parent:" in the offline parent's name (checked with 2.3.2's code). His live template is his own from before
   (backup `mbdl0012332 before printed details (11 Nov 2026)`, every printed box offline) with only its column order
   fixed (his renames in place, `Parent_name_Printed` after the student's name). The printed version replaces it once
   a build with this ADR is installed.
8. **The drawer's rename fix** (found on his template; `Update_this.md` item 36): a column renamed in the drawer keeps
   its place and title in the order saved for the template (`model.renamedColumns`, `withRenamedColumns`,
   `DrawerEditor.update`).

## Measurements (owner's EBDL002 and EBDL004, 4,391 aligned sheets, scratchpad only)

- **Where students write.** Corrections beside the name, above the print (often struck through), above the parent's
  line (a first name, a surname, a whole name), a few sheets not printed at all and filled in by hand. The zone
  first started at the parent's line (y 186): AI's crop (2 % padding) cut off a correction written above it, so it
  starts at y 140. The school's name never reaches past x 758 on these sheets, but its zone does (x 1194), so writing
  above the parent's line inside it is seen only by AI.
- **Struck words.** Print's longest middle-band run: at most 1.8 times its height (a W, an M); the struck words 2.3 to
  8.9. The rule alone added exactly the three corrections missed before (EBDL004 0738, 0908, 0912) and no other sheet.
- **Other zones.** Counted before, pen inside the barcode (the scanner's colour fringes), circles round the printed
  paper type, the school's thin print (grey, like pencil) marked 126 more sheets; all 126 were looked at: no correction.
- **Result.** EBDL002: 75 of 1,967 marked (3.8 %); EBDL004: 138 of 2,424 (5.7 %). All 67 corrections found by eye
  (21 and 46, unprinted sheets filled in by hand included) are among them. Before the strike rule and the zone's new
  top: 193 and 141 marked, three corrections missed.
- **End to end** (private agent, offline only, AI blocked): marked sheets exactly the evaluation's; no `Parent:` left
  in a reading and none in the student's name; every other value identical to the run before the zone's change (0 of
  about 300,000 cells); the run's own copy of the template holds its picture, so Results' re-reads check the same way.

## Consequences

- AI is asked about printed details on about 4-6 % of sheets. Reading them with AI on every sheet was considered on
  the owner's question: about 10-15 % more per AI request (an estimate, not measured: the zone joins the request's
  picture), a full request for a sheet that would not otherwise go, no gain on clean sheets (the print is the owner's
  own data, read reliably offline), and a risk of silent changes (AI "fixing" a spelling, a note taken for a
  correction) on the 95 % with nothing written. Its one gain would be the rare correction the check misses. Kept as
  built.
- **Limits.** Black pen written exactly over the print, as tall and as heavy as it, without striking it; black-pen
  writing above the parent's line that stays inside the school's zone and strikes nothing; the school's name and the
  serial number are not checked. A note or a teacher's mark near the details sends a sheet to AI, which then finds
  nothing corrected (a cheap false alarm).
- **Not yet seen with the real AI**: tests use a stand-in, by the rule that tests never use the AI key. The owner can
  try it on EBDL004's 138 marked sheets (about ₹6 at once, half in a Google batch).
- A corrected value is what the student wrote, in the student's spelling and case.

## Verification

- `tests/test_printed_details.py` (38): the check on synthetic sheets (print alone, red labels, pencil, blue pen,
  black pen beside, after a gap, where nothing is printed, a struck word, the template's print and other zones and
  areas, pen in another zone, two printed lines, specks), labels, the template's rules, planning, the request and the
  answer, merging, the Correction column, orange cells, the layout, and through the agent with a stand-in AI: only the
  sheet written on goes, its correction is listed, the sheet is OK, verifying and editing keep the correction, typing
  the print back removes it.
- `web/tests/CorrectionNote.test.ts` (2), `web/tests/RenamedColumns.test.ts` (2), `web/tests/ResultColumns.test.ts`
  (Correction); web tests 9 + 44 passed, `tsc` clean; Guide check clean (16 chapters, 645 ids).
- The related Python suites (handwriting, AI pass, Google batch, layout, results, export, runstore, bundles) passed,
  and the full suite on the final code (no failure; about 11,660 tests, 9 skipped). The first full run found a race
  in `test_ai_batch` (the part's "full" saved before the batch's message; 2 of 8 runs failed at the commit before
  too): the test now waits for both, 10 of 10 passed.
- Headless browser on a private agent (AI blocked, a copy of his template, the offline EBDL004 run), 14 checks: the
  drawer shows the tick on and "Parent:" under Parent_name_Printed only; Results lists 138 sheets under **Printed
  details written on**, each named *4 printed details written on*, the sheet panel *Written on by hand, possibly
  corrected*; nothing sent to AI; the template copy unchanged.
