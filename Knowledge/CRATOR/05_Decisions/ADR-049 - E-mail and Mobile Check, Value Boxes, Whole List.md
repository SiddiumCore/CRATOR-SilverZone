---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-08
tags: [crator, decision/adr, handwriting, ai, offline, results, ui, format-check]
---

# ADR-049: An e-mail address and a mobile number are checked; a box for each value lets a contact band be read offline first; Results lists every sheet

- Status: built and tested in source on 8 November 2026 (owner's list of that day). Items 1-3 to be ported to the main
  CRATOR, item 1 with the check offered rather than ticked (see `Update_this.md` items 26-28); item 4 (the
  Handwriting To Check column) and the change to the owner's template are SilverZone only.
- Builds on [[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]] and
  [[Knowledge/CRATOR/05_Decisions/ADR-042 - AI Key in Settings and Unsure-only AI|ADR-042]] (unsure sheets to AI);
  [[Knowledge/CRATOR/05_Decisions/ADR-048 - Final Answers Without Review|ADR-048]] (nobody reviews the answers).

## Context

- **E-mail addresses written past their box.** Owner, 8 November 2026: "Sometimes students write the email downwards
  of the box because @gmail doesn't come in the box." He wanted the offline reader first ("it saves cost") and AI only
  where needed. Measured on MBDL001 (2,727 sheets, his template `mbdl0012332`): the address continues on a line below
  its box (".COM", "GMAIL.COM") or to the right under the printed WHATSAPP USERNAME label; mobile numbers run past the
  right end of their box, which ends at the page edge. The offline reader reads only the box, so it returned "…@gma"
  or a 9-digit number, often confidently: no flag, and with no review (ADR-048) it would have gone out wrong.
- **What the owner chose** ("B, I liked this idea, plus the format check"): a format check that comes with the
  kind of text chosen in the drawer ("when the user selects it, the format check comes with it"); a mobile number of
  10 digits, or 12 "because people could write 91"; the contact band read value by value offline, and only the
  values that fail sent to AI with the picture of the whole band; what AI cannot read either flagged "and a column in
  the excel too, so that later the team can fix the few remaining"; the check put in his template "don't wait for me
  to click it". For the main CRATOR: "selectable … better yet, ask if they wanna flag on this or not".
- **"The list shows 400 of the rest. Why?"** The Results table built every row it showed (60 columns: 2,727 sheets are
  160,000 cells), so it stopped at 400 and asked for a filter; J/K stopped at row 400. Owner: "what if we dynamically
  load? How does Windows do it without hanging?" — "Yes build it".

## Decision

1. **Kind of text and its check** (`src/generic/fields.py`, `src/generic/value_checks.py`). Every handwriting box has
   a kind (`charset`; for a box set to AI it was ignored before): Name, **Mobile number** (new, read as digits),
   Number, E-mail address, Letters and digits, Any text. A kind with a form (`CHECKED_KINDS`: email, mobile) carries
   `check: true` (stored only when on). A checked value not in its form is flagged `hw_format` ("Not an e-mail
   address: …", "Not a mobile number: …"): an address is `name@domain.tld` (spaces ignored, no `..`); a mobile is 10
   digits starting 6-9 (a "+" before them too), 12 with 91 in front (+91 too), or 11 with a 0 in front. A blank, a dash
   and NA / N/A / NIL / NONE / NO are never flagged. The check is worked out where a batch's flags are
   (`runstore.load_run`, after the handwriting values, before corrections: a corrected value is never flagged), and
   in the drawer's test (`review.read_test_handwriting`), so it reads the value as it stands whoever read it.
   `hw_format` counts as unsure (`handwriting_plan.unsure_columns`): it goes to AI with the unsure sheets (manual or
   after the batch), and an AI answer still not in its form stays flagged. Results: filter **Not an e-mail or
   mobile**. The drawer and the designer show Kind of text for both engines; choosing E-mail address or Mobile number
   ticks the check (SilverZone; the main CRATOR offers it unticked, as a question).
2. **A box for each value** (`fields.normalize_zone`, `handwriting_plan.readable_offline`/`as_offline_zone`, drawer).
   A zone set to AI that holds several values may give each value its own box (`outputs[].rect`, which must lie
   inside the zone) and its own kind and check. With a box for every value the zone is readable offline: Offline
   only and "Send unsure sheets to AI" read each value's box offline; AI (as set in the template, or for the unsure
   values) reads the whole zone, so it sees the writing that ran past a value's box. The drawer draws a value's box
   with **Draw its box** (a press over the zone draws instead of moving it; the box is clipped to the zone; Esc
   stops); value boxes move with the zone and the zone cannot be resized smaller than them.
3. **Results lists every sheet** (`web/src/lib/virtualRows.ts`, `ResultsPage.tsx`). The first 400 rows load at once,
   the rest in blocks of 2,000 behind them (a list read again after an edit is swapped whole, so it neither shrinks
   nor jumps); lists over 300 rows draw only the rows in view plus 15 either side, with spacer rows standing in for the
   others (as Explorer's details view). Rows of a long list have one height (36 px) and are measured as drawn: a
   0.3 px error per row put the drawn rows 800 px away from the view by row 2,700 (a web font loading after the first
   measure did that). Invisible sizer rows hold each column's longest value (mono font: longest is widest), so columns
   keep their widths while scrolling. J/K scroll by arithmetic; select-all, ticks and Shift ranges cover the whole list.
4. **Handwriting To Check** (SilverZone, `src/generic/export.py`): for a template with handwriting or ICR zones, the
   result files end with this column: the zone values of the sheet still flagged (after AI when used), in column
   order; blank when none. Last, so no column the ERP reads moves.
5. **The owner's template** (`mbdl0012332`, "Final_Template"): its four one-value AI boxes became one "Contact
   details" box set to AI, `[14, 1482, 1276, 168]` (down to the participant boxes, right to the scan's edge), each value
   keeping the box he drew; Mobile_Number kind Mobile number and Email_ID kind E-mail address, both checked;
   Parent's_Name and Whatsapp Username Any text (as before: the "name" kind turned the slash between two parents'
   names into a letter). AI instructions for the e-mail ("may continue on the line below its box … give all of it as
   one address"), the mobile ("exactly as written: do not add a country code") and WhatsApp ("not the end of an e-mail
   address written under that label"). Result columns unchanged. Backup: `%APPDATA%\CRATOR\template-backups\mbdl0012332
   before the contact box (8 Nov 2026)`. The installed 2.3.1 does not know value boxes: with it, Offline only would
   leave the contact columns blank; use the source agent until 2.3.2.

## Validation (real data only in the session scratchpad)

- **Offline readings of MBDL001's four contact boxes** with each kind against "text": mobile 2,418 written, 242 not a
  mobile (93 of them confident readings, silently wrong before); e-mail 1,685 written, 289 not an address (34
  confident). Looked at by eye: all 24 ten-digit numbers failing only the 6-9 rule (23 misread first digits, 1 written
  that way), 30 of the 93 confident mobiles (digits past the box, misreads, numbers written with 9 or 11 digits), all
  34 confident e-mails (the address continued below its box, no domain written, a name or number in the box), 40
  passing e-mails (no false flag; a wrong letter inside a well-formed address cannot be caught). "mobile" reads digits
  better than "text" ("98112233a9" → 9811223399); "name" for the parent's name was mixed (slashes) and was not used.
- **Gemini on 40 sheets** (owner allowed it; 119 requests): the whole contact box against the four separate boxes:
  not a mobile 5 vs 7, not an address 6 vs 7; of 11 differences by eye, 3 better (the e-mail's second line, a letter past
  the page edge, a digit past the box), 1 worse (AI added "91" to "+9822334455": the mobile instruction now forbids it,
  rechecked: 9822334455), the rest letter-level noise either way.
- **End to end on the private agent** (60 MBDL001 sheets, the converted template, Offline only + automatic AI pass):
  read in 4 s, AI pass started by itself (59 sheets, 134 values replaced, 16 s), result files rewritten; 16 sheets
  list Handwriting To Check: mobiles written with 8-9 digits, addresses written without a domain, a name or number in
  the e-mail box, two erased e-mail boxes AI was unsure of. All right by eye.
- **Browser** (headless Edge, private agent): Results on the 2,727-sheet batch (first rows 0.3 s, all 0.6 s; 36 rows
  drawn; widths of 69 columns unchanged top to bottom; last sheet reached and in view; J/K 40-60 rows; select all "2,727
  selected", rows drawn later ticked; filter and reason of the new flag): 16 checks. Drawer: 23 checks (kinds and checks
  of the four values, Redraw, Esc, clipping, moving the zone moves its value boxes, undo, kind change, remove and draw
  again, save keeps boxes/kinds/checks, one-value kind). Designer: kind for an AI box, the check. Process: the contact
  box is read on this computer, nothing left blank.
- **Tests:** `tests/test_value_checks.py` (74: forms, blanks, template model, value boxes, plan, mobile as digits,
  designer, a batch, result files, the AI pass end to end with a stand-in worker, the drawer's test reading),
  `web/tests/VirtualRows.test.ts` (8), updated `test_handwriting_choice`, `test_handwriting_offline`,
  `test_current_omr_samples`. Full suite 11,550 passed (9 skipped, 2 expected failures); web tests 9 + 25; `tsc`
  clean; Guide check clean (16 chapters, 642 ids, 72 screenshots).

## Consequences

- For MBDL001 the offline reader is unsure of most kids' handwriting (parent's name 1,671 of 2,726, e-mail 1,553), so
  "Send unsure sheets to AI" still sends most sheets of such a batch to AI; the check adds the confident wrong
  readings (about 130 here) that went out unflagged before.
- A value written wrong (a 9-digit mobile, an address without a domain) stays flagged after AI: only the team can
  decide. Letter-level misreads inside a well-formed address are not caught by any check.
- Older templates are unchanged: no kind on an AI box, no check, no value boxes, so no new flags.

## Related

`src/generic/value_checks.py`, `fields.py`, `handwriting_plan.py`, `handwriting_local.py`, `runstore.py`,
`review.py`, `export.py`, `assemble.py`, `src/design/model.py`, `layout.py`, `compile.py`; `web/src/lib/textKinds.ts`,
`virtualRows.ts`, `editor/Inspector.tsx`, `DrawerEditor.tsx`, `EditorCanvas.tsx`, `designer/Inspector.tsx`,
`pages/ResultsPage.tsx`; Guide: drawer (Kind of text and the e-mail and mobile check; Several values: a box for each
value), process, results (Long lists; Read only unsure handwriting with AI; filters), reference, designer, settings,
troubleshooting.
