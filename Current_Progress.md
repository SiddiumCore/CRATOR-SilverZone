# CRATOR current handoff

Last updated: 26 October 2026 (**Mac 2.1.0 published** 26 October 2026, 02:57 IST, beside Windows 2.1.0 in v2.1.0; the website's Mac download switched to 2.1.0 and deployed the same morning; earlier: the inspection fixes of 24 to 25 October 2026 are committed and pushed to `launch` as `3f7368f` (source, tests, notes) and `ccf3f41` (UI build); the reading validation's P1 and P4 as `8d6f476`; **Windows 2.1.0 published** 26 October 2026, 00:01 IST, from `2171114` (version 2.1.0, the new app icon, new launcher))  
Canonical version: `2.1.0`, **published for Windows and Mac** on 26 October 2026 (Windows 00:01 IST, Mac 02:57 IST; public `SiddiumCore/CRATOR-releases` v2.1.0)
Source state: branch `launch` = GitHub `origin/launch`; generic platform plus licensing, integrity, v2 launcher/updater, lifetime licence and the self-serve demo with contact details. Release facts below; build and gate evidence in [[Knowledge/CRATOR/03_Architecture/Release Build|Release Build]]. Older Windows 1.2.0 and Mac parity records below are historical.
Application identity: `crator-omr` / `CRATOR`

Read this file first when continuing the project. It contains the current design, required behavior, release contract, and owner decisions. `Full_History_progress_Do_Not_delete.md` is the preserved detailed archive; consult it only when investigating an old decision. Do not append repetitive session logs here—edit the relevant current section instead.

## In-house (SilverZone) edition (27 October 2026) — read this first

- **Open incident, 26 December 2026 (continue here):** "Packing 0/280,918" on the office PC; fixed in 2.8.1 (published); the
  office PC still has to update and send the batch. Everything known and the next steps: [[Knowledge/CRATOR/06_Challenges/Packing Stalled at 0 on a Very Large Batch|Packing stalled at 0]].
- **Planned, not started (26 December 2026):** [[Knowledge/CRATOR/01_Current/Next Update - Several Inputs, NAS Destination|Next update: several inputs, a NAS destination]]. Ask the owner its six questions first.
- **What this folder is.** The owner's in-house edition of CRATOR for SilverZone, copied from the product on
  27 October 2026 and now a separate project: `origin` = private `https://github.com/SiddiumCore/CRATOR-SilverZone`
  (branch `launch`); the link to `SiddiumCore/OMR` was removed the same day ([[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]). Do not push to the product
  repository, publish to `SiddiumCore/CRATOR-releases` or touch the website from here. The product facts below are
  history up to the copy.
- **Answers decided by the program.** Second mark **Decide** (default) answers every single-answer bubble question by
  the team's workbook `OMR_Junior_Senior_Decision_Workbook_Final.xlsx` (Decision Review, Final Decision) and the
  owner's answers (a fill beside a dot, slash, drawn circle or curve: fill only; a lone dot counts), with no review
  flags ([[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]], `src/engine/decide.py`). Ordinary
  rows read exactly as before; the positions of a code combined into one value (roll number, date) keep the ordinary
  reading. A template saved with another Second mark keeps it (the owner's "Testing it now" is on Ignore it).
  **The marking rules as they are now: [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]** (22 December 2026): a crossed-out answer does not count beside one that
  is not crossed, a clearly lighter mark does not count beside a darker one, a tick's tail is no answer.
- **Error column.** CSV, Excel and Access get `Error` after the template's columns: 1 for an error sheet (unreadable,
  markers not found, alignment unsure; owner's choice of 27 October 2026; from 2.8.0 also a sheet printed on another form,
  [[Knowledge/CRATOR/05_Decisions/ADR-073 - A Sheet of Another Form Is an Error, a Warning Before the Run|ADR-073]]), its bubble answers blank; 0 otherwise.
- **Builds.** Production builds write `LICENSING = "off"` (no key, no activation, nothing sent to the licence server);
  the updater and `Publish-CRATOR.ps1` use only `SiddiumCore/CRATOR-SilverZone`. 2.2.0 published there on
  29 October 2026; 2.3.0 published there on 2 November 2026 (12:10 IST) and 2.3.1, the latest, the same day
  (13:29 IST; the build bullets below); 2.3.2, the latest, on 9 November 2026 (20:53 IST). 2.3.3 is the version
  installed on the owner's office PC (ADR-056); 2.4.0 published on 16 November 2026 (build
  `2.4.0-5894717-20261115T222334Z`); 2.5.0 published on 23 November 2026, 15:31 IST (build
  `2.5.0-4c93cb9-20261123T090708Z`, the Access file as a Jet 4 `.mdb`; the morning's `2.5.0-51c053a-20261123T002610Z`
  superseded, never signed); 2.5.1 published on 24 November 2026, 00:27 IST (build `2.5.1-8c4b87e-20261123T182205Z`);
  2.6.0 published on 29 November 2026, 18:09 IST (build `2.6.0-9def441-20261129T112435Z`; the ZIP, the Setup and
  `release.json` equal to GitHub's digests, the signature verified); 2.6.1 published on 1 December 2026, 12:33 IST
  (build `2.6.1-80df6b7-20261201T012956Z`, tag `v2.6.1` on `967b742`); 2.6.2 published on 6 December 2026, 18:46 IST (build
  `2.6.2-dffd3e1-20261206T102808Z`, tag on `378da78`); 2.6.3 compiled on 9 December 2026 (build
  `2.6.3-d5e10a9-20261209T061204Z`) and published the same day; 2.7.0 published on 23 December 2026, 04:48 IST (build
  `2.7.0-495592e-20261222T222200Z`, tag `v2.7.0` on `39e490d`); 2.8.0 published the same day, 09:05 IST (build
  `2.8.0-27721b4-20261223T030915Z`, tag `v2.8.0` on `63f3643`); **2.8.1 published on 26 December 2026, 22:23 IST** (build
  `2.8.1-aa3200b-20261226T162843Z`, tag `v2.8.1` on `615c2c7`): the packing of very large Google batches ([[Knowledge/CRATOR/05_Decisions/ADR-074 - Packing Goes On, Little Memory, Says Why It Stops|ADR-074]]).
- **Evidence (27 October 2026).** Owner's real batches EBSR002, EBSR125, RBSR018 old against new, every changed answer
  looked at: review pile 276/135/64 to 67/55/18 sheets (left: unread barcodes, doubtful paper types); Flag if strong and
  Ignore it read all 3,991 sheet reads exactly as before. Synthetic bench (34 workbook cases plus 9 owner/real-sheet
  cases): 2,986 of 3,000 rows on normal, harsh and shifted scans. Speed (`tools/bench_speed.py`, EBSR002): reading
  11-16% slower, accepted by the owner. Full suite: 11,378 tests, no failures.
  Pending: the owner's own test in the app, then the first build (version number to choose).
- **Owner's list of 1 November 2026 (after testing 2.2.0 on MBDL001).** Built and tested in source, committed on
  `launch`; the porting guide for the main CRATOR is `Update_this.md` (repository root; items 1-12 except the
  SilverZone-only Decide rule). Drawer: items move/resize with any tool, Alt draws, no overlaps except image crops and
  handwriting boxes, linked width/height, Snap keeps the bubble size. AI: key pasted in Settings (masked, eye), newest of
  stored key and key file wins, "Add an AI key" pop-up wherever AI is chosen, blank-box rule and instructions for AI
  ([[Knowledge/CRATOR/05_Decisions/ADR-042 - AI Key in Settings and Unsure-only AI|ADR-042]]). Process: send only unsure
  sheets to AI (optionally automatic after the batch), ask before replacing any results with a "Name (2)" folder offered.
  Offline handwriting grows into the bubble workers' CPU once they are done (EBSR002: 30.8 to 27.5 s). Result columns
  follow the drawer's Layers order; Results can reorder them (batch, and the template by default). Markers: crop check
  folds line angles, a corner matched on a filled bubble is repaired when the print confirms it (MBDL001: 386 to 1 error
  sheets; [[Knowledge/CRATOR/05_Decisions/ADR-041 - Marker Repair and Upright Crop Check|ADR-041]]). Decide: three or more
  marks at least half as dark as the darkest all count (ADR-040; replaced on 22 December 2026, ADR-072). Auto-detect circle size left as it is (owner).
- **Owner's second list of 1 November 2026 (after making a template and running MBDL001)** (`Update_this.md` items
  13-18; [[Knowledge/CRATOR/05_Decisions/ADR-043 - Empty Printed Box and Keyboard Review|ADR-043]]). A blank box drawn
  taller than its printed box is blank, not unclear (offline: MBDL001 2,146 boxes; the unsure-AI pass clears a blank AI
  is sure of). Drawer: Layers in any order by dragging or Alt+Up/Down (`layerOrder`; result columns follow; ⓘ explains
  the columns); the inspector's link centred. Results: Enter steps through a sheet's problems then to the next sheet,
  an answer's key picks it and moves on; OK sheets open on the whole page. Settings' Updates toggle uses the app's
  switch. "Add value" answered (several AI columns from one box; offline reads one line).
- **Third round, same day** (`Update_this.md` item 19): a lone dash, printed or drawn for "none", reads as "-" without
  a flag (offline and the AI prompt; MBDL001: 376 boxes, 285 of them a printed section dash); AI's sure blank also
  clears an offline mark of up to 2 characters (an empty box read as "i"). Offline, print showing through cannot be
  told from faint writing, so such a box stays flagged until AI or a person looks.
- **Intelligence switch (SilverZone only, not in `Update_this.md`; 2 November 2026)**: a Decide template's sheets are
  read both ways in one pass (the standard "Flag if strong" reading and the marking rules); Results shows the standard
  reading until **Intelligence** is turned on (kept with the batch; the review, counts and grading follow it); the
  result files hold both as `normal|intelligent` (`AB|B`, `B|B`, `|B`), Status from the standard reading
  ([[Knowledge/CRATOR/05_Decisions/ADR-044 - Intelligence Switch|ADR-044]]). Proven equal to the previous Decide and
  Flag-if-strong runs on 7,584 of the owner's sheets; +1-2% reading time.
- **Build 2.3.0 (2 November 2026; owner: "make the installer and everything").** Compiled unsigned from `b75be87`
  (`build_release.ps1 -Production -Unsigned -Version 2.3.0`; build `2.3.0-b75be87-20261101T193322Z`, Nuitka 9 min
  10 s; `dist/nuitka/package-2.3.0`, 559 MB). Pre-signing check of the payload in a private folder (scratch scripts;
  real scans only read, outputs deleted): both self-tests, health 2.3.0 with `integrity: ok`; the bundled samples,
  EBSR002 (1,289, "Testing it now") and MBDL001 (2,727, "Final_Template"), every handwriting box offline, through the
  packaged app and through the source: bubbles, codes, Status and the `normal|intelligent` cells equal cell for cell;
  the Intelligence switch through the packaged agent: to review 580 to 46 (MBDL001) and 276 to 67 (EBSR002), back when
  off; handwriting equal except the order of "possibly crossed out" notes in 45 MBDL001 cells, now fixed in source
  (`Update_this.md` item 20; that package does not have it). Source version bumped to 2.3.0.
  Microsoft Defender's definitions of 1 November 2026 then detected the frozen launcher as
  `Program:Win32/Contebrew.A!ml` and removed the package's root `CRATOR.exe`; the owner allowed it on this PC
  ([[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]]: other PCs still need the Microsoft report).
  **Rebuilt and ready to sign:** build `2.3.0-b82c1de-20261101T201630Z` from `b82c1de` (item 20 and the version
  bump; Nuitka 8 min 15 s; the old build's `pending-signature.json` renamed `.superseded.json`). Full suite 11,405
  passed (9 skipped, 2 expected failures) plus the 42 native-launcher tests on their own. Final check, the whole
  package zipped, installed in a temporary folder and started through the root launcher as `Publish-CRATOR.ps1`'s
  smoke test does (no Defender detection): self-tests 14 + 8, healthy in 1.6 s with `integrity: ok`, the three
  pages; the samples, EBSR002 and MBDL001 with handwriting Offline only through it and through an isolated source
  agent: **0 cells differ** (MBDL001: 380 dashes read as "-"); the Intelligence switch on and off through the
  packaged agent. **Published:** the owner signed it with `build\nuitka\Publish-CRATOR.ps1` (12:02 IST; its smoke
  test: self-tests 14 + 8, `integrity: ok`) and published v2.3.0 at 12:10 IST: `CRATOR-Setup-2.3.0-win-x64.exe`
  199,396,679 bytes, SHA-256 `7013bf29b60e05a995dafae79c14b17f256f34eff99d7f8b5cf55dbf8d178d09`;
  `CRATOR-2.3.0-win-x64.zip` = `CRATOR.zip` 230,382,213 bytes, SHA-256
  `bf0553a57ca8125358d50fbab2967311a451bbdcc1351e6bda3177718ec714ef`.
- **One marker search per sheet (2 November 2026, after 2.3.0; ported from the main CRATOR).** CRATOR's
  old-against-new check of its port of item 11 found that every marker-repair attempt searched the page again, even
  when there was no repair to try: a batch read with a template that does not fit it (every sheet refused, EBSR002
  with olympiad-50) read 29-32% slower than before item 11. CRATOR's patch (`eae8f1e`, `eb6ae00`) is ported unchanged
  as `ac79c86` ([[Knowledge/CRATOR/05_Decisions/ADR-041 - Marker Repair and Upright Crop Check|ADR-041]]).
  Checked (owner: "Yes, run all now"):
  - Tests: the three marker test files (36 tests) and the full suite (11,448 passed, 9 skipped, 2 expected failures,
    the native-launcher tests included).
  - Old against new on 22 batch/template groups of the owner's batches: all 13,569 sheet records and 5,429
    handwriting rows are equal.
  - Speed: EBSR002 with olympiad-50 is 40-44% faster, back to its speed before item 11 (within 0.4%). The owner's
    template and the repairs case are unchanged (-0.25% to +0.66%).
  - The fitting template's 2.3-4.9% below 2.2.0's source comes from the Intelligence switch (bisect; ADR-044 had
    +1-2%).
  - Owner, after the question: build 2.3.1 with it once the checks pass.
- **Build 2.3.1 (2 November 2026; owner: "Yes, build 2.3.1 after checks").** Version bump `6c39330` (`agent/version.py`,
  the smoke scripts' `ExpectedVersion`). Compiled unsigned (`build_release.ps1 -Production -Unsigned -Version 2.3.1`;
  build `2.3.1-6c39330-20261102T073518Z`, Nuitka 7 min 58 s; `dist/nuitka/package-2.3.1`). The root launcher is the
  pinned one (SHA-256 `99f911ac...a49162`).
  - Pre-signing check (scratch scripts; real scans only read, outputs deleted): the whole package was zipped,
    installed in a temporary folder and started through the root launcher, as `Publish-CRATOR.ps1`'s smoke test does.
    No Defender detection. Self-tests 14 + 8 passed; healthy in 1.5 s with `integrity: ok`; the three pages load.
  - Read through it and through an isolated source agent, **0 cells differ** on four batches: the samples, EBSR002
    and MBDL001 with handwriting Offline only, and EBSR002 with olympiad-50 (all 1,289 sheets refused, 3.2 s).
  - The Intelligence switch through the packaged agent: EBSR002 to review 1,240 to 1,234, MBDL001 2,478 to 2,428,
    back when off.
  - **Published:** the four commits were pushed first (owner: "push"), so the tag `v2.3.1` is on `cc0c0a2`. The owner
    signed with `build\nuitka\Publish-CRATOR.ps1` (13:25 IST; its smoke test: self-tests 14 + 8, `integrity: ok`) and
    published v2.3.1 at 13:29 IST, marked Latest: `CRATOR-Setup-2.3.1-win-x64.exe` 199,400,208 bytes, SHA-256
    `32ea82158d3801ad8f67d192c7753fb590e55fa00d9a96b250c19d1aa7ef32ff`; `CRATOR-2.3.1-win-x64.zip` = `CRATOR.zip`
    230,385,713 bytes, SHA-256 `5cfdb8545fb3f5074201c73479851d52b7402298e4ca616ce8793b43cf7037dd`.

- **Owner's list of 4 November 2026 (after testing 2.3.1 on MBDL001).** Built and tested in source; the owner tests it
  next, then 2.3.2 is built and pushed.
  - **Result files with one reading** (SilverZone only; ADR-044 amendment): CSV, Excel and Access hold the reading the
    Results **Intelligence** switch shows, one answer per cell, no `|`, with that reading's Status, Review Notes and
    colours; the Excel Run info says which (*Answers*). New batches open with Intelligence **on**; switching writes
    the files again (a file open in Excel is named). Batches read before keep their switch (off).
  - **Save readings** (SilverZone only): Results top bar, check boxes for the answers (Intelligent, Standard) and the
    files (Excel, CSV); new files `<batch> - Intelligent - <date time>.xlsx` etc.; the result files are not touched.
  - **Light marks with Decide** is no longer greyed out (SilverZone only): it was always applied to codes and the
    standard reading; a line under the levels says so.
  - **"Flag unclear or double marks for review"** on each bubble block, on by default (`Update_this.md` item 21;
    [[Knowledge/CRATOR/05_Decisions/ADR-045 - Field Review Flag and Unclear-mark Sensitivity 10|ADR-045]]): off for a
    paper type the barcode also gives. MBDL001 with Intelligence on: 46 sheets to review → 20 (all unread barcodes).
  - **Unclear-mark sensitivity 10 by default** (item 22): new templates, Use defaults and the built-ins; a saved
    template keeps its value (the owner's six hold 8). MBDL001 standard reading: 579 → 706 sheets to review (684 with
    the paper type unflagged).
  - **Plain words** for Light marks and Unclear-mark sensitivity (item 23), kept both (owner: "Keep it with more clear
    wording").
  - Owner's answers: grading is always done by the ERP; the developers should take the paper type from the barcode
    column (read on 2,706 of 2,727 MBDL001 sheets).
- **Second round, 4 November 2026 evening (after the owner tested the above)**
  ([[Knowledge/CRATOR/05_Decisions/ADR-046 - Reading Inside the Printed Circle|ADR-046]]; `Update_this.md` items
  24-25; item 22 withdrawn). Backup first: branch and tag `backup-2026-11-04-before-bubble-fix` (`3a96791`), a git
  bundle and the owner's templates in `D:\AI_Models\OMR_SILVERZONE\backups`.
  - **Drawer templates read inside the printed circle** (the box is 1.38-1.44x the circle): a disc of 0.30 of the
    box; distances / 2.9; nothing the box counted is dropped silently (flagged instead).
  - **Intelligence on:** a second mark the rules leave out though nearly as dark as their answer is flagged with
    their answer (MBDL0010012 Q6, Q12); rows the rules cannot judge (Absent, streams) keep their flags; a filled
    Absent bubble is read (it compared with itself and passed as blank).
  - **Intelligence off:** every visible faint mark (erasure, smudge, dot) beside an answer or in a blank question
    is "Unclear mark" (MBDL0010016); a blank question whose bubbles are alike is never unclear (MBDL0010013).
  - **Unclear-mark sensitivity back to 8** (10 flagged blank questions); the owner's MBDL template set to 8.
  - Old against new on MBDL001, EBSR002, EBSR125, RBSR018: intelligent answers changed 23 / 0 / 0 / 0 (2 Absent
    fills now read, 17 faint stream marks flagged, 4 Paper_Type unflagged by choice); to review with Intelligence on
    20 → 114, 67 → 84, 55 → 67, 18 → 37; with it off 642 → 1,619 (56% of MBDL sheets have a visible faint mark),
    276 → 511, 135 → 264, 64 → 165. Batch time +4%.
- **Third round, 4 November 2026 (after the owner tested the second with Intelligence on)** ([[Knowledge/CRATOR/05_Decisions/ADR-047 - Doubt Written Into the Answer|ADR-047]];
  SilverZone only, nothing for `Update_this.md` but "Do not port"). The team reviews in its ERP, which finds doubtful
  questions by the number of letters, so Decide now writes doubt into the answer:
  - a mark the rules leave out though nearly as dark as their answer is written with it (MBDL0010344 Q16 *BC*), and any
    drawn mark beside an answer that is not a solid fill (MBDL0011819 Q15 read *D*, now *BD*);
  - a cross counts: beside a filled answer *BC*, alone the answer (owner's choices), also an X drawn over a circle;
  - kept: the third-mark rule ("only real marks") and the lone-mark rule (an erased mark or dot alone is the answer).
  - Old against new, intelligent reading (standard unchanged): answers gaining a letter, all flagged, MBDL001 115 on
    88 sheets, EBSR002 26, EBSR125 14, RBSR018 10; MBDL001 to review with Intelligence on 71 → 108; batch time unchanged.
- **7 November 2026: no review any more** ([[Knowledge/CRATOR/05_Decisions/ADR-048 - Final Answers Without Review|ADR-048]]; replaces the third round before release). The owner drops
  the review in the ERP too ("only the sheets with no barcode and other will be done by the team"), so Decide's answers
  are final and unflagged:
  - a doubtful second mark (at least 0.6 as dark as the answer) counts when its pencil lines are sharp and stays out
    when smeared as an eraser leaves them (the smear test: 93% right on marks judged by eye, leaving each out in turn);
    pencil answers only (beside a pen-dark answer it stays out);
  - a cross beside another mark cancels its bubble (workbook); a lone cross is the answer; a crossed fill is a fill
    (the last replaced on 22 December 2026, ADR-072);
  - no flags on decided answers; no "many erased" flag (owner: no).
  - Old (`86157a2`) against new, every change looked at: MBDL001 41 (26 right, 5 wrong, 9 cannot be told), EBSR002 2,
    EBSR125 3, RBSR018 2; standard reading unchanged. MBDL001 to review 71 → 20 (spare sheets without barcodes);
    batch time unchanged.
  - 8 November: of two letters in pencil, a mark under 60% as dark as the other is left out (owner's "60% of the darkest",
    two letters only): MBDL001 24 answers changed (20 right, none made worse), EBSR002 1, EBSR125 3; MBDL0011819 Q15 reads B.
- **8 November 2026: e-mail and mobile check, a box for each value, the whole Results list** ([[Knowledge/CRATOR/05_Decisions/ADR-049 - E-mail and Mobile Check, Value Boxes, Whole List|ADR-049]]). Owner:
  students write the e-mail address past its box, read offline first to save cost; "the list shows 400 … how does
  Windows do it without hanging?":
  - a handwriting value whose kind is E-mail address or Mobile number is checked (choosing the kind ticks the check):
    an address `name@domain.tld`, a mobile 10 digits starting 6-9 or 12 with 91; a value not in its form is flagged
    `hw_format`, goes to AI with the unsure sheets, and stays flagged if AI's answer is not in its form either;
  - a box set to AI that holds several values may give each value its own box: then Offline only and "Send unsure
    sheets to AI" read each value offline, and AI reads the whole box (it sees the e-mail's second line);
  - result files end with `Handwriting To Check` (SilverZone): the values still flagged, for the team;
  - Results lists every sheet (the first 400 at once, the rest behind them; only the rows in view are drawn);
  - the owner's template `mbdl0012332` now has one "Contact details" box with his four value boxes, mobile and e-mail
    checked (backup in `%APPDATA%\CRATOR\template-backups`); use the source agent with it until 2.3.2.
  - MBDL001 offline: 242 of 2,418 mobiles and 289 of 1,685 addresses not in their form (93 and 34 of them confident
    readings, silently wrong before); every flag class looked at by eye. Gemini on 40 sheets (119 requests): the whole
    box reads the spills the separate boxes missed. End to end on 60 sheets with the automatic AI pass: 16 sheets left
    to the team, all right. Full suite 11,550 passed; web tests 9 + 25; Guide check clean.
- **8 November 2026 (evening): blank boxes, the long dash, and what AI costs a sheet** ([[Knowledge/CRATOR/05_Decisions/ADR-050 - Blank Boxes, Long Dash, AI Cost per Sheet|ADR-050]]).
  Owner, after reading MBDL001 offline: "Some of the fields are empty and still getting uncertain"; was the old way
  cheaper; test 1,000 sheets old against new for money and accuracy; the price of one sheet sent to AI:
  - blank boxes were "unclear" because faint scanner streaks counted as ink, and WhatsApp boxes "crossed out" because
    their printed box's right side passed the strike test: fixed (684 flags gone on MBDL001, each looked at; no reading
    changed on MBDL001, EBSR002, EBSR125, RBSR018); AI's long dash "—" counts as "none" and is written "-";
  - a sheet sent to AI costs about ₹0.040-0.045 (one picture, ~1,500 tokens in, 40-65 out); 1,000 sheets: old way 897
    sheets, ₹35.5, 145 wrong values not flagged; new way 913 sheets, ₹36.6, 56; AI for every sheet ₹45.1, 35;
  - owner: "get all its values from AI": a sheet sent now asks AI every value of its boxes set to AI and keeps AI's
    readings (sure values AI reads nothing in stay, flagged); its own real run on the same 1,000 sheets: ₹41.78
    (₹0.0458 a sheet), 41 wrong values not flagged, 103 flagged. Those 41 are not detected at all (both readers sure,
    the value in its form); a flag where the two readers disagree would catch 9 for 39 more values to check: offered,
    not built. 15 lakh sheets: about ₹58,000-69,000.
- **9 November 2026: Google batch at half price, readers disagree on mobile numbers, batch names** ([[Knowledge/CRATOR/05_Decisions/ADR-051 - Google Batch, Readers Disagree, Batch Names|ADR-051]]).
  Owner: "we make that option for mobile numbers and the rest we can handle with AI by default"; name the output;
  Google's batch "cuts the cost in half"; follow ZODO; "pings the google for batch results every two minutes ... and
  someone can manually ping too"; "scan multiple batches and wait in the results page". His answers: only the boxes set
  to AI, AI's number in the cell, files when AI is in, failures read now at full price.
  - built: Google batch (packing, parts of 250 sheets uploaded 4 at once, checks every 2 minutes, Check now, Cancel,
    Try again, restart without paying twice, Google's queue full waits, failures read now), the `hw_disagree` flag,
    batch names, the Results list's AI column, the review's strip, the Process choice (SilverZone default: Google batch);
  - real batches: 20 sheets in 4 min 10 s ($0.0048); 1,000 MBDL001 sheets: Google read them in under 3 minutes, $0.2427
    (₹0.023 a sheet), 34 wrong values not flagged (41 before), 14 readers-disagree flags (8 caught AI's mistake);
  - 15 lakh sheets in batches: about ₹34,000; about 75 GB of pictures to upload.
  - afternoon, after his 2,726-sheet run (7 minutes; "Sending" shown after the sheets were sent): each part starts at
    Google as soon as it is up, 1 MB upload blocks, checks every 30 s while Google reads, all parts that are in merged
    in one go; the list, the strip and Process show how far each batch is (sent, read by Google, in). 1,000 sheets:
    2 min 52 s (was 9 min 38 s during a backup).
- **Build 2.3.2 (9 November 2026; owner: "Yes do all, build the zip and exe and upload to the repository").**
  - Before the push: real readings quoted in docs and tests of the 31 unpushed commits (mobile numbers, a parent's
    name, e-mail and child's name, misread names) replaced with invented ones in every commit (`git filter-branch`
    over `origin/launch..launch`; the final files differ only in those values; none had been pushed); the Guide
    pictures `results-list`, `process-tour`, `process-output-panel` re-shot on the synthetic demo; version `bfb76a3`;
    34 commits pushed (no force).
  - Compiled unsigned: `build_release.ps1 -Production -Unsigned -Version 2.3.2 -ReleaseKeyId rel-2026a`; build
    `2.3.2-bfb76a3-20261109T142308Z`, Nuitka 8 min 55 s; `dist/nuitka/package-2.3.2`. The root launcher is the frozen
    one (`99f911ac...a49162`); Defender found nothing in the package. A first attempt stopped at `npm ci` because a
    Vite dev server of the Guide captures still held `esbuild.exe`.
  - Pre-signing check: the package installed in a temporary folder and started through the root launcher; self-tests
    14 + 8, `integrity: ok`, version and build right; packaged against source cell for cell, 0 cells differ, on the
    repository's `inputs` (2 sheets, olympiad-50), the EBSR fixtures (3), 200 EBSR002 sheets and 200 MBDL001 sheets
    with handwriting read offline (430 contact values).
  - **Published** (owner: "Please push it", then "Done"): the commits were pushed first, so the tag `v2.3.2` is on
    `1e394c9`. The owner signed with `rel-2026a` through `Publish-CRATOR.ps1` (its smoke test: self-tests 14 + 8,
    `integrity: ok`, healthy in 1.5 s) and published v2.3.2 at 20:53 IST, marked Latest:
    `CRATOR-Setup-2.3.2-win-x64.exe` 200,076,606 bytes, SHA-256 `5f4cc38c79f9dee1313c06217f1b8c2473fe3c3eab2699fcc4936cbbedef1d1e`; `CRATOR-2.3.2-win-x64.zip` = `CRATOR.zip`
    231,169,717 bytes, SHA-256 `386f1fe3380acd0f01cd11d2916d253c3d19d5b172aca4e749943446b763e523`; `release.json` and `release.json.sig`. The files on GitHub are the ones signed
    here (same SHA-256).
  - `Update_this.md` brought up to the main CRATOR (checked against its `bce0eaa`, 2.3.0): items 1-25 are in it; port
    items 26-30 and, of item 31, only the batch names and the readers-disagree flag (owner: the Google batch is "too
    much over complicated" for the main CRATOR; it stays here); a section on porting them (what the main has, its AI
    options unchanged, no new licence check, readers disagree, Mac, records), item 31 split into the two parts to port
    (behaviour, code, tests, Guide) and the batch kept for the record, release notes.
- **10 November 2026: every result column in any order and under any title; the Layers in step** ([[Knowledge/CRATOR/05_Decisions/ADR-052 - Result Columns in Any Order and Any Title|ADR-052]]).
  Owner: "If i want to reorder the file path column or the error column how can i do that? so that next time the csv
  or other files be in that order?", "Build it and include it in the Update_this.md", then "all the ouput columns are
  reorganisable and also renamable in the template edit and results, and there should be parity between the results
  and the layers ... a pop out layers button ... exactly like the results tab".
  - built: Results' Column order lists CRATOR's columns too (drag by handle, arrows, a title box per column, Usual
    places, Original titles), saved for the batch (`run.json` `resultLayout`, `resultTitles`) and, ticked, for the
    template, whose Layers then follow; the drawer's **Columns** opens the same dialog for the template; dragging a
    layer keeps a saved order (its columns move as a block, CRATOR's stay after the column they followed); a title
    changes only the files' header; Excel keeps Error a number and Status coloured wherever they stand;
  - with nothing moved or renamed every result file is as before; the next batches of a template come out its way;
  - `Update_this.md` item 32 (without Error and Handwriting To Check for the main CRATOR).
  - Not built into a release yet (2.3.2 does not have it).
- **10 November 2026, evening: the AI key pasted in Settings is saved; a template's sheet can be changed; one folder
  window and no extra tabs** ([[Knowledge/CRATOR/05_Decisions/ADR-053 - AI Key Saved, Template Sheet, One Window|ADR-053]]). Owner, after using 2.3.2 on the office PC: "i got an error
  when pasted api key ... objects of type bytes cannot be converted into unicode", "an option to chnage the reference
  sheet for a template", "No multiple open browser popus, they keep opening after cutting, why is pop up happening in
  background".
  - the key: pywin32 refuses bytes; it is saved as text, read back as UTF-16 and checked after saving;
  - **Change sheet** / **Add sheet** in the drawer: the scan is lined up by the template as a batch lines up a sheet,
    measured against the current picture (good / low / poor / none), shown until **Save** keeps it, **Put back the
    saved sheet**; the picture's rectangle always comes from the agent;
  - the popups were the folder windows (Browse): opened behind the browser from a background process, and called on
    the event loop, so a second click opened a second window when the first was closed. Now one at a time, off the
    loop, in front (an always-on-top owner), every Browse waits while one is open. Tabs: none after an update, a
    rollback or a restart; one agent per port (a second click builds nothing); a tab once CRATOR answers; none for the
    second click of a double click; after Exit the tab stays closed;
  - `Update_this.md` items 33-35 (the main CRATOR has the same code in each place).
  - Not built into a release yet.
- **11 November 2026: batches named after their bundles, shared CSV / Excel / Access folders, JPG copies on the Process
  screen** ([[Knowledge/CRATOR/05_Decisions/ADR-054 - Bundle Batches, Shared Output Folders, JPG Copies on Process|ADR-054]]). SilverZone only; at the owner's word not in `Update_this.md`. Owner: "the compress scans
  to jpg programmes will be in the mean process tab", "a folder will be created in output by the name of compressed
  files, in that each subfolder is automatically created from the input, workers should be automatically assigned",
  "CSV Excel and Access folders should automatically be created", names like `E2-E4_E8-E9_E15-E17_M3_M5-M7` from
  bundle folders such as `MBDL001`. Asked first; he chose shared folders, ask each time for the same batch again,
  refuse a folder that is not a bundle, and a compress-only choice.
  - `src/generic/bundles.py` names the batch (or says why not); `src/generic/result_files.py` says where its files
    are (`resultFiles: shared` in the record; older batches unchanged); `GET /api/batches/plan`; the run's
    `bundleLayout`, `batchName`, `compressJpg`; `compress/start` `bundleLayout`;
  - Process: **Read the sheets** / **Compress scans to JPG**, the batch name before Start, **Keep both** / **Replace
    it**, a **JPG copies** panel; Tools keeps only the file name check;
  - the Guide (Process, Getting started, Tools, Results, Reference, Settings, Troubleshooting) and five screenshots.
  - The owner's first run went into `Output\.crator.prev`: the Windows folder window returns the folder highlighted in
    its list, here a `.crator.prev` he had just deleted, and the run made it. Now CRATOR's own folders (`.crator*`, an
    output folder's Batches, CSV, Excel, Access, Compressed Files) are refused as output folders, said before Start.
  - During the browser check the built-in Olympiad template's AI handwriting box was read on the two repo sample
    sheets with the AI key of the repo's `gemini_config.json` (up to 12 requests; the UI's key stub does not stop a
    source agent). Reported to the owner; the check now runs with handwriting Off, a dummy key and no network.
  - Not built into a release yet.
- **11 November 2026: printed details a student wrote on** ([[Knowledge/CRATOR/05_Decisions/ADR-055 - Printed Details Corrected by Hand|ADR-055]]).
  SilverZone only; not in `Update_this.md` (of this day only the drawer's rename fix is: item 36). Owner: "students
  names are wrong, so they cut the names or rewrite it ... the Offline reader detects this ... So that the team can fix
  these issues"; name, class, section and the printed parent's name; pen and pencil; notes ignored.
  - `src/generic/printed_check.py` (new): pen or pencil, dark ink where nothing is printed, a word taller, thinner or
    struck through in a value's box; other zones and areas left out not looked at. A handwriting zone with a box for
    each value can be ticked **Printed details: check for corrections**; it is then read offline, never with AI; a
    value can have a printed label to leave out (`Parent:`).
  - **Final (owner, the same evening: "we could have just flagged the things which needs correction and showed it to
    the team ... please remove it so that the program doesn't bloat")**: no AI for printed details. A sheet written on
    gets 1 in the **Correction** column (0 otherwise, like Error; a number in Excel, the 1 orange), one note
    `pr_marked` that is not a problem (status unchanged, not in Handwriting To Check, which is for the handwriting, nor
    in the Review Notes; verify and edits keep it); Results' chip **Printed details written on**. The AI pass and the
    Google batch are as in 2.3.2.
  - Measured on EBDL002 / EBDL004 (4,391 sheets, by eye): 75 and 138 sheets marked (3.8 % and 5.7 %); all 67
    corrected sheets found are among them. The zone starts at y 140 (writing above the parent's line). A strike-through
    rule caught the three missed (0738, 0908, 0912); colour in other zones (barcode fringes, circles round "BB", the
    school's thin print) marked 126 sheets with no correction: not looked at now.
  - Before that, the same day: built with AI reading the sheets written on, and tested with his real key on the 213
    marked sheets (about $10): as first built a wrong value on 75 sheets; at best (`gemini-3.8-flash`, better rules)
    on 10-11, at about ₹0.25 a sheet. The team corrects them better and for nothing: AI removed. Real student names
    found in the new tests and docs (copied from readings) were replaced with invented ones before any push.
  - Checked without AI on all 4,411 sheets (private agent, offline, AI blocked) against the run before: 0 of 43,910
    values differ, the same 75 and 138 sheets marked, Correction 1 on exactly them, printed values never in Handwriting
    To Check; the unmarked sheets unchanged. Headless browser, 17 checks (the drawer's printed zone Offline and fixed,
    its values and labels; Results' chip 138, the note once, nothing sent to AI).
  - The owner's template `mbdl0012332` is live with its **Printed details** zone offline (he works with the source; the
    installed app only checks updates, and he exports the template). Kept in `template-backups`: his own from before,
    and the version read with AI.
  - The drawer: a renamed column kept its old name in the template's saved column order, so it moved to the end of the
    result files; fixed (`Update_this.md` item 36).
  - **Build 2.3.3**: the one to sign is `2.3.3-c209e1f-20261112T110727Z` (12 November 2026, with all the 12 November
    changes of ADR-055: the drawer's Test and printed details, the zone orange, In the result files on Results,
    Correction blank when not checked, areas left out inside a value's box, a teacher's red pen, writing 30 px after
    the print). Unsigned; pre-signing check passed (self-tests 14 + 8, integrity ok; package against source cell for
    cell on the inputs and 200 MBDL001, EBDL004, EBDL002 sheets and the same with Handwriting Off: 0 differ; EBSR left
    out, its template deleted from his app). The earlier builds (`6e73869`, `ffab1e4`, `5aa00ec`, `a9c0394`) are
    marked superseded. His Final_Template (`mbdl0012332`): the name box ends above the red labels. Pushed; waiting for
    the owner's signing (`Publish-CRATOR.ps1`).
- **14-16 November 2026: the owner's list of 14 November, SilverZone 2.4.0 (built 16 November, waiting for signing)**
  ([[Knowledge/CRATOR/05_Decisions/ADR-056 - Large Runs - Start at Once, Finish in Steps|ADR-056]] to
  [[Knowledge/CRATOR/05_Decisions/ADR-062 - E-mail Letter Settled by the Parent's Name, AI E-mails Tidied|ADR-062]]).
  After a run of 1,07,000 sheets on an office PC with the installed 2.3.3 the owner wrote a list: a large run slow to
  start with no sign of work, then no Results and no Excel file after it; the scans moved once read; the sheet count in
  the file names; the column order kept in the template; offline handwriting much faster, on the graphics card where
  there is one. Built on work branches, each change reviewed by another engineer, merged on `wp-a` (last tip
  `922d185`: `779d8ba`, the UI build with the graphics card panel, plus the speed probe's fix found by the 1-lakh run;
  the documents on top).
  - **Large runs** (ADR-056): Start answers at once (*Preparing*, Stop at any moment; the scans listed once); the
    record is written as the sheets are read and the batch is on Results as soon as its record is in place; the result
    files are written by a finish process of their own, in steps (`.crator/finish.json`), under the batch's locks in
    one order (the run, a Read with AI's merge, the files, run.json); **Save result files** is a job with its progress;
    a full Excel worksheet goes on in "Results (2)". Before, on 1,09,080 hard-linked MBDL001 sheets: the first sheet
    103-106 s after the click, the files in 76 s with the agent at 3.42 GB. After: the first sheet 0.1 min after the
    click, the agent at 231-374 MB throughout (the 1-lakh run below).
  - **Results at a lakh** (ADR-056 stage 2, ADR-060): a per-batch index on this computer
    (`<local data>/results-index/`); the screen fetches only the rows in view; "preparing" is never an answer that
    something was done; a correction made while a reading is added is written at once. On 1,09,080 sheets: a filtered
    page 50 ms, a sheet 5 ms, a correction 14 ms, the summary 16 ms (76 / 8 / 16 / 25 ms beside 22 busy processes);
    the list built in 25 s, updated after a whole reading in 26 s.
  - **Scans moved** (ADR-057, SilverZone only): the scans a run read go to `Processed_files` and `Error_files` when it
    is done (on by default; Try again, Move now, also for batches read by 2.3.3); the sheet count is in the result
    file names.
  - **Columns** (ADR-058): the order kept in the template and never undone by an older tab (a revision and a merge);
    ticks move columns together; columns left out of the result files; Use the template's order; Replace on import.
  - **Handwriting faster** (ADR-059): on the processor every reading unchanged (one ink analysis per box, a window of
    sheets in flight, flat memory); on the graphics card (DirectML: NVIDIA, AMD, Intel) checked against the processor,
    a wrong card dropped and what it read unchecked read again, a speed probe that keeps the card only while the run is
    faster with it, Settings Automatic / Off. Sheets per second, steady, his template: this PC 45.3 with the card,
    33.9 without, 22.0 with 2.3.3; six processors 26.0 / 15.8 (2.3.3 about 9.7, 1,000 sheets of one batch); eight
    29.0 / 21.5; four 11.7 / 9.6. Balanced gives the same as Maximum on four, six and eight processors. A per-box
    variant was slower and is not built.
  - **This computer's graphics card** (ADR-059 item 36; the owner, 15 November: CRATOR should find any card an office
    PC has and make it work): a Settings panel under the switch lists what Windows has (maker, memory, driver and its
    date), the card Automatic uses and why not the others, and whether this copy has the graphics-card part; **Check
    now** reads generated test sheets on the run's own card path, on the card, on the processor and on the card again,
    every value compared; never beside a reading (a run that starts stops a check). On this PC (RTX 4060, 16 reader
    processes): ready, "about 3 times as fast as the processor on CRATOR's test sheets"; 128 test sheets, all 1,536
    values the same, 10 checks within the limit; 127.0 test sheets a second on the card against 38.2; 9.5 s (the
    button busy 15.3 s); with the card held by another process "in use" after 0.3 s; nothing left behind.
  - **A value not read; printed values read once** (ADR-061): **Do not read this value** in the drawer (blank, never
    flagged, every other value read as before); a printed value ticked *read it once* is read once per print and given
    to the sheets with the same print, only where the processor reads, never while the graphics card reads (rule R2;
    the probe compares the card with the plain processor stretch x 1.13 when values are ticked).
  - **E-mail** (ADR-062): AI's addresses tidied, AI's own reading kept beside; one doubtful letter settled by the
    parent's name where the two look alike, never added, left out or swayed.
  - **Printed details not read; the correction window** (ADR-064, 22 November 2026, branch `wp-p`; owner: "we only
    need the correction window"): the printed values are never read and have no column; a zone `kind: "correction"`
    (drawer tool **Correction window**, print boxes inside it) is checked by the bubble reading on every sheet, also
    with Handwriting Off (`printedCheck` in the record; Correction 1 / 0, blank only when it could not run). A
    printed-details zone saved before is read as a window. One detector entry point (`correction.correction_marks`),
    today ADR-055's check, replaced by WP-Q's detector (done on `int-250`, 23 November 2026: ADR-065's check, policy
    "corrections"; round 3's half-resolution check at 0.60 swapped in the same day: MBDL001 marks 60 of 2,726 sheets,
    the run as fast as before the switch; AI's verdict on the sheets the finder flags is to come, WP-AI). Read once (ADR-061 steps 2-5) is unreachable; its UI, Settings
    switch, agent flag and worker flag are removed. 2.4.0 refuses a template with a window. The owner's template is
    migrated by a script after the release (70 columns). Measured: the same verdicts as ADR-055 on 7,117 sheets;
    whole runs old against new: bubbles, barcodes and Error the same on every sheet, 671 contact values of 28,552
    differ (batching; looked at one by one: better 253, worse 209, both wrong 130, the same 79); an old batch
    re-exported byte for byte. A whole MBDL001 run about twice as fast: 79.7 -> 41.3 s with the graphics card, 103.1 ->
    50.1 s without (medians of 4-5 clean runs each).
  - **Correction decided by AI on the sheets the finder flags** (ADR-066, 23 November 2026, branch `wp-aic` on
    `int-250`; owner: "Gemini now, local keeps improving"): a correction window set **Check with AI** (`ai: true`; on
    for a new window; the owner's migration script sets it) sends, in the Google batch, the window of each sheet whose
    record says the finder found a mark (`printedFlag`, from the same finder pass as the check) in a request of its own
    (parts of their own; the contact requests byte for byte as before), with WP-AI's frozen prompt v3; Correction is
    AI's verdict where it answered, the local check's otherwise (Offline only, no key, AI read at once, no answer).
    Clean test (New_Input2, scored as pre-registered): AI on the flagged sheets 96.8 % precision, 91.1 % recall (local
    check alone 73.0 / 88.1). About ₹0.022 a sheet sent (15 % of sheets: about ₹5,000 for 15 lakh), about 14 GB of
    window pictures. Privacy: for those sheets the printed details' picture goes to Google. Real end-to-end on 100
    EBDL006 sheets: Correction equals WP-AI's frozen answers on all 64 flagged sheets; contact values and every other
    cell identical to `int-250`'s run of the same sheets. Next: the at-once AI paths, "checked by AI" on Results.
  - **Build 2.5.0 (23 November 2026; WP-K).** `launch` `51c053a` = `int-250` (ADR-063, ADR-064, ADR-065 round 3 at
    half resolution with threshold 0.60, ADR-066 with its known limit: the finder that sends sheets is round 3's, at
    most 4 of 360 corrections of the clean set not sent, about 10 % more sheets sent). Full suite 12,851 passed and the
    9 load failures passed alone, 29 skipped, 2 expected failures; web 9 + 139, `tsc`, the Guide; headless UI 14 of 14.
    Compiled unsigned (`build_release.ps1 -Production -Unsigned -Version 2.5.0 -ReleaseKeyId rel-2026a`): build
    `2.5.0-51c053a-20261123T002610Z`, Nuitka 8 min 55 s, `dist/nuitka/package-2.5.0`, 1,908 files, 620 MB, seven
    encrypted models, the frozen launcher (`99f911ac...a49162`), Defender found nothing. The first attempt stopped in
    the C compilation: 93 empty entries of Nuitka's compiler cache (`%TEMP%\CRATOR-nuitka\cache\clcache`, made by builds
    of 17-20 November) taken as hits without an object; those 93 removed, nothing else of the cache touched; its log
    folder renamed `...T001723Z.failed`. Pre-signing check (scratchpad `presign_check_250.py`), every row passed: the
    version everywhere; self-tests 16 + 10 with the correction check; a copy of Final_Template migrated by the owner's
    script (one window, Check with AI on, 70 columns, Correction last in CSV, Excel and Access); MBDL001 package =
    source cell for cell with the card and without, card = off, the card read with the package's own `DirectML.dll`;
    Check now ready; the 300 twins (60 turned read upright, every column equal); Handwriting Off gives Correction;
    Results, the move switch, the counted names, the large-runs check; the ZIP within the updater's limits, the
    bootstrap the installed launcher, the asset names as for 2.3.3; healthy `/health` 3.2 / 1.5 / 1.5 s. The real AI
    check through the package's Google batch, 100 EBDL006 sheets of New_Input2: Rs 3.46, 133 s; Correction AI's answer
    on the 50 flagged sheets and 0 on the others; AI's answers equal WP-AI's frozen ones on the 49 it has; contact
    values equal to WP-AI's source run's on all 100. Superseded the same afternoon (never signed): WP-X's `.mdb`
    (`launch` `4c93cb9`, full suite 12,873 passed and the 8 load failures alone, web 9 + 139, `tsc`, the Guide) rebuilt
    as `2.5.0-4c93cb9-20261123T090708Z` (the morning's `pending-signature.json` renamed `.superseded.json`); its
    pre-signing check passed every row again, with `M1_2727.mdb` a Jet 4 database equal to CSV and Excel cell for cell
    (package and source) and an older batch's `.accdb` untouched by a plain run; Settings' Check now ran and was ready
    but its answer was dropped on the way to the check script in both runs that day (`WinError 10053`; the script
    followed the check's job; the source agent never dropped it); the real AI check again Rs 3.46. Published by the
    owner on 23 November 2026, 15:31 IST.
  - **Access file as a Jet 4 `.mdb`** (23 November 2026, branch `wp-x`; owner: "Our ERP wants mdb file for Access and
    not accdb"; for a rebuilt 2.5.0; SilverZone only, not in `Update_this.md`; [[Knowledge/CRATOR/05_Decisions/ADR-054 - Bundle Batches, Shared Output Folders, JPG Copies on Process|ADR-054]]'s
    addendum). Always `.mdb` (Access 2002-2003), no setting: `Access/M1_2727.mdb`; all three Windows ways make Jet 4
    (header checked before a file is published). A batch from before keeps its `.accdb` listed, opened and counted
    until its files are written again with Access, which writes the `.mdb` and removes that `.accdb` (the batch's own
    name only; never another file; left and said when open in Access). Fixed on the way: the text import garbled every
    non-English letter (ANSI; in the `.accdb` too; MBDL001 has none). MBDL001 end to end
    on a private agent: CSV = Excel = `.mdb` cell for cell (2,727 x 70), header `Standard Jet DB` version 1; a batch made
    by `f893cf7` (`M1_2727.accdb`) listed, opened, and Save result files left only `M1_2727.mdb`. The text-import fix is
    generic: `Update_this.md` item 47.
  - **The processor split for 2.5.0's workload** (23 November 2026, branch `wp-s` from `53c0555`, for 2.5.1; owner:
    2.5.0 showed "no speed improvement" on his office PC; approved "utilising the whole PC", quality not changed in any
    way; [[Knowledge/CRATOR/05_Decisions/ADR-059 - Handwriting Read Faster and on the Graphics Card|ADR-059]]'s
    addendum, ADR-054's note). His run (16 logical processors, GTX 1650, 2,093 sheets): bubbles 88.7 s, handwriting
    6.3 s after, 97.8 s in all; emulated here on the 16 performance-core processors (affinity + `os.cpu_count()` 16,
    every reading equal to his PC's on 2,092 sheets) 2.5.0 left a third of the machine idle once the JPG copies were
    done, and more bubble workers alone made the handwriting the limit (it needs as much processor time as the bubble
    workers even with the card). Now with offline handwriting on up to 16 processors: readers `max(2, round(3n/8))`
    (was a quarter), the JPG copies not held back but below normal priority while the reading goes on, the bubble
    workers the rest; Maximum = Balanced everywhere; above 16 processors 2.5.0's Balanced (10 readers were slower on
    this 28-processor PC); without offline handwriting nothing changed. Reading time, emulated, two runs each:
    6 processors -38 %, 8 -53 %, 12 -16 %, 16 -7 % (final code -6 %), card off -6 %, Google batch -7 %; every record,
    CSV, `.mdb` cell and JPG copy equal to 2.5.0 (2,092 sheets). His PC is 2.7 to 3.8 times slower than the emulation
    (a 5700G should be about 1.5): power plan, memory and clocks asked of the owner. 2.4.0 on the same emulated PC:
    63 s against 2.5.0's 34.5 s (the correction check made the bubble stage 47 % costlier). The generic part (the
    reader's share, Maximum) is `Update_this.md` item 48.
  - **The Process tab made plain** (23-24 November 2026, branch `wp-u` from `wp-s` `b16ea39`, for 2.5.1; owner's list of
    23 November 2026, design approved from the mock-ups; [[Knowledge/CRATOR/05_Decisions/ADR-067 - The Process Tab Made Plain|ADR-067]]):
    Handwriting is one choice, With AI check / Without AI / Don't read (one line each), the same requests as before
    but "Unsure sheets now" (now the half-price batch, said once) and two corners of AI-only templates; the request
    and the worker split from one plan (the old screen asked for an AI reading's split in his mode: 6 processors 1
    bubble worker instead of 3); Settings > AI: When AI checks the handwriting (After / During the reading);
    Processing performance only in Settings. One run panel: reading, handwriting, JPG copies, AI check, result
    files and the scans moved as rows with speed and time left and what each waits for; one clock until the last
    part, Google's answers included. The JPG copies stuck at 100 % (17.7 s of 25 on 300 sheets: waiting for the
    reading to turn upside-down copies, never said) and the frozen count during the handwriting's tail now say
    what happens. Save JPG copies in: a folder of the owner's choice (default Compressed Files). The words of the
    drawer, designer and test window follow; a box set to Offline was wrongly said to be never sent to AI. The
    generic part is `Update_this.md` item 49; the Guide is WP-GD's.
  - **Build 2.5.1 (24 November 2026; WP-REL).** `launch` `8c4b87e` = `int-251` (`53c0555` with `wp-u` and `wp-s`, the
    processor split and the plain Process tab, and `wp-gd`, the Guide; no merge conflict; version 2.5.1; UI build).
    Full suite 12,926 passed and the 8 redirect tests alone, 30 skipped, 2 expected failures; web 9 + 148, `tsc`, the
    Guide; headless UI 44 of 44 on the new Process tab. Compiled unsigned (`build_release.ps1 -Production -Unsigned
    -Version 2.5.1 -ReleaseKeyId rel-2026a`): build `2.5.1-8c4b87e-20261123T182205Z`, Nuitka 12 min 56 s,
    `dist/nuitka/package-2.5.1`, 1,908 files, 646 MB, seven encrypted models, the frozen launcher (`99f911ac...a49162`),
    Defender found nothing; the compiler cache had no damaged entry. Pre-signing check (scratchpad
    `presign_check_251.py`), every row passed: every row of 2.5.0's (package = source cell for cell on MBDL001 with the
    card and without, `M1_2727.mdb` Jet 4 = CSV = Excel, an older `.accdb` untouched, Check now ready, the twins,
    Handwriting Off, the moves, the ZIP within the updater's limits, `/health` 3.7 / 1.5 / 1.5 s) and two new: JPG
    copies by the package into the default folder and into a chosen folder (100 each, byte for byte the same, the
    scans unchanged, then moved) and the processor split in the run's own status equal to `cpu_budget.py` for this PC
    (28 processors: 2.5.0's split, the new one applies up to 16). The real AI check through the package's Google
    batch, the same 100 EBDL006 sheets: Rs 3.46, 204 s, the same results as 2.5.0's. Published by the owner on
    24 November 2026, 00:27 IST.
  - **Corrected values of the printed details** (29 November 2026, branch `wp-v` from `95c18cd`, merged; owner's
    decisions of 29 November 2026; [[Knowledge/CRATOR/05_Decisions/ADR-068 - Corrected Values of the Printed Details|ADR-068]]):
    five columns right after `Correction` (`Name_Corrected`, `Class_Corrected`, `Section_Corrected`, `Subject_Corrected`,
    `Parent_Name_Corrected`) with the whole corrected value AI reads on the sheets whose window it marked; the verdict's
    request unchanged (v3), a values request of its own with the same picture, in a second Google round or at once after a
    reading with AI (which now checks the windows with AI too); a value not read for sure, or a detail the verdict names
    without a value, blank and named in `Handwriting To Check`. Print boxes name their value columns (`detail`, `column`;
    2.5.1 loads such a template without them, and an import there strips them). Fixed: a re-read of a batch's handwriting
    dropped AI's verdict (the Correction fell back to the local check's). DEV: 95 % of the values shown right; 70 % of the
    clear corrections get their value, 25 % are named for the team, 3.6 % a wrong value, 1.7 % lost. The owner's template
    is migrated by the task master (`migrate_owner_values.py`, WP-V's work folder).
  - **Build 2.6.0 (29 November 2026; WP-REL).** `launch` `9def441` = `int-260` (`95c18cd` with `wp-v` 541a762 squashed
    as `5dda5b4`, the corrected values, ADR-068, WP-REL's review findings fixed; version 2.6.0; UI build). Full suite
    12,971 passed, the 8 redirect tests alone and one test that fails only after `test_integrity` in the same process
    alone, 30 skipped, 2 expected failures; web 9 + 156, `tsc`, the Guide; headless and agent check 35 of 35 on a
    migrated copy of the owner's template. Compiled unsigned at below normal priority (`build_release.ps1 -Production
    -Unsigned -Version 2.6.0 -ReleaseKeyId rel-2026a`): build `2.6.0-9def441-20261129T112435Z`, Nuitka 11 min 52 s,
    `dist/nuitka/package-2.6.0`, 1,908 files, 646 MB, seven encrypted models, the frozen launcher (`99f911ac...a49162`),
    Defender found nothing, the compiler cache had no damaged entry. Pre-signing check (scratchpad
    `presign_check_260.py`), every row passed: every row of 2.5.1's, the owner's migrated template copied as it is (75
    columns), the five blank without AI, a 2.5.1 batch re-saved unchanged (70 columns). The real AI check through the
    package's Google batch with its second round, the same 100 EBDL006 sheets: Rs 4.01, 244 s; the contact values and
    AI's verdicts equal 2.5.1's step on all 100; 12 sheets asked for their values, 10 with values, 3 details unclear
    and named in Handwriting To Check; values only on sheets AI marked; `.mdb` = CSV = Excel with the values.
    Published by the owner on 29 November 2026, 18:09 IST.
  - **The owner's ERP column names (1 December 2026, branch `wp-w` from `635a0d9`; for 2.6.1;
    [[Knowledge/CRATOR/05_Decisions/ADR-069 - Cells Name a Column by Its Title in the Files|ADR-069]]).** His list of the
    files' last 15 columns, as titles in his template (`resultTitles`: `Parent_Name_Handwritten`,
    `Whatsapp_Username_Handwritten`, `OMRStatus`, `Review_Notes`, `Handwriting_To_Check`; added to his live template by the
    task master, revision 483d2decb1f51c40, backed up first; the columns' own names unchanged). Fixed (generic,
    `Update_this.md` item 50): Handwriting To Check and Review Notes named a column by its own name under a header with its
    title; now by its title, in every writer. Without titles the files of the owner's three earlier batches are 2.6.0's
    byte for byte; with his titles only the Review Notes cells naming a titled column change, by the title. The ERP sample
    remade with his titles (WP-V's work folder `erp_sample_261`).
  - **Build 2.6.1 (1 December 2026; WP-REL).** `launch` `80df6b7` = `int-261` (`635a0d9` with `wp-w` ea55a05
    squashed as `bb54231`, ADR-069; version 2.6.1; UI build). Full suite 12,974 passed, the 8 redirect tests and two
    timing tests that failed under load alone, 30 skipped, 2 expected failures; web 9 + 156, `tsc`, the Guide; headless
    and agent check 16 of 16 on a copy of his live template. Compiled unsigned at below normal priority
    (`build_release.ps1 -Production -Unsigned -Version 2.6.1 -ReleaseKeyId rel-2026a`): build
    `2.6.1-80df6b7-20261201T012956Z`, Nuitka 10 min 25 s, `dist/nuitka/package-2.6.1`, 1,908 files, 646 MB, seven
    encrypted models, the frozen launcher (`99f911ac...a49162`), Defender found nothing. Pre-signing check (scratchpad
    `presign_check_261.py`), every row passed: every row of 2.6.0's, his ERP column names on the MBDL001 runs and the AI
    step (the header ends with his list, every Handwriting_To_Check name a header column, Review_Notes by the titles,
    the `.mdb`'s fields = the header), a 2.5.1 batch re-saved with only the Review Notes cells naming a titled column
    changed (by the title). The real AI check, the same 100 EBDL006 sheets: Rs 4.01, the contact values, AI's verdicts
    and its corrected values equal 2.6.0's step. Waiting for the owner's signing.
  - **Corrections only (6 December 2026, branch `wp-co` from `967b742`; for 2.6.2;
    [[Knowledge/CRATOR/05_Decisions/ADR-070 - Corrections Only Runs|ADR-070]]).** The owner's old 1.27 lakh sheets get
    Correction, the five corrected values and Handwriting_To_Check without reading anything else again. A template with no
    handwriting box whose correction window is checked with AI was never sent to AI (the Process screen made it "Don't
    read"; the agent needed a box for the key, the batch and the at-once check). Now With AI check sends its flagged
    windows to AI as on his full template (the Google batch and its values round, or at once during the reading); the
    Process screen calls the choice **Corrections**; the run panel counts windows. His "Corrections_Only" template (a copy
    of his live template: the window, the three barcodes, his titles; no bubbles, no contact box) gives, on MBDL001,
    EBDL002 and EBDL004, the same straightening, the same flagged set and the same window pictures for AI as his full
    template, sheet for sheet, and the same FILE and Folder. Nothing changes for a template with a box (the Google batch's
    requests byte for byte, the files). The merge into his old files: designed, questions listed, waiting for his sample.
  - **Build 2.6.2 (6 December 2026; WP-REL2).** `launch` `dffd3e1` = `int-262` (`967b742` with `wp-co` 6a478f8
    squashed as `6585878`, ADR-070 with the review's fixes; version 2.6.2; UI build). Full suite 12,987 passed, the 8
    redirect tests and one 2.6.0 test that failed under load alone, 30 skipped, 2 expected failures; web 9 + 160, `tsc`,
    the Guide; headless and agent check 38 of 38 against 2.6.1 (his full template and a plain copy unchanged;
    Corrections_Only's windows to AI, its screens). Compiled unsigned at below normal priority: build
    `2.6.2-dffd3e1-20261206T102808Z`, Nuitka 21 min 26 s, `dist/nuitka/package-2.6.2`, 1,908 files, 646 MB, seven
    encrypted models, the frozen launcher (`99f911ac...a49162`), Defender found nothing. The Dependency Walker cache
    (`%TEMP%\CRATOR-nuitka\cache\downloads\depends\x86_64`) must exist for a build: removed in the 4 December
    clean-up, it was seeded again from `depends22_x64.zip` with the pinned SHA-256. Pre-signing check (scratchpad
    `presign_check_262.py`), every row passed: every row of 2.6.1's, Corrections_Only on MBDL001 (16 columns, the
    flagged set, Correction, FILE, Folder and the barcodes equal to the full template's), and two real AI steps on the
    same 100 EBDL006 sheets, Rs 5.67 in all: Corrections_Only (windows only, Rs 1.66) and the full template (Rs 4.01),
    each equal to 2.6.1's step on every sheet. Waiting for the owner's signing.
  - **2.6.3: AI's answers said plainly, no easy second payment, unattended signing (9 December 2026, branch `wp-g` from
    `378da78`; [[Knowledge/CRATOR/05_Decisions/ADR-071 - AI Answers Said Plainly, No Easy Second Payment|ADR-071]]).**
    8 December, office PC: after the Google batch of a 90,846-sheet bundle was done (90,779 read, 1 failed), Results still
    showed its unsure values with **Google batch** and **Read with AI** beside the error count; 6,930 unsure sheets were read
    at once and the whole run went to Google again ($27.93) until the prepaid credit ran out (about Rs 3,000 wasted).
    Reproduced on 2.6.2 with a private agent and the stand-in Google (the second batch re-sent every sheet, the same keys,
    and its record replaced the first). Now: a notice **AI's answers are in.** (when, sheets, cost; the sheets AI could
    not read; error sheets named scan problems AI cannot read); the sheets AI could not read offered on their own (**Read
    this sheet with AI (about ₹1)**, at once, only those, added to the batch's record); every send that would pay again only
    in the ⋯ menu, marked *(paid)*, behind a question with what AI already did, the count and the cost (rounded up), Cancel
    the default; the agent refuses such a send without `resend: true`; an earlier batch's record is kept under `earlier`.
    First sends, readings, files, the Process tab and corrections only: 0 differences against 2.6.2 (request lines,
    results.csv, handwriting.jsonl, record, state; first-send screens and request bodies). Unattended signing:
    `release_build.py` takes the passphrase from `CRATOR_Signing` (process, then the user's registry), stops at once when
    it does not open the key, asks as before without it; `Publish-CRATOR.ps1 -Unattended` (no prompt or pause, the
    variable only for the signing step, a log next to the evidence, the passphrase never in it). Generic: `Update_this.md`
    item 51.
    Known limit (accepted 9 December 2026, not for 2.6.3): after a confirmed re-send cancelled before any answer,
    Results no longer names the earlier batch's sheets AI could not read nor offers them on their own (only a done batch
    offers them); reading them takes a paid re-send.
  - **Build 2.6.3 (9 December 2026; WP-REL2).** `launch` `d5e10a9` = `int-263` (`378da78` with `wp-g` 7e67427
    squashed as `af7abb4`, ADR-071 with the review's fix; version 2.6.3; UI build). Full suite 13,011 passed, the 8
    redirect tests and one drawer timing test that missed its budget under load passed alone, 30 skipped, 2 expected
    failures; web 9 + 169, `tsc`, the Guide; headless check of Results (the 8 December state, a first send, a confirmed
    re-send cancelled before any answer). Compiled unsigned at below normal priority: build
    `2.6.3-d5e10a9-20261209T061204Z`, Nuitka 13 min 32 s, `dist/nuitka/package-2.6.3`, 1,908 files, 647 MB, seven
    encrypted models, the frozen launcher (`99f911ac...a49162`), Defender found nothing. Pre-signing check (scratchpad
    `presign_check_263.py`), 45 of 45 rows passed: every row of 2.6.2's, two real AI steps on the same 100 EBDL006
    sheets, Rs 5.67 in all (Corrections_Only Rs 1.66, the full template Rs 4.01, each equal to 2.6.2's step on every
    sheet), and the re-send guard (a send without `resend: true` refused, nothing reached the stand-in Google).
    Published on 9 December 2026.
  - **2.7.0: new marking rules (22 December 2026; [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]; SilverZone only, nothing for `Update_this.md`).** The
    owner: "don't take the crossed option only take the filled circle", also when two, three or four are filled and three
    crossed; "if two bubbles are filled fully then select both"; a darker answer beside three light ones: "give the
    prefrence to the dark"; "in the tics it did some wrong"; "Rest should be same."
    - Rules (`src/engine/decide.py`, branch `wp-m`, first version `8903a8d`, second `6850a88`, final `ef6d63d`): a filled bubble crossed by an X, a star, a scribble or one
      line sticking out on both sides does not count beside a real mark that is not crossed (alone, or when all are
      crossed, it still does); a mark counts beside a darker one only from 0.67 as filled (his pictures: 69% counts, 65%
      does not; small rings and blobs beside a fill keep 0.75), alike marks all count; a tick belongs to the bubble with its corner, its tail to none. Replaced: "a crossed
      fill is a fill" (7 November) and "three or more marks at least half as dark all count" (1 November).
      A student's own way of filling (hatching, loops, short ends their other answers show too) is no cross; in doubt both
      count; an eraser's rest or a passing line never replaces a crossed fill.
    - Pictures, texts and Guide (branch `wp-m-docs`): eight Second mark examples made by the engine, each saying under Decide
      what counts and why; the Guide's *Decide: which marks count*, *A crossed-out answer still counts* and *An older batch
      still has the old answers*.
    - A batch read earlier keeps its answers until its scans are read again (free without the AI). Paper Type is not
      combined in the owner's template, so these rules read it too.
    - Measured on two answer keys, labelled by two AI models and settled by an examiner agent; no person checked them. The
      engineer's key (555 clear questions): 108 wrong in 2.6.3, 6 in the final version. The hidden key (738 clear of 853): 150
      wrong in 2.6.3, 19 in the first version (99.64% weighted, the only blind score), 13 in the final one (99.69%).
    - Three AI reviewers judged all 2,183 answers the first version changed, without knowing which was new: 97.4% of the clear
      ones right. The second version kept 2,003 of the 2,006 right ones and repaired 27 of 85 mistakes and 41 of 75 crosses still
      missed. Of the 2,207 answers it changes against 2.6.3, 2,061 are right, 94 unsure, 52 wrong (no person checked them). The
      final version changes two more: a ring round the printed letter and a squiggle beside a fill had passed for a small X.
    - Known, not solved: some squiggles beside a fill in pen are still taken for an X; a small X in pen on the outer side of the
      first or last option is seen less often than in the second version. The full list is in ADR-072.
    - **Not fixed in 2.7.0 (2.6.3 has it too), fixed in 2.8.0:** in the Paper Type block, where a column has only two bubbles, a
      filled one can be taken for clean print (`CLEAN_RANK` in `decide.py`), so the value comes out blank or wrong.
    - All 22 batches with `ef6d63d` against 2.6.3 (23,651 sheets, 719,078 answers): 2,205 answers on 1,307 sheets change (2,129
      lose letters, 54 gain, 21 change letter, 1 blank), 32 of them Paper Type; answers with several letters 4,937 -> 2,954;
      status, flags, standard reading and barcodes the same on every sheet.
  - **Build 2.7.0 (23 December 2026; WP-REL2).** `launch` `495592e` = `int-270` (`7a5429b` with `wp-m-docs` 652419f squashed as
    `d1d36a4`; version 2.7.0; UI build). Full suite 13,016 passed, 31 skipped, 10 failed: the 8 known redirect tests under the
    dead proxy, and two that passed when run alone, 3 of 3 each (`test_demo_marks_paid_and_dev_outputs`, a time limit under
    load; `test_read_again_keeps_earlier_values_where_the_new_reading_failed`, very likely the Results list answering "still
    preparing", which 2.6.3 does too). Build `2.7.0-495592e-20261222T222200Z`, 1,908 files, 647,722,767 bytes, launcher the
    same file as in 2.6.3, Defender found nothing. Pre-signing check: 40 rows passed, 9 not run, none failed (Release Timeline).
    **Open:** the AI records and the ledger of earlier rounds were lost from the scratchpad; a later release that changes the
    AI code needs new ones.
  - **2.8.0: sheets of another form, a warning before the run, blank Paper Types (23 December 2026).** From
    2.7.0 (`launch` `fcf5a09`), branch `int-280`: `747c5e2`, `73550b9` (an independent review's findings), `0869cbe`. The
    owner allowed signing and publishing it if everything passes. No AI code changed, only the words about error sheets on
    Results.
    - **A sheet printed on another form is an error** ([[Knowledge/CRATOR/05_Decisions/ADR-073 - A Sheet of Another Form Is an Error, a Warning Before the Run|ADR-073]]; generic, `Update_this.md` item 52). Its corner
      marks fit, so 2.7.0 reads it and exports wrong answers. Now its print is compared at the template's bubbles. One sheet of
      the 22 batches (DBDL0050217) becomes an error. With a wrong template 91 % of the sheets do; the others are read as before.
    - **Process warns before a run** when the first scans do not look like the chosen template, and names a template of the
      list that fits. It never blocks Start. After a run with the wrong template: the Guide's *A batch processed with the wrong
      template*.
    - **Paper Type** (SilverZone only; [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]], "Correction: blocks of few rows"): a filled bubble in the
      two-row block no longer passes for clean print. 69 values on 54 of 23,651 sheets change, no other value: 50 right,
      4 wrong, 15 that nobody can decide. The engineer and the task master looked at them, no person of the company.
    - Known, not solved: a form printed again with a block moved or in another size is often not caught; a sheet scanned upside
      down on a calibrated template is often not recognized; some squiggles beside a fill in pen are still taken for an X.
    - Full suite on `0869cbe` (only the version number came after it): 13,209 tests, 13,168 passed, 32 skipped, 9 failed:
      the 8 known redirect tests under the dead proxy (without it the file passes 84 of 84), and
      `test_a_thread_goes_below_normal_and_back`, which passes alone: `test_integrity.py`, run before it in the same
      process, leaves that process's main thread at low priority (the same with 2.7.0's sources; the program is not
      affected).
    - Web 9 and 178, `tsc` and the Guide check clean.
    - All 22 batches with the finished 2.8.0 (`0869cbe`) against 2.7.0, 23,651 sheets, 1,298,550 values: exactly the 69 reviewed Paper
      Type values change; status and issues differ on DBDL0050217 only; the ordinary reading is the same on every sheet. 800 sheets of
      the sister form with their own template: no difference.
    - Build `2.8.0-27721b4-20261223T030915Z`, unsigned, idle priority, 10 min with the compiler cache of 2.7.0; 1,908 files,
      648,358,086 bytes, the launcher the same as 2.7.0's; Defender found nothing (definitions 1.467.128.0).
    - Pre-signing check: 51 rows passed, none failed, 7 not run (the AI steps on 100 sheets: the records they need were lost
      earlier, and no AI code changed). Among the passed: MBDL001 (2,727 sheets) and DBDL005 (509) read by the package equal
      2.7.0 but for the reviewed values and the one error sheet, package = source with and without the graphics card, the look
      before a run (right, wrong and mixed folders; nothing left behind), batches read by 2.7.0 and saved again keep every cell. A small
      real AI step (3 sheets at once and as a Google batch) was answered, Rs 0.51 (ledger Rs 286.03); the AI key is in none of the 504
      files the check wrote.
  - **Files replaced while they are read** (ADR-056, `src/generic/patient_io.py`): unread is never missing,
    bookkeeping after written work never fails it, patience by who waits (a screen about 0.2 s, background work about
    10 s). On this PC a reader's longest refused open 94 ms, a small file's writer at worst 1.17 s. A Read with AI's
    answers go in only over the `handwriting.jsonl` they were merged into, under the files lock; answers that could
    not go in are kept and put in first, never paid for again. Known, not built: at a lakh the list's build holds
    `sheets.jsonl` about 12 s and `load_run` about 7 s; a new run's record swap waits for them (up to 3 minutes, and
    says so).
  - The owner's four batches (MBDL001, EBDL002, EBDL004, EBSR002; his template as it is today, offline handwriting, 8
    workers, CSV, Excel and Access), 2.3.3 against the tip's reading code, the scans-move switch off and on: 0
    differences in `sheets.jsonl`, `handwriting.jsonl` and `counts.json` (byte for byte), CSV (byte for byte), Excel
    (674,560 cells in all, cell for cell; Run info's Output folder, Started and Processing speed are the run's own) and
    Access (8,427 rows); the file names differ by the count only (`M1_2727`, `E2_1986`, `E4_2425`). With the switch on
    the scans went to Processed_files and Error_files (2,726 + 1, 1,967 + 19, 2,424 + 1) in under 5 s each.
  - **The 1-lakh run** (15 November 2026, `779d8ba` exported, a private agent as the owner runs it: 1,09,080 hard links
    of MBDL001's sheets in 40 bundle folders, Balanced, 10 bubble workers, JPG copies, handwriting offline, Results
    worked throughout). Minutes from the click: the first sheet read 0.1; JPG copies done 15.3; bubbles 18.6 (about 94
    a second); handwriting 63.3; the result files written 65.2; the move done 66.7 (88 s; 1,09,040 + 40, the 40 the
    sheets without alignment markers). Memory, highest per 5 minutes: the agent 231-374 MB, the bubble reader up to
    769 MB, the handwriting coordinator 277-695 MB with no trend, the card process 568-636 MB flat, the readers 3.9 GB
    (8) during the bubbles and up to 17.1 GB (17) after. Results: the first open 51.4 s while the run read (the list
    built), later opens 0.46-0.50 s, a correction 0.36-0.41 s; through the end of the handwriting, the finish and the
    move 808 actions with no failure, no page error and no broken picture, all 209 corrections saved; the finished
    batch's first rows in 0.24 s. One correction at the handover from the handwriting to the files answered after
    49.6 s (saved): it was the first request to see the new reading and waited for the list to take it in. Stated as a
    limit of 2.4.0, fixed next (ADR-060, Next steps): "A correction made at the moment a reading's handwriting is put
    into a large batch's record can wait until the list has taken that reading in: at 1,09,080 sheets about 25 s on a
    quiet PC and up to about a minute while the result files are being written. It is saved. Corrections made after
    that moment are written at once." Next round, in this order (ADR-060, Next steps): that fix; the list prepared
    before anyone asks (the handwriting folded in when it lands); the first rows shown at once while the list is built.
  - **The handwriting reader's start** (16 November 2026, ADR-056 addendum, branch `wp-i`): on the owner's run of
    1,09,080 sheets the first handwriting sheet came about 70 s after the click: every sheet's key (`path_key`, a
    resolved path) was worked out three times before it (old, also in 2.3.3). Now once a reading, none before a new
    reading's first sheet; readings unchanged. Through the agent at 1,09,080 sheets the first handwriting sheet 81.1 s
    after the click before, 6.8 s after (the card process 25.3 s to 1.4 s, the readers 75.6 s to 2.2 s); MBDL001 read by
    both: every result file the same (the Excel cell for cell but Run info's own); a reading killed and continued gave
    the same `handwriting.jsonl` and counts as one not stopped.
  - **Planning figure (the owner, 15 November 2026):** real runs will be over 2 lakh sheets. The largest run made is
    1,09,080 sheets; every cost measured is flat or grows with the number of sheets; a single run of 2 lakh sheets has
    not been made.
  - **The speed probe's fault, found by that run** (ADR-059): fed by the bubbles, no handwriting sheet had finished 60 s
    after the card started, the settle divided by that near-zero rate (about 1,200 s), and the next "with" window then
    started in the future, so every probe made a long processor stretch: 78,417 of 1,09,040 sheets (72%) were read on
    the processor (30-31 a second with 17 readers; the card about 51); the card was never dropped (3,15,311 lines,
    largest drift 1.03e-3 in 824 checks). No reading was affected; without the fault the handwriting would have ended at
    about 44 min. Fixed (WP-D): the settle capped at 60 s, the "with" window never in the future and without dead time,
    at least 50 sheets in it before a probe starts, "no verdict" never a failure. Proving runs on `922d185` through the
    agent: (a) 40,905 sheets: 89.1% read by the card, 0.6% in the probe's stretch, 10.3% beside it on the processor;
    one probe at 115.8 s, "faster with the card" (32.45 against 16.38 x 1.13 = 18.5 a second); the handwriting 51-52
    a second after the bubbles (30 before the fix); the result files at 16.84 min. (d) 59,994 sheets, alone: two
    probes, both "faster" (at 126.8 s and 1,038.4 s; stretches of 11.6 s and 11.0 s); 88.7% by the card, 1.0% in the
    stretches, 10.3% beside, none read again; the result files at 24.48 min; at those rates 1,09,080 sheets would have
    their result files at about 44-45 min (65.2 before the fix). (b) MBDL001 (2,727 sheets): every sheet identical, no
    probe (too small), 1.35 min. (c) emulated four processors: the card on 217 s against 267 s with it off; the probe
    "as fast", the card kept. Known (ADR-059 item 35): on four processors, while the bubbles run, the probe's corrected
    figure sits at the card's own rate; over a lakh on such a PC (about twenty probes) roughly a quarter's chance that
    the card is dropped, costing the handwriting's tail its 19%; next step: no "slower" verdict from a window in which
    the bubbles were still being read.
  - Version `2.4.0` in `agent/version.py` and both smoke scripts. Full suite on the last tip `922d185`, in the `omr`
    environment as delivered: 12,765 passed (12,756 in the run; 9 more alone: the installer test, which refuses a
    source copy in a folder as deep as the scratchpad's, and the 8 updater redirect tests, which fail only with the
    dead proxy variables that keep AI blocked in these checks), 9 skipped, 2 expected failures; web tests 9 + 136,
    `tsc` clean, Guide check clean (16 chapters, 655 ids, 71 screenshots). The owner's `omr` environment holds `onnxruntime-directml` 1.23.0 in place of `onnxruntime` 1.23.2
    since 15 November 2026 (his go; the rollback wheels kept); merged into `launch` once all passes. For the main
    CRATOR: `Update_this.md` items 37-45.
  - **Build 2.4.0 (16 November 2026, the owner's build order; branch `wp-k`).** `launch` `5894717` = `80436d4` (the
    handwriting reader's start) and the release changes: `onnxruntime-directml` 1.23.0 in the build lock in place of
    `onnxruntime` 1.23.2 (`requirements.txt`: DirectML on Windows, plain onnxruntime elsewhere); `verify_build_env.py`
    refuses anything installed outside the lock and a second ONNX Runtime or OpenCV; `make_build_env.ps1 -Update`
    brings an existing `crator_build` to the lock (what the lock does not name removed first, then exactly the pins;
    never a new environment, never conda's part); `build/nuitka/crator.nuitka-package.config.yml` puts
    `onnxruntime/capi/DirectML.dll` in the package; `check_payload` and the packaged self-test `graphics_card_part`
    refuse a package without it; the notices `onnxruntime-directml-1.23.0` with DirectML 1.15.4's own licence and
    third-party notices from Microsoft's `Microsoft.AI.DirectML` 1.15.4 package; `Publish-CRATOR.ps1` names the right
    place of Check for updates (the sidebar, under the version number). Full suite on `5894717` in `omr`: 12,786
    passed (12,778 in four parallel runs; the 8 updater redirect tests pass alone without the dead proxy variables),
    9 skipped, 2 expected failures; `web/` unchanged since `2a57c04`.
    - `crator_build`: `make_build_env.ps1 -Update` removed onnxruntime 1.23.2 and installed onnxruntime-directml 1.23.0
      (pip's cached copy of the PyPI wheel, SHA-256 `184fb525...f456`; its 317 files the same as `omr`'s); verified,
      `pip check` clean, nothing else changed. Rollback: uninstall it and install the kept 1.23.2 wheel.
    - Compiled unsigned: `build_release.ps1 -Production -Unsigned -Version 2.4.0 -ReleaseKeyId rel-2026a`; build
      `2.4.0-5894717-20261115T222334Z`, Nuitka 16 min 53 s (the PC also in the owner's use); `dist/nuitka/package-2.4.0`,
      1,907 files, 618 MB; the root launcher the frozen one (`99f911ac...a49162`); Defender found nothing in the
      package. `DirectML.dll` is in it twice, the same bytes: `onnxruntime/capi/` (the configuration) and the
      payload's root (Nuitka's own scan of `onnxruntime.dll`), 18.5 MB more; the card process maps the first.
    - Pre-signing check (scratchpad `presign_check_240.py`, the package installed from a ZIP made as the release makes
      it and extracted by the updater's own `safe_extract`, private ports and data, AI blocked): version 2.4.0
      everywhere; self-tests 15 + 9; MBDL001 (2,727 sheets) read by the package and by the source at `5894717`: with the
      card every cell of CSV, Excel and Access the same; with the card off 3 cells differ, all `Subject_Printed`, spaces
      only: the read-once layer's own run-to-run variation (the source read twice with the card off differs in 9 such
      cells); card on against off: `Subject_Printed` spaces (52-53) and `Section_Printed` (4), the read-once figures
      of ADR-061 for MBDL001 (read once only where the card is not in use, ADR-059 item 35). The card read on both sides
      (29,237 lines in the package, never dropped, largest difference 8.1e-4); the package's card process mapped the
      package's own `onnxruntime/capi/DirectML.dll` (the source: `omr`'s). Settings' Check now in the package: ready,
      0 of 1,536 values different, about 4 times the processor. Results listed the 2,727 sheets in 1.3 s; the move
      switch moved 40 of 40 sheets to Processed_files as the same files, File Path (FILE in the owner's template)
      unchanged; files named `M1_2727` and `M1_40`; the large-runs smoke check passed. The update path of an installed
      2.3.3: the ZIP 256,226,728 bytes, 1,907 entries, 644,495,795 bytes expanded, largest ratio 11.6 (limits 2 GiB,
      25,000, 3 GiB, 250); the bootstrap the launcher installed PCs have; the asset names as for 2.3.3; healthy
      `/health` 3.7 s on the first start after extraction, 1.5 s on the next, 1.6 s with 4 known batches (the
      processor about 7-11 % busy; the helper allows 40 s).
    - Not proved: an in-app update of an installed 2.3.3 on a PC; Setup over an installed copy (proved by the
      installer's code and the October TEST gate only: no TEST build or gate this round, it would install TEST entries
      on this PC); the office PCs; signing and upload (the owner's).
    - Next round, from the release: the start's look at moves (ADR-057, Next steps: about 5 ms per batch whose scans
      were moved, at every start, before `/health` answers); the update dialog cannot be closed in the
      `installer_required` state (`web/src/components/Updater.tsx` lists neither it among the information states nor
      among the finished ones); "Visit the website" in the update dialog points at the product site
      (`SITE_BASE`, `crator.eleway.in`) in this edition; an "all users" install writes `DisableUpdates` (HKLM) and so
      switches in-app updates off on that PC; DirectML.dll shipped once (leave Nuitka's root copy out). Old
      placeholder names still in tests (words found on the owner's sheets; replace with checked invented ones):
      `test_checked_sheets.py`, `test_design_render.py`, `test_eval_design_api.py`, `test_icr_handwriting_local.py`,
      `test_inspection_fixes.py`, `test_model_assets.py`, `test_phase4_review.py`, `test_privacy_acceptance.py`,
      `test_runstore.py`, `test_scoring_excel.py`, `test_usage.py`, `test_value_checks.py`.
- **22 November 2026: sheets scanned upside down are read, copied and shown upright** ([[Knowledge/CRATOR/05_Decisions/ADR-063 - Sheets Scanned Upside Down Read Upright|ADR-063]];
  branch `wp-r` from `bb079b4`; `Update_this.md` item 46). Before: a scan turned 180 degrees straightened onto an
  upside-down page (the marker is the same in every corner) and was read silently wrong (300 of the owner's sheets
  turned: none refused, every answer and barcode wrong); one real upside-down scan in his batches, EBDL002/EBDL0020114.
  Now `straighten_checked` compares the page with the template's picture as it is and turned (0.25 ms a sheet);
  clearly turned: read from the scan turned, the turn in the matrix (`"turned": 1`; Results "Scanned upside down: read
  and shown upright"; Process "N sheets scanned upside down: read and shown upright."); not clear: read as scanned
  (`"orient"`, `orientUnsure` in run.json); the run's JPG copies of turned sheets made again upright before the scans
  move; JPG copies made alone keep the scan's orientation; a record made before keeps what it holds (process such a
  batch again). Measured: 21,349 pages of three batches, right way >= 0.502, wrong way <= 0.365, gap >= 0.259 (rule
  0.15 / 0.40); old against new, every record of MBDL001, EBDL002, EBDL004 byte for byte the same but EBDL0020114;
  end to end on a private agent, 300 sheets upright against the same with 60 turned (lossless, Offline handwriting):
  CSV, Excel and Access the same in every cell but FILENM, handwriting rows and Read handwriting again the same, 184
  of 184 Results pictures byte for byte, the drawer's Test the same; 60 JPGs with 12 turned, copies with the run and
  the scans moved: the 12 copies made again upright (1.2-1.4 grey levels from the upright originals' copies, 29-34 if
  left turned), the 48 others byte for byte, the 60 scans unchanged after the move. Speed: the test 0.23 ms a sheet;
  MBDL001 with 13 workers, three pairs under HEAVY.lock, before 15.7 / 18.6 / 17.5 s, now 16.1 / 16.7 / 18.1 s (whole
  runs vary about 20 % on this PC).

## Project folder, GitHub and the Mac app (16 October 2026)

- **Vault notes added or edited by Atlas (23 October 2026).** Atlas made these edits unasked on 23 October 2026;
  reviewed and corrected with the owner's approval on 2026-10-24. Standing rules copied from Claude Code
  memory are in [[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]]; the Cashfree shop
  has [[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices|ADR-036]] and the
  [[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]] runbook; a new PC can be set up from
  [[Knowledge/CRATOR/04_Runbooks/Recreate CRATOR from Scratch|Recreate CRATOR from Scratch]] (conda envs including
  `crator_train`); unverified facts and pending owner decisions are in
  [[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]].
- **Inspection fixes (24 to 25 October 2026, committed `3f7368f` and `ccf3f41`, pushed; not built).** The read-only `inspection.md` of 24 October
  (64 findings) was triaged finding by finding: 36 fixed in source (updater and launcher, agent, designer and
  printing, reading and runner, Evaluate, licensing, web UI), the deliberate ones kept with their reason, and the rest
  waiting for the owner, all in [[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection findings]].
  Full suite 11,334 tests, 0 failures, 11 known skips (25 October 2026, 04:08 to 04:21 IST), plus 6 native launcher
  tests added afterwards (6 of 6). Reading speed old against new within -0.54% to +0.63% with identical answers
  (owner's 1,289 EBSR002 scans and 400 Olympiad sheets). The Windows launcher is now frozen
  ([[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]). Mac: [[mac_updates]] CHG-20261025-01.
- **Release 2.1.0 (owner, 25 October 2026: "1. a 2. a 3. a 5. a 6. a").** `APP_VERSION` 2.1.0; the owner's emblem is
  the app icon (Windows exes and launcher, installed-apps list, browser tab, Mac Dock via
  `web/public/icon.png`) and the website's tab icon; the launcher is new (ADR-037: 2.0.0 Windows users install
  2.1.0 once with the installer; the release notes say so). GST auto-fill was proposed and dropped by the owner
  the same day ("leave it and complete the app and release it"). Before publishing, this PC's wrangler must be
  signed in to the Eleway Cloudflare account again (since 21 October it was the PYM Entertainment account).
  Mac: [[mac_updates]] CHG-20261025-03.
- **Reading validation (25 October 2026, committed and pushed as `8d6f476`).** E2, E8, P1, P4 measured on 8,115 real pages
  and 972 bordered copies ([[Knowledge/CRATOR/06_Challenges/Reading Validation 2026-10-25|Reading validation]]).
  Kept: P1, each batch tries its own marker size first
  ([[Knowledge/CRATOR/05_Decisions/ADR-038 - Marker Size Hint per Batch|ADR-038]]), reading +49 to +52% on the
  owner's EBSR002 scans and +39 to +40% on the Olympiad set with identical answers; P4, a cheaper folder watch for the
  handwriting reader. Not kept: E8 (wrong rule for these markers) and E2 (every version read a correctly refused sheet
  with a wrong frame; the owner, 25 October 2026: leave it until a customer has this problem). Mac: [[mac_updates]] CHG-20261025-02.
- **One folder:** the whole project is `OMR_launch` on both computers, a complete git repository synced with
  the private `https://github.com/SiddiumCore/OMR` (default branch `launch`; old `main` and v1.x releases left
  alone). Pull before work, push after. The old `OMR` (master, 1.2.0, an ancestor of `launch`) and `OMR_site`
  (branch `site`, merged into `launch`) folders are retired; never create a new folder for work, use a branch
  ([[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]]).
- **Mac app OMR CRATOR 2.0.0** (Apple silicon, macOS 14+), built on the Mac from `launch` (`a3ca2e2`): all 14 Mac
  gates, 10,695 tests, five UI campaigns and the owner's 990 sheets pass
  ([[macos/Mac_Progress|Mac Progress]], [[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]]).
  **Published 16 October 2026** in the public v2.0.0 (`CRATOR-2.0.0-mac-arm64.zip` = `CRATOR-macOS-arm64.zip`,
  271,040,027 bytes, SHA-256 `9db8f9a1c814f41c4bb5826e5f2af013c40b86d3ff101a57baf505729eae9bbe`; files replaced 17 October with the shared Tab fix), with the re-signed
  two-platform `release.json`.
  The website offers it since 17 October 2026 (`b0cef83`, see "Website live" below).
  **Mac 2.1.0** (build `2.1.0-541c77c-20261025T211119Z`) replaced it on 26 October 2026; the website offers 2.1.0 since
  that morning (see "Current release state").
- **For Windows:** `macos/WINDOWS_HANDOFF.md`. Tasks of 26 October 2026: 1 to 3 done that morning (the website's Mac
  download, [[mac_updates]] evidence and records); 4 (FINDINGS F37): the owner chose "1. a" (the reads at the same
  time), in the shared source for the next release, Mac check [[mac_updates]] CHG-20261026-01. Task 1 of 16 October done on 16 October 2026: the 22 Mac corrections are in the
  shared source exactly as written (`9aeda0a`, UI build `ff3fbb8`; F13, F15, F18–F22), plus a follow-up so Tab
  no longer stops at a closed section of a dialog in Edge/Chrome (`71f0b5d`, `e4fc176`); the Mac build reports all
  22 "already in the shared source" ([[mac_updates]] CHG-20261016-01/02).
- **Mac findings, owner-approved on 17 October 2026, all in source** (UI build `f4e8c82`; for the next release of
  both platforms; Mac checks [[mac_updates]] CHG-20261017-01 to -06):
  - F23: a filled one- or two-bubble question is read from its centre and flagged (`d910ae6`,
    [[Knowledge/CRATOR/05_Decisions/ADR-034 - Centre Look for One- and Two-bubble Questions|ADR-034]]).
  - F24: a sheet lined up by wrong corner marks is refused, or flagged **Alignment unsure** (`ea7a549`,
    [[Knowledge/CRATOR/05_Decisions/ADR-035 - Wrong Marker Frames Refused or Flagged|ADR-035]]): on the owner's batches
    23 wrong frames refused and 8 flagged, no correct sheet refused in any measurement.
  - F27 Question Analysis with an empty set (`7bfffdd`), F33 bulk Undo (`2f1786e`), F36 every worker used
    (`b50323e`), Tab in dialogs that can never stop (`179a4d8`), and F2–F6, F8, F10–F12, F14, F16, F17, F25, F26,
    F28–F32, F34, F35 (commits of 16–17 October; `git log` names each). F1 stays as decided, F9 is Mac-only, F7 is
    settled by the UI build. The 2.0 packages keep carrying no Gemini key (owner rule since 17 October).
  - Full suite after F24: 11,290 tests, 0 failures (11 known skips).
  - **Reading speed** (owner: a reading change may cost at most 2%), sheets per minute on the idle i7-14700K, median of
    6 alternating rounds, before these changes (`b50323e~1`) → now (`ea7a549`):

    | Batch | 18 workers (Balanced) | 27 workers (Maximum) |
    | --- | --- | --- |
    | EBSR002 (1,289) | 11,934 → 11,895 (−0.3%) | 12,338 → 12,433 (+0.8%) |
    | EBSR125 (447) | 9,322 → 9,375 (+0.6%) | 9,593 → 9,489 (−1.1%) |
    | RBSR018 (543) | 10,546 → 10,403 (−1.4%) | 10,518 → 10,204 (−3.0%) |
    | EBJR002 (403) | 9,455 → 9,386 (−0.7%) | 9,214 → 9,470 (+2.8%) |
    | 5,000 benchmark sheets | 7,198 → 7,198 (0.0%) | 7,285 → 7,285 (0.0%) |

    At 18 workers the worker split is unchanged, so the difference is F23 + F24 alone. Measured step by step
    (8 rounds each), F23 + F24 cost 0.0% / −0.2% on RBSR018 and −0.4% / +0.5% on EBJR002 (18 / 27 workers); the
    27-worker swings of the short batches come from F36's uneven split alone (RBSR018 −2.8%, EBJR002 +2.9%), which
    gains nothing on long batches on this 20-core PC (5,000 sheets: 7,285 both ways). CPU per sheet, one thread:
    F23 at most +0.7%, F24 +0.10% to +0.25%.
- **Windows checkout made standalone (16 October 2026):** `OMR_launch` was a git worktree of `OMR`; its `.git` is now
  a full copy of `OMR\.git` (the old pointer file kept as `.git/worktree-pointer.backup`), every branch tracks
  `origin`. The owner's local-only files from `OMR` and `OMR_site` were copied in; they are git-ignored, so GitHub
  does not carry them. Folder layout, local-only files and the sibling film/tutorial projects:
  [[Knowledge/CRATOR/07_Reference/Workspace and Local Files|Workspace and Local Files]].

## Current release state

- **CRATOR 2.1.0 for Windows, published 26 October 2026, 00:01 IST** (GitHub: 2026-10-25 18:31 UTC; the feed's
  release date is 2026-10-25) in the public `SiddiumCore/CRATOR-releases` v2.1.0 (marked latest), from `launch` `2171114` (production build
  `2.1.0-2171114-20261025T172843Z`, publisher Eleway, `-NewLauncher`), signed by the owner with `rel-2026a` through
  `build/nuitka/Publish-CRATOR.ps1` (owner's go: "5. a", 25 October 2026):
  - `CRATOR-Setup-2.1.0-win-x64.exe`: 198,993,544 bytes, SHA-256
    `1fc1e4a00e03cfec64fc50a87b05067b316cafa59bed57e2dd6398a21dae81d0`. Not Authenticode-signed.
  - `CRATOR-2.1.0-win-x64.zip` (= `CRATOR.zip`): 229,928,133 bytes, SHA-256
    `96a368b2054dd3c05a28f4bc63002c96932661066bcc3135653c5732725f4fd8`. `release.json` 393 bytes (lists Windows
    only until the Mac adds its entry), `minVersion` 2.0.0.
  - New launcher `99f911ac...` with the app icon (ADR-037): Windows 2.0.0 copies download the update, then ask for
    the installer once; the release notes say so.
  - Checked before publishing: full suite 11,350 (one version-pinned test fixed, then 97/97 in its file), release
    gates on TEST builds 2.1.0 and 2.1.1 (static; initial with paid and demo keys and tamper; 18 sample sets identical
    to both source environments; startup; speed: built 4.69 s against source 5.15 s for 300 sheets, -8.9%; update to
    2.1.1 committed, forced rollback, read-only install; installer old to new), then the script's own feed and hash
    check and packaged smoke test. Checked after: GitHub asset digests equal the local SHA-256 values, the latest
    `release.json` serves 2.1.0, the live Download page links the 2.1.0 installer (download starts, `MZ`), the live
    tab icon is the new favicon. Evidence: `dist/nuitka/2.1.0-2171114-20261025T172843Z/` and
    `D:\AI_Models\Atlas_HQ\state\review\crator\release_2.1.0\evidence\`.
  - Mac 2.1.0: published the same morning, next bullet.
- **OMR CRATOR 2.1.0 for macOS, published 26 October 2026, 02:57 IST** (uploaded 02:56 to 02:58 IST, GitHub
  2026-10-25 21:26 to 21:28 UTC) in the same public v2.1.0, beside Windows 2.1.0. Production build
  `2.1.0-541c77c-20261025T211119Z` (paid, minimum macOS 14.0, ad-hoc Apple signature; commit `541c77c` = the shared
  source of `25d2a5a` plus the Mac commits `6970acc` and `541c77c`), owner-signed with `rel-2026a`:
  - `CRATOR-2.1.0-mac-arm64.zip` (= `CRATOR-macOS-arm64.zip`): 268,893,710 bytes, SHA-256
    `08bf647ae882bc75c4806b806259fb09e0a7cfe2c2e43e9f4e69d3db6d51cb49`, plus its `.sha256`.
  - The re-signed two-platform `release.json` (589 bytes, SHA-256 `b0ac42d3...9b5306db`, lists `win-x64` and
    `mac-arm64`, the Windows entry unchanged) and `release.json.sig` (`f53f864e...618560b6`).
  - Mac checks: `macos/run_tests.sh` 11,334 passed; the TEST build of the same code passed 14 of 14 gates; the
    uploaded ZIP extracted again: codesign valid, tamper check ok, self-tests agent 14/14, runner 8/8, Mac 11/11; every
    [[mac_updates]] item verified (`macos/PARITY.md`). Reading on the Mac with P1: +96% to +135% on the 1,200-sheet
    Olympiad set and the owner's EBSR125 and RBSR018 batches, the 300-sheet benchmark -0.96%. Full record:
    `macos/Mac_Progress.md` section 9.
  - Checked from Windows (26 October 2026, about 04:27 IST): GitHub's digests equal these SHA-256 values; the latest
    `release.json` lists both platforms; the website's Mac card links the 2.1.0 ZIP and shows its SHA-256 (website
    deploy `81914f21`, only the Download page changed); a fresh download is 268,893,710 bytes with that SHA-256.
    The release is still mutable (`isImmutable` false).
- **CRATOR 2.0.0 for Windows, published 13 October 2026** (16:12 IST) in the public `SiddiumCore/CRATOR-releases`
  v2.0.0, from `launch` `17ac478` (production build `2.0.0-17ac478-20261013T101214Z`, publisher Eleway), signed by the
  owner with `rel-2026a` through `build/nuitka/Publish-CRATOR.ps1`:
  - `CRATOR-Setup-2.0.0-win-x64.exe`: 199,763,625 bytes, SHA-256
    `9d53aa4d74df8c3621014598101d47a12b921b8f9e78ce7e64283fc96d6dfab1`. Not Authenticode-signed (checked), so
    Windows SmartScreen may warn until a code-signing certificate exists.
  - `CRATOR-2.0.0-win-x64.zip` (= `CRATOR.zip`, the updater's asset): 230,688,450 bytes, SHA-256
    `d75ac05d963edc715a6d4ba799db0f32b6a366bd126cdc47f7f5a68d1bc4d7f0`.
  - Before the upload the script verified the signed `release.json` against the files
    (`tools/release/publish_checks.py verify`) and ran the packaged smoke test (agent and runner self-tests passed);
    afterwards GitHub served the same `release.json` as the latest. Since 16 October that release's `release.json`
    lists both platforms (Mac entry added, Windows entry byte for byte).
  - Local copies: `dist/installer/` and `dist/nuitka/` (ZIP, package, evidence folder
    `2.0.0-17ac478-20261013T101214Z`). The owner decided to publish; the earlier TEST-candidate gate record,
    including the whole-command speed gate, stays in [[Knowledge/CRATOR/03_Architecture/Release Build|Release Build]].
  - The installed Windows 2.0.0 legal pages give the grievance e-mail `shop.eleway@gmail.com`. From `97cf8b1` the
    source, the website and the Mac 2.0.0 build use `abhinavbhardwaj.work@gmail.com` (the committed `web/dist` too
    since `ff3fbb8`); the next Windows release brings it to Windows.
- **Next Windows release:** `build/nuitka/build_release.ps1 -Production -Unsigned` compiles unattended, then the owner
  runs `build/nuitka/Publish-CRATOR.ps1` (one hidden passphrase prompt: sign, check, upload, switch on the website
  download, deploy the website). Steps in `build/nuitka/README.md`. Never replace bytes under a published version.
  The first release after 2.0.0 adds `-NewLauncher` once (the inspection fixes U2 and U4 changed the launcher), so
  2.0.0 users install it with the installer once; commit the rewritten `build/launcher/launcher.lock.json` after it
  ([[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]).
- The v1.2.0 Windows candidate (5 October 2026) was never published; its ZIP was deleted in the owner's cleanup on
  15 October 2026 (validation records below). The v1.x releases stay on the private repository's GitHub releases.
- On `launch`, `web/dist/` and `docs/` are synchronised with each UI change (`docs/` also keeps
  `contact_info_extraction_plan.md`).
- **Licence server live on the owner's domain `eleway.in`** (first deploy 12 October 2026). Worker `crator-licence`
  answers only on `crator-api.eleway.in` (app API) and `crator-admin.eleway.in` (admin panel) as Workers Custom
  Domains; its `workers.dev` and preview addresses are off (checked: Cloudflare error 1042). D1 `crator-licence` has
  migrations 0001–0006; the daily cleanup runs at 02:17 UTC. The admin host sits behind Cloudflare Access (Google
  login or one-time PIN, owner email only); the Worker also checks the Access token, and the Google Sheet export
  uses its own export-only service token. Licence signing key `lic-2026a` is active (`lic-2026b` is the offline
  spare); release keys `rel-2026a`/`rel-2026b` are passphrase-protected and kept by the owner. Secrets exist only
  in Cloudflare and the owner's offline copies, never in the repository. On 13 October 2026 the self-serve demo
  (ADR-028), the lifetime licence (ADR-029) and the redesigned admin panel (`35f2086`) were deployed (migration 0005
  applied first). Checked from outside: unknown API paths 404, `/v1/demo-request` 404, admin paths on the API host
  403, the admin host redirects strangers to the Access login.
- **Lifetime licence** (13 October 2026, `329c088` source, `8abf009` UI build, ADR-029): a paid PC activates once and
  never needs the internet again (36,500-day leases, no renewal, no reminder, no clock lock; signed expiry still
  respected); no remote "Move here" (`release_first`); reset or released PCs get a signed cancellation when they
  next connect; offline files renew and release with public-key verification (`LEASE_VERIFY_KEYS`). Live.
- **Self-serve free demo** (13 October 2026, `a9002e9` source, `b3f6824` UI build, ADR-028). Live. Since 13 October
  (in 2.0.0) the demo asks for name, mobile and e-mail, with GST and billing details optional; they are stored on
  the demo's key and the admin panel shows, edits, searches and exports them
  ([[Knowledge/CRATOR/05_Decisions/ADR-031 - Demo Contact Details|ADR-031]], migration 0006 deployed 13 October 2026).
- **Website live on `https://crator.eleway.in` with downloads on** (13 October 2026): a static Worker `crator-site`
  (Workers static assets, custom domain, no workers.dev) whose only code answers video byte-range requests for
  iPhone/iPad Safari. `SALES_OPEN` is true and the download is the v2.0.0 installer with its SHA-256. Headline "Scan
  over 6,225 sheets in just a minute. Your work 11X faster" (basis `website/SPEED.md`, claims W01/W23 in
  `website/LEGAL_CLAIMS.md`), the v2 film (W22), Eleway's business details with the GSTIN, footer FAQ link (checked
  live 16 October 2026). Built and deployed from `website/` in `OMR_launch` (branch `site` is merged into `launch`;
  no separate folder); the publish script switches the Windows download for each new release.
- **Mac download and new Download page live** (17 October 2026, `b0cef83`, owner-approved, Worker version
  `8fed19af`): `MAC_DOWNLOAD_URL`/`MAC_DOWNLOAD_SHA256` in `website/config.json` (v2.0.0 Mac ZIP, checked against
  GitHub's asset digest), the home FAQ and How it works say Windows or Mac. The Download page has a card per computer
  (the visitor's lights up with a slim line and "Your computer", found in the browser only), five install steps per
  computer with drawn screens and a real CRATOR capture (`website/make_download_shots.py`), and "Plan a few minutes for
  the first start" on the Mac (claims W24, `website/IMAGE_AUDIT.md`). Also the SHA-256 wraps on phones and the activation
  page has the `release_first` text. 43 of 43 behaviour checks on the live site. **For a new Mac version, update the
  two `MAC_` values by hand**: `Publish-CRATOR.ps1` switches only the Windows link. The Terms line about reinstalling
  stays unchanged (owner).
- **Shop: Cashfree checkout and automatic GST invoices, built but closed** (17 October 2026, `d093b81` to `68e597f`,
  [[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices|ADR-036]]). Production `SHOP_OPEN`,
  `CHECKOUT_OPEN` and `INVOICES_ON` are false and migration `0007` is not applied to the production D1 (with
  `CHECKOUT_OPEN` false the website has no `/buy/` page: 404, checked 23 October 2026); the sandbox test copy runs on
  `siddharthkandwal-work.workers.dev`. Go-live waits on the owner (Cashfree USD enablement, Resend and DNS, the CA's
  answers, the lawyer's review): [[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]]. Never flip a production
  switch without the owner's explicit go.

## Generic platform update (3 October 2026, source only)

The owner asked to turn CRATOR from a Olympiad-only tool into a generic OMR
platform without losing speed or accuracy. That work is in source (local git,
branch `master`), tested on Windows, and **not yet versioned, packaged or
released**. Map: `Knowledge/CRATOR/03_Architecture/Generic Platform.md`;
decisions ADR-011…ADR-020 (ADR-019 Light marks, ADR-020 in-app Guide).
Guide authoring: `Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring.md`; tooling `tools/guide/` (synthetic
demo generator, screenshot capture, `node tools/guide/check_content.mjs`); challenges: Handwriting Reading
Challenges, Generic UI and Output Challenges.

- **Templates library** (ADR-011): any sheet is a template (`template.json`
  with a `crator` block: bubble fields, zones, review settings). Built-ins
  (Olympiad, 50 questions + four designer sheets) are read-only; user templates
  live in the user data folder. Gallery with thumbnails, import/export,
  duplicate, test on samples.
- **Template drawer** (ADR-015): upload PDF/image, align by corner markers
  (synthetic clean marker), auto-detect bubble grids, barcodes, QR, ICR combs;
  zones named by position (`barcode_1`, …); test and save.
- **Sheet designer and printing** (ADR-017): design printable sheets in mm
  (markers, logos, barcodes/QR, names, name/ID grids, MCQ/numeric blocks), lint,
  PDF; print N blank sheets with serials or one sheet per list row.
- **Zones** (ADR-013): barcode/QR read only inside zones (zxing-cpp); boxed ICR
  CNNs (~0.3 ms/char) in the sheet workers; free handwriting via Gemini or the
  offline PP-OCRv6 reader in its own processes.
- **Runner** (ADR-012): processes × threads; 3,740 sheets/min with 8 workers and
  4,753 with 20 on the i7-14700K (401 Olympiad sheets, 4 October 2026),
  identical results for any split. On the owner's 1,289 EBSR scans with his
  template: 5,297/min with 24 workers (reading phase; 4,923 including start-up and
  export). Measure with `tools/bench_speed.py` on an idle machine (Test and Release Gates).
  Worker processes opt out of Windows background throttling (`src/utils/power.py`): without it, a run started
  from an agent in a background console window ran on the efficiency cores only (21 s instead of 14.6 s).
- **Results/review** (ADR-014): run record in `<output>/.crator`, review grid,
  sheet viewer that zooms to the clicked field, audited edits, re-export; a
  re-run builds its record aside and swaps it in only on success.
- **Evaluate** (ADR-016): answer keys (typed, pasted, Excel, master sheet),
  negative/partial marking, sections, grades and ranks, Excel/CSV and an
  in-depth PDF analysis.
- **Calibration** (ADR-018): test 1–12 sample sheets, nudge or auto-calibrate,
  then process all.
- Owner review round 2 (4 October 2026), all done:
  - **Editors (drawer and designer)** work like a desktop graphics tool:
    - collapsible tool rail with names, key caps and delayed rich tooltips (one portal tooltip layer for the whole app, `ui/TooltipLayer.tsx`);
    - options bar (position, align/distribute/match size, lock, hide, duplicate, delete, smart guides, shortcuts);
    - properties above layers (lock and eye per layer), and a status bar with working zoom (−, %, +, fit, 100%);
    - marquee and multi-select, smart guides (Ctrl during a drag moves freely), Space/hand pan;
    - keys: wheel scrolls, Ctrl+wheel zooms, `?` opens the shortcut sheet, and element keys are the same in both editors.
  - **Lock in place** is kept in templates and designs (`locked: true`): locked items are click-through on the page.
  - **"Use defaults"** on every form and panel, with Undo.
  - **Instant edits** everywhere: typed values apply after a short pause, Esc reverts, one undo step per field.
  - **Templates:** clicking a card uses it; a zoomable preview; menus render in a portal and are never clipped.
  - **Results:** multi-select with bulk verify/unverify/set/revert/export/copy (with Undo); instant field edits with race protection; a truthful sidebar badge; an "Unclear handwriting" filter.
  - **Review and the template test** show zones outside the marker frame (`view_extent`), e.g. the mobile and date boxes below the EBSR markers.
  - **Drawer vision** for the EBSR layout (faint pink rings: colour-aware matched filter): every field correct on 28/34 sheets, the remaining 6 being absent sheets whose filled "Absent" bubble is not proposed. The drawer also shows the scan around the frame (`reference_full.jpg`, `ZONE_MARGIN` 0.5) and detects/snaps ICR combs there.
  - **Paper type (AA/BB/CC/DD):** a "Paper type / set" quick setup reads each column down and joins them into one value ("BB"; `tests/test_paper_type.py`). Grading then offers sets AA, BB, CC, DD.
  - **ICR/handwriting zones:** an optional "Flag unclear handwriting" (`flagUnclear: false` reads but does not flag).
- Owner review round 3 (4 October 2026), all done:
  - **In-app Guide** (`#/guide`, `web/src/guide/*`): 14 chapters covering every screen, button and option, with worked
    examples, troubleshooting, a full shortcut reference and 65 screenshots of synthetic demo data
    (`web/src/guide/shots`). Instant search, deep links, print; F1 opens the current screen's chapter; "?" links beside
    page titles (new tab in the editors and an open Evaluate batch). Lazy chunk: no start-up cost.
  - **Offline handwriting**: word gaps and the `.` `'` `-` `,` of names no longer make a value "unclear". Owner's
    1,289-sheet EBSR batch: 88 flagged → 29, all genuine (misreads, shifted or crossed-out names), values unchanged.
  - **Results**: why a sheet needs review (status reasons, "Needs review because" list, filter tooltips, a Wrong
    format chip, chip counts count sheets); an issue filter zooms to that issue; handwriting Read / Continue (n left) /
    Retry (n) / Read again (keeps earlier values when a re-read fails), Stop reading, re-attach after leaving; "Back to
    <student>" from Evaluate. Stopping handwriting during processing keeps what was read.
  - **Evaluate**: one scoring choice per question; × delete on set chips; output folder for graded files (`outputDir`,
    `/api/eval/open`); Students state in the URL (back returns to the student); Undo for copy/clear/remove section;
    first grade band from an empty list; key import merges per field; the Excel key template uses the on-screen key.
  - **Templates / designer**: "Draw on a scanned template" / "Design a new template"; elements stay inside the marker
    area; markers at least 6 mm (older designs still open and print); stepper arrows; no printed "LOGO" placeholder;
    real-date check.
  - **Drawer**: one column per answer for Choice blocks; Shift/Ctrl+drag moves; renaming a block renames its columns;
    offline handwriting by default; auto-detect continues the numbering and skips the printed "how to mark" example;
    built-in templates are read-only on every panel; unique duplicate names.
  - **Smaller**: dialogs focus the right button and return focus (also after menus); Process elapsed time survives
    leaving the screen; compression Stop is a calm notice; Settings shows where `gemini_config.json` is; plurals.
  - Verification (4 October 2026): `pytest tests` 674 collected: 671 passed, 0 failures, 3 skipped; `src/tests` the same 16 legacy
    failures; `tsc` clean; speed on 401 Olympiad sheets 3,740 sheets/min (8 workers) and 4,753 (20); browser QA of
    every screen in light and dark (agents' checks plus a final pass); `web/dist` and `docs/` identical (active assets
    `index-D_mIATVV.js`, `index-CwIJ_hCm.css`, lazy `GuidePage-DNbNb_2u.js`). Mac item CHG-20261004-02.
- Light marks setting (4 October 2026, owner request: a thin light pen circle in a roll-number grid was read as blank),
  done (ADR-019):
  - **Template setting "Light marks"** (`crator.review.lightMarks`: Standard / Sensitive / Very sensitive, stored only
    when above Standard) in the drawer's Template settings > Reading and in the test window's Calibrate bar (the same
    samples are re-read live). Each level shows example bubbles from pen fill to an empty bubble, read ones in teal up
    to a "read up to here" line; the examples and their table come from the real engine
    (`src/tools/make_light_mark_examples.py`, checked by `tests/test_light_marks.py`).
  - **Engine**: Standard is unchanged (1,964 of 1,964 sheets/files identical). A higher level takes a second look only
    at questions Standard leaves blank (centre ink relative to the question's paper), so it never changes an answer;
    every answer it reads is flagged "Light mark: read because Light marks is set to Sensitive" (Results filter
    **Light marks**). Owner's 1,289 EBSR sheets: Sensitive adds 44 flagged answers on 32 sheets, Very sensitive 117.
  - Also: "Unclear-mark sensitivity" says it decides which marks are sent for checking; the test window compares with
    the template's saved settings; saving a design keeps its reading settings; guide sections and 5 screenshots
    updated plus one new (`drawer-light-marks`). Two small fixes found on the way: the chosen option of a segmented
    control keeps its keyboard focus ring, and the Results table's open row no longer turns see-through in the dark
    theme when the table is scrolled sideways.
  - Verification: `pytest tests` 687 collected: 684 passed, 0 failures, 3 skipped (13 new); `src/tests` the same 16 legacy failures;
    `tsc` clean; browser checks in light and dark (drawer panel, read-only template, keyboard, calibration re-test,
    Results reason); CPU per sheet at Standard unchanged, +1-5% at the higher levels. Mac item CHG-20261004-03.
  - Follow-ups (independent review found no defects): "Flag sensitivity" is now "Unclear-mark sensitivity" in the
    test window too (one name everywhere); choosing the active Light marks level or a stepper at its limit adds no
    undo step and runs no re-test; the test endpoint falls back to defaults for malformed saved values (was a 500);
    built-in preset thumbnails are rendered as printed, without the LOGO box; the guide notes Fn+F1 on a Mac and
    that single-bubble questions never use the light look; guide screenshots re-shot from the current demo data.
- Owner review round 4 (5 October 2026; `f307b36` source, `2d3be16` UI build; in the rebuilt v1.2.0 ZIP):
  - **Checked sheets** (ADR-021): Evaluate option "Checked sheets (images)" writes one JPG per student, the
    straightened scan with a score header and the marking (green right, red wrong, blue the missed answer, dashed
    amber the answer of an unattempted question, badge and marks beside each question); the student dialog's Checked
    sheet view draws any student on demand. Spawn pool in the grading child: about 6,900 images/min (300-dpi scans)
    and 9,600/min (150 dpi) on 27 workers for the 50-question Quick test (`tools/bench_checked.py`), about 5,900 and
    8,300 for the 100-question Standard exam. Badges are never placed nearer the next
    question's number than their own bubbles; tightly packed columns (EBSR) show boxes only.
  - **Designer layout error on another PC** ("No module named 'reportlab.graphics.barcode.code93'"): reportlab
    imports its barcode modules from strings, invisible to PyInstaller; `CRATOR.spec` now bundles all of them. New
    **packaged self-test** (`CRATOR.exe --self-test`, `CRATORRunner.exe --self-test`, `src/utils/self_test.py`,
    run by `agent/smoke_release.ps1`) exercises everything a frozen build can miss (imports, barcodes, designs with
    read-back, PDF, Excel, zxing, pdfium, ICR, offline handwriting, checked-sheet fonts, handwriting plan).
  - **ICR reviews** (ADR-022): comb segmentation fixed for boxes a few px apart (EBSR date borders found 857 → 1,223
    of 1,284 sheets; exact dates 761 → 820); reasons name the box and the second reading ("box 7 is 7 or 1"); optional
    **Expected value** per ICR zone (every box filled, or a date with a real-calendar check, chip "Invalid dates");
    with it, EBSR date flags 945 → 772 with no more misses. Mobile flags stay about 70%: on the current model every
    looser rule measured (lower threshold, ensembles, PP-OCR second opinion, retraining) lets proportionally more
    wrong numbers through, so the owner chose to keep the rule strict (5 October 2026).
  - **Guide**: Esc closes it and returns to the screen it was opened from (a guide in its own tab closes the tab).
  - **Offline-first handwriting, AI optional** (ADR-023): Process "Handwriting: Offline | AI | Off" (AI only once a
    key exists; shown only for templates with handwriting boxes); "Gemini" only in Settings → AI handwriting
    (optional) and the guide's Set up AI section; Results follows the recorded reader (Read with AI / Read again);
    drawer and designer engines Offline / AI; Test on samples follows the choice.
  - **Process screen** (features taken from the owner's mock-ups, the current design kept): Processing performance
    Balanced / Maximum / Custom; template chips; live Ready checklist; arrows on Recent results; optional "New dated
    folder for each run".
  - **Attribution**: the original author's header lines removed from the code, README rewritten for CRATOR, the
    old upstream `HOW TO RUN GUIDE/` folder (OMRChecker's documentation, notes and test scripts; unused) deleted on
    the owner's decision, the upstream MIT notice kept in `THIRD_PARTY_NOTICES.md` (the licence requires it).
  - Verification (5 October 2026): `pytest tests` 780 collected: 777 passed, 0 failures, 3 skipped; `src/tests` the
    same 16 legacy failures; `tsc` clean; guide check 14 chapters, 615 ids, 70 screenshots, no problems; speed on the
    owner's 1,289 EBSR scans 4,528 / 5,389 / 5,436 sheets/min with 8 / 18 / 24 workers (reference 4,456 / 5,290 /
    5,297), 5,171 with 24 and two ICR combs. Mac items CHG-20261005-01…04.
- Owner review round 5 (6 October 2026; `6e6ad2e` source, `43a7f11` UI build; the owner asked not to build the ZIP yet):
  - **Editor zoom** (drawer and designer, `web/src/lib/zoom.ts`): Ctrl+wheel 10% per notch, anchored under the cursor;
    pinch follows the fingers; −/+ step a finer ladder (…, 75, 80, 90, 100, 110, 125, 150, …).
  - **Each handwriting box's own engine wins** (ADR-023 amendment): Process "Handwriting" is **As set in the template**
    (default) | **Offline only** | **Off**; a box set to Offline is never sent to AI; without a key a run reads AI boxes
    offline (several-value boxes blank) instead of failing.
  - **ICR** (ADR-022 amendment): segmentation recovers faint strokes and ink on printed borders; digits are read by two
    models (new `icr_digits_b.onnx`; a box they read differently is unsure; "Every box filled" accepts from 0.85); a new
    **Class (1 to 12)** expected value reads a class box as a whole (4, 04, 4th, IV, 4A -> 4; new `icr_class.onnx`, 97% on
    140 real boxes); a new **Same on every sheet** option for exam dates and centre codes (`icr_differs`, "Differs from
    other sheets"). On the owner's 1,289 sheets with the ICR_TEST zones set accordingly: 581 sheets OK (45%) instead of 0;
    mobile flagged 38% (71% before), class 10%, date 26%; on 400 hand-checked values no wrong value was let through.
    Research: no small offline model reads handwritten boxes better than a per-character CNN with good segmentation
    (PP-OCRv6, TrOCR and small VLMs compared); models trained only on synthetic data (`src/tools/train_icr_ensemble.py`).
  - **Evaluate calculations audited**: an independent oracle (exact fractions) matched the engine on 4,000 random and 500
    boundary cases, the output files and the API; 17 defects fixed (most serious: totals added rounded section marks,
    so a 12 could be 11.999999, splitting ties and failing a student exactly on the pass mark). `tests/test_scoring_oracle.py`.
  - **Checked sheets** (ADR-021 amendment): green around every option of the correct answer (filled = marked, empty =
    missed), red around wrong marks, no blue; a 128 px header strip without rank or file name; the Grades & ranking
    "Student details" list is ordered and sets what identifies the student on checked sheets, report cards, PDF and Excel.
  - **Local AI assistant**: researched, not built (discussion with the owner pending): retrieval over the guide (a 300M
    embedding model found the right section in the top 3 for 30 of 30 test questions) is the safe core; a small local
    LLM (Gemma 4 E2B / Qwen3.5-2B, 1.3-3 GB, 10-40 s per answer on office PCs) could summarise on top, with guardrails.
  - Verification (6 October 2026): `pytest tests` 856 collected, 853 passed, 0 failures, 3 skipped; `tsc` clean; guide
    check 14 chapters, 616 ids, 70 screenshots, no problems; speed on the owner's 1,289 scans 5,456 sheets/min without
    ICR (24 workers), 5,084 with the three ICR zones. Mac items CHG-20261006-01…04.
- Owner review round 6 (6 October 2026; `42d0a48` source, `38182e0` UI build; no ZIP):
  - **Checked-sheet header made visual** (ADR-021 amendment): Grades & ranking → Student details is a full-width panel;
    rows drag by a grip (↑/↓ and Alt+↑/↓ too); under the list a live preview of the real header strip
    (`GET /api/eval/checked-header-preview`, pixel-identical to the sheet), real details with the last grading's marks or
    labelled example marks; Results tab hint "Top of each sheet: … — Change".
  - **ICR research for the owner** (no code change): without a learned model, digits cannot be read reliably (on 1,420
    real digits: template matching 77.5%, classic k-NN/HOG 94%, the CNN ensemble 99.4%; a whole 10-digit number 8% /
    54% / 94%). 84% of the flagged mobile numbers are read right, nearly all with one doubtful box. Learning from
    corrections (73 corrected sheets, tested on 73 unseen) cut date flags 65% -> 47% but helped mobiles little: kept
    for a later decision. Owner-approved paid AI test, 50 sheets, one request per sheet with Mobile + Class + Date:
    $0.047 (~$0.00094 per sheet, ~$1.22 per 1,289), 2.3 s per request; AI right 97.7% / 100% / 91.7% with few flags
    but 5 confident errors in 139 values (offline: 1). AI and offline agreeing would be the safe combination (not
    measured yet).
  - Verification: `pytest tests` 857 collected, 854 passed, 0 failures, 3 skipped; `tsc` clean; guide check 14
    chapters, 616 ids, 71 screenshots, no problems. Mac item CHG-20261006-05.
- Owner review round 7 (6 October 2026; `d9c69d6` source, `b6ac31f` UI build with active assets `index-w4aO2xJz.js`,
  `index-BzbaxU0h.css`, lazy `GuidePage-C-Q0pbwS.js`; no ZIP):
  - **Checked sheets**: no "Checked with CRATOR" and no date and time in the header (owner's request); the top line is
    the test (and set), a set note and the legend. `DRAWING_VERSION` in `src/scoring/checked_sheets.py` is part of the
    checked-sheet and header-preview ETags, so a browser never keeps an image drawn the old way after an update.
  - **AI requests at once: 1 to 268** (was 1 to 16; the owner's key allows 10,000 requests a minute and he set the
    ceiling at 7,000): `src/utils/ai_rate.py`, mirrored in `web/src/lib/aiRate.ts`. Settings says what the number means
    per minute at 2.3 s an answer (8: about 209; 268: about 6,991). Every attempt of a reading, retries included, passes
    a sliding one-minute limiter of 7,000 (per reading process). Pages are aligned on at most 24 threads
    (`ALIGN_THREADS`; handwriting reading and the contact-details-only reading), so only the small crops wait for
    answers: at 268 a whole page per waiting sheet would have held gigabytes. Load check: 60 sheets at 100 at once with a 0.4 s fake AI, 24 aligning and 49 waiting at most.
  - **Discussed, not built**: one AI request per sheet already carries all its AI boxes, and one large box with several
    values is one image; the drawer shows the scan outside the frame only for templates aligned from a scan (the owner
    will draw a new template to add a Name box below the frame); training the ICR models on the owner's sheets with
    their linked spreadsheets (owner: may ship to all clients as weights only; the data never enters the repo) is
    planned and waits for the data location.
  - Verification: `pytest tests` 863 collected, 860 passed, 0 failures, 3 skipped (6 new); `tsc` clean; guide check 14
    chapters, 616 ids, 71 screenshots, no problems; browser check of the Settings field in light and dark (1, 8, 100,
    268, 500 → 268, Use defaults) and of a run started at 100 at once (the worker gets `--infoThreads 100`; no AI call);
    independent review of the diff (its one finding, the contact-only reading's alignment, fixed). Mac item
    CHG-20261006-06.
  - Measured after the round (7 October 2026, owner-approved):
    - **AI reading next to bubble reading** (1,200 copies of `inputs/Input_1.jpeg`, Olympiad template, 24 workers,
      fake AI answering in 2.3 s; `tools`-style script in scratch): bubble reading alone 5,330 sheets/min; with an AI
      reading at 8 at once 5,180 (-3%), at 50 4,320 (-19%), at 268 2,890 (-46%; below-normal priority for the AI
      process only 3,160). Cause: the AI reading straightens every sheet again itself (0.23-0.26 CPU s a sheet, as much
      as the bubble reading), so a fast AI reading competes for the CPU. Memory is not the problem: about 0.5 GB at
      268. Fix proposed to the owner: let the bubble workers cut the AI boxes (they already hold the straightened
      sheet and save its matrix `M`), and read with `M` from the run record on Results.
    - **One picture per sheet** (paid, $0.021; the same 50 hand-labelled EBSR sheets and boxes as the 6 October test,
      the three boxes stacked in one 554x255 picture under "ZONE n" bands): 1,355 input tokens a sheet instead of about
      3,700, $0.00042 a sheet ($0.54 per 1,289 instead of $1.22), median answer 1.81 s instead of 2.30 s; right
      Mobile 42/43, Class 48/48, Date 47/48 (separate pictures: 42/43, 48/48, 44/48); wrong and not flagged 2 of 139
      (separate: 5). Built on the owner's go-ahead (`181708d`): `GeminiZoneExtractor._payload` joins two or more boxes into
      one picture (`_joined_groups`, `_joined_picture`; a new picture only past 1,400 px high or 1 MP, so no box is
      shrunk more than on its own); one box is sent exactly as before. The production request is byte-identical to
      the tested one (checked on 10 of the 50 sheets). `tests/test_ai_picture.py`.
    - **The bubble reading hands over how it straightened each sheet** (`bcef904`; UI build `9dc005f`; owner: "if we are stopping a process from
      happening twice then we should do it ... test this and if it causes any problem revert it"): in a run with
      handwriting the agent passes `--hwStage <stage>/boxes` to the bubble run and `--hwCropsFrom` to the handwriting
      reader; each worker writes the sheet's page -> scan matrix (238 bytes of JSON, full precision) or a `.fail`
      marker, the run writes `.done` however it ends, and the reader only opens the scan and cuts its boxes
      (`StagedMatrices`); a sheet without a matrix (no markers, a stopped bubble run: 120 s for the first, 30 s idle)
      is straightened there as before. Pictures and values are identical with and without it (test). First tried
      handing over the cut boxes themselves: dropped, because compressing them cost the workers 4-19 ms a sheet and
      raw files would have meant hundreds of MB on disk for big batches. Measured (same setup as above, two attempts
      each): bubbles alone 5,383 sheets/min, handing over 5,322 (-1%); with the AI reading at 8 / 50 / 268 at once
      -1.6% / -3% / -9% (was -3% / -19% / -46%); the AI reading at 268 used 28 CPU seconds instead of 310, about
      230 MB instead of 500, and finished with the bubbles in 18.5 s (was 25 s). `tests/test_handwriting_boxes.py`
      (10) and the end-to-end run in `tests/test_handwriting_offline.py` (its log must say 0 straightened again).
    - **Reading again on Results reuses the straightening saved with the batch** (`38e9efa`; UI build `72694d5`; owner: "if it's forever then do it,
      if not straighten it again"): the run record keeps `M` for as long as the results folder exists (written once;
      a re-run writes a new record), but it describes the scan as it was. So `sheets.jsonl` now also keeps each scan's
      size and modification time (`scan`) and `M` at full precision (9-decimal rounding flipped single pixels by up
      to 4 grey levels); the Results reading (`--hwRecord`) reuses `M` only while `scan` matches the file. A changed
      scan, and every sheet of an older record, is straightened again. Same pictures and values (tests); ADR-014
      amendment (its field list also said `M` was original→page: it is page→scan).
- **CRATOR's own sheet engine** (7 October 2026, `9d48479`; ADR-024; owner: "try your code maybe you can even improve it… If we
  achieve better results… try it, if not revert… no problem in keeping the license"). The OMRChecker-derived engine
  (about 5,000 lines: `src/core.py`, `src/template.py`, `src/processors/`, `src/schemas/`, `src/defaults/`,
  `src/entry.py`, `src/evaluation.py` and helpers) is replaced by CRATOR's own `src/engine/` (about 1,250 lines:
  `settings.py`, `labels.py`, `sheet.py` `SheetTemplate`, `steps.py`, `marks.py`, `imaging.py`), plus `src/log.py`,
  `src/events.py` and `src/generic/crop_check.py` (CRATOR's crop acceptance, moved unchanged).
  - **Same results:** old and new side by side on 6,886 sheets (OMRChecker samples, mobile tests, `inputs/` with three
    templates, 400 Olympiad sheets, the owner's 1,289 scans with three templates and both Light marks levels):
    0 differences in pages (pixel for pixel), matrices, marker centres, answers and statistics. The runner-level
    comparison (status, issues, values, raw marks, stats, zones, light flags, `M`, size) also found 0 differing sheets.
    Exactness needed `cv2.mean`'s sum × (1/n), floating-point gap accumulation with Python rounding, marker outlines
    drawn before the warp, and float32 corner arithmetic.
  - **Faster:** the marker size is searched only in the four corner regions (same size and positions on 6,858 marker
    sheets), bubbles are measured with integral images, and one template serves all threads of a process. Through the
    real command (`tools/bench_speed.py`, old and new alternated, mean of 2 rounds): 400 Olympiad sheets 6,342/min
    with 8 workers and 8,848 with 24 (old 3,831 / 4,701); the owner's 1,289 scans 6,942 and 11,546 (old 4,001 /
    5,106). One thread: 75.4 → 36.9 ms a sheet.
  - **Licence:** no OMRChecker code or files ship. The marker images were byte-identical to an OMRChecker sample and
    are replaced with CRATOR's drawn marker (404 sheets read identically, straightening moved 0.0 px);
    `THIRD_PARTY_NOTICES.md` no longer carries the OMRChecker licence; the sample scans stay in `samples/` as
    repository-only test data (`samples/NOTICE.md`), never bundled. A copied-code check (every tracked CRATOR Python
    file against OMRChecker at the fork point and today's master) finds only two 3-line template JSON examples with the
    file format's key names.
  - **Removed:** the legacy entry pipeline (`main.py` sends every template through the generic runner; without
    `--template` it reads with the built-in Olympiad template and writes every value the legacy command wrote,
    codes included), `--setLayout` (exits 2 with a message), `auto_align`, debug image windows, the in-process legacy
    contact extraction, the upstream suite `src/tests` (current-product tests moved to `tests/`), and the libraries only
    the old engine used (deepmerge, dotmap, jsonschema, screeninfo; test-only freezegun, pytest-mock, syrupy), plus the
    legacy pipeline's helpers `csv_merge_auto.py` and `Delete_all_the_rest_except_result.py`. A template starting with a
    byte-order mark still loads; whole numbers may be written `666.0` as before. Independent review: no serious
    finding; its minor points are fixed (wrong step option values and a marker larger than every corner are reported
    instead of crashing, the old contact-region limits restored, the packaged self-test now straightens and reads a
    drawn sheet in both executables, dead `SystemExit` handlers removed).
  - Verification: `pytest tests` 941 collected, 938 passed, 0 failures, 1 skipped, 2 documented xfails (36 new); final
    old-against-new comparison after the last edit 6,886 sheets, 0 differing; new `tests/test_sheet_engine.py` (template and settings messages, layout rounding,
    filled/blank/double/thin marks, integral averages equal to `cv2.mean` bit for bit, 8 threads on one template, the
    corner search choosing the whole-page search's size and positions on all 7 bundled marker sheets). Mac item
    CHG-20261007-04.
- **Training the handwriting readers on the owner's sheets** (7-8 October 2026; nothing shipped). Data:
  the owner's `2025_26_Math.xlsx` (Senior Contacts: 9,011 senior sheets with typed parent's name,
  mobile, e-mail) and the 573x810 sheet images from the Olympiad server, kept in the git-ignored
  `Training data/` folder (the Excel, a backup, images, crops, labels, Codex's scripts, the trainers,
  the live dashboard). Codex chose the rows (new tab `Training Selection`), downloaded the images
  and cut the contact boxes with CRATOR's own crop code; labels were checked by cross-trained
  readers and by Codex/Gemini (2-of-3 transcriber agreement on 8,600 rejected lines, owner-approved
  Gemini 3.1 Flash-Lite). Trained: a CRNN line reader, a fine-tuned PP-OCR (exact PyTorch copy of
  the shipped model, drop-in), fine-tuned digit models. On held-out Olympiad test sheets the new
  models were clearly better (e-mails 20.7 -> 40.2 % exact, parent's names 49.0 -> 63.7 %, mobile
  numbers 72.2 -> 80.7 %), but on the owner's EBSR batch (sharper scans; labels by 2 of 3
  transcribers) PP-OCR v2 read names worse (98.5 -> 95.0 %) and the digit models let more wrong
  numbers through unflagged (8 vs 4), and on the synthetic digit benchmark the digit models were
  worse (86.3 -> 80.8 %). Owner's rule "better everywhere or revert": the shipped models stay. The
  cause is the training images (low-resolution thumbnails of one form); the next step is the original
  full-resolution scans of the same sheets (labels already prepared) plus other forms.
  **15 October 2026:** the owner deleted the `Training data/` folder and its scripts (owner's cleanup). Retraining is
  not planned for a long time (many updates come first); the data preparation will be written again then.
- **Read only the unsure handwriting with AI, on request** (8 October 2026, `5c547c3`; UI build `b2346d8`; ADR-023 amendment). The
  offline reader adds a "Possibly crossed out or overwritten" hint (`hw_crossed`); Results offers
  **Read with AI** for the unsure and possibly crossed-out boxes: a key dialog when AI is not set up,
  then a paid-request confirmation, then `POST /runs/handwriting` engine `ai-unsure` (only flagged,
  uncorrected values are replaced, only where AI read text). All AI prompts now ignore struck-through
  writing. Built by Codex to Claude's spec, reviewed (fix: an empty AI answer keeps the offline value),
  `tests/test_ai_unsure.py` (4). Mac item CHG-20261008-01.
- **Read with AI also covers unsure boxed fields** (9 October 2026, `335374b`; UI build `14210eb`;
  ADR-023 amendment). Flagged mobile-number, date and ID combs and class boxes join the same one
  request per sheet; only flagged, uncorrected fields are sent (handwriting included, which also cuts
  what reaches Google). A boxed answer is used only when it fits the field (length, characters, a real
  date, class 1-12), else the offline reading and flag stay. Boxed-only templates work. Built by Codex
  (GPT-6.1-Sol) to Claude's spec, reviewed line by line; `tests/test_ai_unsure.py` now 50 cases; suite
  991 collected, 988 passed, 1 skipped, 2 xfailed. Mac item CHG-20261009-01.
- **Second mark setting** (13 October 2026, `8e7ff4e`; UI build `627027b`; merged `a769ba7`; ADR-030). The owner
  asked for a choice, with pictures, of what CRATOR does with a lighter mark beside a filled bubble. The Process
  screen's new "How marks are read" section holds Light marks and **Second mark**: Flag if strong (default,
  reads exactly as before), Ignore it (a single mark reads as the default; of two marks the darker is kept only
  when the other is clearly weaker; two solid fills or a crossed-out fill stay flagged) and Always flag (lighter
  second marks compared with the column's own print). Eight Codex rounds; the real-sheet checks found what the
  synthetic tests missed twice (302 false flags from generous fills in round 5; crossed-out fills kept in rounds
  6–7). Final check on the owner's 1,289 scans: default 0 changes at all three levels; Ignore 7 resolutions, all
  correct; Always 218 / 722 extra marks (Standard / Very sensitive), sample all real. 8,569 sensitivity tests;
  branch suite 9,542 passed. Mac item CHG-20261013-03.
- **Reading controls** (13 October 2026). Process, the sample test dialog and the drawer now share a
  "How marks are read" disclosure, collapsed by default, with a summary and one browser preference in
  `localStorage` (works in memory when storage is blocked). Text and example captions use everyday words:
  Counted, Left out and Shown to you. The test dialog also tests/saves Second mark and restores it with defaults.
  Guide chapters and synthetic screenshots updated; 12 web component checks, headless Edge checks and the
  Python settings API suites pass. Mac item CHG-20261013-04.
- **Ink is counted only inside the printed ring** (12 October 2026, `fbe8aa8`; UI build `df37942`;
  ADR-027, amends ADR-019). The owner saw outlines "flagged" on a drawn template at Very sensitive:
  the drawer's reading boxes (about 1.44x the printed circle, for shift tolerance) let the centre-ink
  and Light marks squares reach the ring. `marks.ring_inside` finds the clear paper inside the ring
  per block and page (lazily, about 0.2 ms per block) and both ink looks count only that; with no
  clear ring, or a square already inside it, they read exactly as before; the darkness look and all
  constants are unchanged. Synthetic blank questions read: up to 63 of 256 before, 0 after in every
  condition; 154 repository sheets identical at Standard; the owner's 1,289 scans (counts only):
  Standard 2 answers added (real marks inside the bubble), Very sensitive 47 outline reads removed;
  CPU per sheet +0.6% (Standard) / +1.6% (Very sensitive). Ink ON the outline is now never read.
  Drawer: Bubble width/height keep each bubble's centre pixel (`keepCentre`, no half-pixel drift per
  click). Built by Codex to Claude's brief, reviewed; `tests/test_ring_inside.py` (55); suite 1,046
  collected, 1,043 passed, 1 skipped, 2 xfailed. On `launch`: `f080649`, UI build `a8d9855`. Mac item
  CHG-20261012-01.
  - **Generalisation check and finder corrections** (`c7d87d0`, `8bc047a`, same day; the owner asked that nothing be
    fitted to the EBSR sheets). Every available sheet design was read with the old and new engine (as given, with
    1.44x boxes, and 3 px off): on a dense designer name grid the finder took the next row's outline and empty
    bubbles were read; fixed (innermost strong peak, clear paper between the edges, roundness per box, a rejected axis
    searched again). Result: Codex's harsher synthetic sheets read 0 blank questions at Standard and Sensitive in all
    24 cells (first version up to 42, before the ring change up to 306); Very sensitive 1-3 of 368 only under a strong
    shadow (an older Light marks weakness with printed letters, documented); 14 OMRChecker sample designs unchanged
    (the finder declines on bold-letter bubbles); the owner's EBSR sheets identical to the first version; the owner's
    EBJR batch (404, template auto-detected) loses outline reads. Trade-offs in ADR-027: a fill right at Sensitive's
    threshold may need Very sensitive; a faint second mark beside a faint mark read at Standard needs Second mark
    "Always flag". Ring tests 73; full suite 1,048 collected, all passed except the drawer auto-detect timing test
    (unrelated, under load).
- Owner decisions for this update: keep both Gemini and offline handwriting;
  Access export optional and off by default; sample images with personal
  details are blurred in any shared material; local git.
- Verification (3 October 2026, Windows, i7-14700K):
  - `python -m pytest -q tests`: 552 tests, 0 failures, 0 errors, 3 skipped
    (two sample sheets marked as known limits, one environment skip).
  - `src/tests` (upstream suite): the same 16 legacy failures as before the
    generic work (14 obsolete sample snapshots, bubble-dimension edge case,
    `test_no_template`).
  - Speed on 401 Olympiad sheets: 3,643 sheets/min with 8 workers, 4,677
    with 20.
  - `npx tsc --noEmit` clean. `npm run build` passed, and `web/dist` and `docs/`
    are byte-identical (active assets `index-He-zK9cv.js`, `index-EMvYrYMR.css`;
    `docs/contact_info_extraction_plan.md` kept).
  - Browser pass (dark, 1280×720): drawer offline zone, process,
    test-on-samples, finished run and results.
  - Mac items CHG-20261003-01…08 in `mac_updates.md` are pending a real Mac.

## What CRATOR is

CRATOR is a local Windows and macOS OMR application with a React browser UI and
a Python/FastAPI agent on `127.0.0.1:5757`. The Windows 2.0 installation (Inno Setup installer, per user by
default) has a small stable native launcher `CRATOR.exe` at its root, which starts the payload that
`current.json` names: one folder per version under `versions/<version>-<build>/`, compiled with Nuitka and
listed in a signed integrity inventory ([[Knowledge/CRATOR/03_Architecture/Release Build|Release Build]]):

- payload `CRATOR.exe`: the local agent; serves the UI, opens the browser, manages jobs, and handles updates.
- payload `CRATORRunner.exe`: performs OMR, handwriting reading and the other worker operations without requiring a Python installation.

The Mac distributable (2.0.0) is `OMR CRATOR.app`: a native launcher plus the same Nuitka-compiled
`CRATOR`/`CRATORRunner` payload ([[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]]);
user data lives in Application Support, the licence and AI keys in the login Keychain, and Access output uses
bundled Java/Jackcess.

The UI (generic platform source) has seven sidebar entries:

- **Process**: template + scans folder + output folder, test on samples with
  calibration, run with live rate/ETA, optional handwriting (Gemini/offline),
  CSV + Excel (Access optional, off by default).
- **Results**: recent runs, review grid with filters, sheet viewer zooming to
  the clicked field, keyboard correction, audited edits, re-export, read
  handwriting after the run.
- **Evaluate**: answer keys, marking schemes, grades/ranks, dashboard, Excel/CSV
  and PDF analysis.
- **Templates**: library gallery, drawer (draw on a scan), designer (design a
  printable sheet), print.
- **Tools**: JPG compression and input-file matching.
- **Settings**: theme, defaults, Gemini key (Mac: Keychain; Windows: shows where
  `gemini_config.json` is), templates folder.
- **Guide**: the in-app user guide (14 chapters, search, print; F1 opens the
  current screen's chapter; ADR-020).

## Current user-facing behavior

### Workflow UI

- Tabbed, progress-first UI (React 18 + Vite + TypeScript, light/dark tokens,
  Phosphor icons); screens and routes are listed in
  `Knowledge/CRATOR/03_Architecture/Generic Platform.md`.
- A dropped agent connection shows a reconnecting overlay instead of unmounting
  work; editors with unsaved changes ask before leaving.
- Windows shows no Gemini-key editor; it continues to use `gemini_config.json`
  and Settings → **AI handwriting (optional)** shows that file's path
  (`configPath`; `null` on macOS) with Check again. macOS alone shows Keychain
  create/replace/remove controls. The provider and model are named only once a
  key exists (ADR-023). **Open folder** (Settings and Templates) opens the user
  templates folder on both platforms (`/api/templates/open-user-folder`).
- The Process screen's **Processing performance** is Balanced (the worker count
  recommended from the CPU budget, default), Maximum (the computed maximum) or
  Custom (a stepper up to the maximum).
- The header shows the installed version and the updater action.
- When the agent is offline, the web page shows separate Windows and macOS
  download buttons. The Mac download is Apple silicon, macOS 14 or later (the Mac build corrects the
  shared "macOS 26" wording; `macos/release/mac_text_patches.json`).
- Progress cards and top-level error notices are the normal live view. Logs are
  not streamed, replayed, or buffered in the browser while collapsed. **Show
  recent logs** requests one labeled tail of at most 20 OMR/Gemini/JPG lines;
  **Refresh recent logs** replaces that snapshot. Diagnostic files remain on
  disk for progress parsing and troubleshooting.

### OMR rules

- The Olympiad production sheet is the built-in generic template
  `templates/library/olympiad-50/` (default selection on the Process
  screen and the default of `main.py`); `templates/main/` remains for the
  Olympiad contact path (`--contactInfoOnly`) and its tests.
  Its output has 62 template columns (`F001`–`F050`, codes, the four contact
  columns last) plus run columns (file, status, review notes).
- The current marker scale is `sheetToMarkerWidthRatio: 18`. This is deliberate calibration for the physical marker size on the current form. It was not the cause of the old `Input_2.jpeg` fallback.
- The former `Input_2.jpeg` “Default template” result came from crop acceptance rejecting a valid marker crop because of page brightness/content. The acceptance logic was corrected. Do not restore that brightness-based rejection.
- Normal marker-based processing never needs a layout step. `setLayout` was removed with the old engine (ADR-024); layout checks are Templates → Test on sample sheets.
- Light/two-stroke marks use the bounded thin-stroke fallback only within the printed bubble-center region for the bubble currently being evaluated. It must not interpret arbitrary light lines elsewhere on the sheet or transfer a line to a different answer.
- The template's Light marks level (ADR-019) only adds a second look, inside each bubble of a question the Standard reading leaves blank; it never changes an answer Standard reads, and every answer it reads is flagged `light_mark`. Standard must stay identical to the reading before the setting existed.
- Both bundled sample sheets in `inputs/` must align with the built-in
  Olympiad template and populate all 50 `F001`–`F050` answer fields.
- The four final template columns are, in order: `Parent_Name`, `Mobile_No`,
  `Email`, and `Whatsapp_Username` (the outputs of the template's handwriting
  zone).
- CSV identifiers remain textual, and Access export must preserve the same values/schema rather than coercing identifiers into unwanted numeric forms.
- The normal OMR result is valid even when Gemini is disabled or partially fails.

### Handwriting extraction (Gemini and offline)

- **Offline first, AI optional (ADR-023):** each run chooses **Offline**
  (default; PP-OCRv6 on this computer), **AI** (Gemini; offered only once a key
  exists) or **Off**, shown only for templates with handwriting boxes; the
  template is never edited (`src/generic/handwriting_plan.py`). Offline reads
  offline zones and AI zones that hold one value; a box that holds several values
  (the Olympiad contact band) can only be read with AI and stays blank with
  Offline, which the screen says. `run.json` records the reader; Results follows
  it and never falls back to AI on its own. In the editors a zone's engine is
  "Offline (on this computer)" or "AI (most accurate)" (AI available once a key
  exists). Both readers run in the separate handwriting process; offline zones use
  a pool of reader processes reserved by the CPU budget (ADR-013). Unclear values
  are flagged for review.
- Only the zone crops are aligned/cropped and sent to Gemini, reducing image usage and request cost.
- The configured model is `gemini-3.1-flash-lite`.
- For Olympiad, Gemini extracts `Parent_Name`, `Mobile_No`, `Email`, and `Whatsapp_Username` as structured data.
- Extraction works in two modes:
  - combined with a new OMR run (Process → Handwriting: Offline or AI);
  - after a run, from Results → Read handwriting, Read with AI, or ⋯ → Read
    handwriting again offline / with AI (checkpointed, resumable).
- In combined mode, the agent starts OMR and Gemini as separate, equal-priority runner processes. OMR never waits for Gemini requests. Each process reports its own progress, and a finalizer merges results once both have ended.
- Gemini failures are per sheet. Successful sheets are retained; failed/skipped sheets get blank contact columns; final CSV and Access output must still be created.
- Gemini progress must remain visible even when its speed differs from OMR. The UI reports waiting/cropping/requests/finalizing as well as completed, remaining, and failed/skipped counts.
- Standalone extraction uses checkpoint/resume behavior so completed Gemini work is not unnecessarily repeated after interruption.
- Request concurrency ("AI requests at once") is independent of OMR CPU worker count: 1–268 (`src/utils/ai_rate.py`; 268 at once is about 7,000 requests a minute at 2.3 s per request), and each reading process sends at most 7,000 requests a minute (owner's limit, 6 October 2026; two readings at the same time are not added together). Sheets are aligned on at most 24 threads (`ALIGN_THREADS` in `src/utils/ai_rate.py`), so only the small crops wait for the AI. One request per sheet carries all of its AI boxes.
- On Windows, runtime credentials come from the `GEMINI_API_KEY`/`GOOGLE_API_KEY` environment variable, then
  the key file (root `gemini_config.json` in source/development; `%APPDATA%\CRATOR\settings\gemini_config.json`
  in an installed 2.0 copy), then a legacy Credential Manager entry (`agent/app.py` `get_gemini_api_key`). The
  Windows UI does not expose or edit the key; Settings shows the key file's path.
- On macOS, environment credentials have highest priority, followed by the
  login Keychain; the packaged JSON seed is deliberately blank. Keychain
  controls appear only in the Mac UI.
- Owner decision (17 October 2026, replacing the 1.x rule that every Windows ZIP carried the owner's key): no
  Windows package contains a Gemini key, as the 2.0 build already does (the release build, the installer builder
  and the updater refuse a `gemini_config.json`, ADR-026). Customers add their own key; an installed copy starts
  with a blank `settings\gemini_config.json`. The Mac bundle contains only the exact blank seed and uses
  environment/Keychain credentials. Never print a key in logs, chat, hashes-with-values, or audit output.

### CPU/work scheduling

- `agent/cpu_budget.py` calculates the logical-processor budget at runtime.
- JPG compression reserves its known four-worker workload when enabled.
- The budget also leaves headroom for Gemini crop/alignment, offline handwriting reader processes (2–8 when a run reads offline zones) and the local agent/system, then gives the remaining safe range to OMR. The goal is useful OMR parallelism without starving the other selected work.
- Recommended OMR workers: `min(max, max(8, min(20, round(0.65 × max))))` (the hybrid runner keeps scaling past 8 workers).
- These are scheduling/headroom calculations, not Windows “blocked cores” or CPU affinity. Do not lower Gemini process priority.
- The server clamps submitted thread counts, so the UI cannot bypass the computed safe limit.

## Updater contract

The updater is implemented in `agent/updater.py` (version folders: `agent/versioned_update.py`) and exposed
through `agent/app.py`. Since 2.0 both platforms read the signed feed of the public
`SiddiumCore/CRATOR-releases` latest release: `release.json` and `release.json.sig` (release keys
`rel-2026a`/`rel-2026b`), which list each platform's file with its size and SHA-256 (Windows `win-x64`:
`CRATOR.zip`; Mac `mac-arm64`: `CRATOR-macOS-arm64.zip`).

Required checks (Windows) include:

- a valid signature on `release.json`; a version strictly newer than the installed one and never older than one
  already seen (a saved receipt); approved HTTPS GitHub hosts only;
- the feed's `minVersion` (an older or source/v1 copy is told to download from the website), paused versions,
  and paid-updates coverage of the licence (`updatesUntil`) for a paid release;
- streamed size and SHA-256 equal to the signed feed's, within a total download deadline;
- archive entry-count, expansion-size, compression-ratio, path and symlink checks; the exact roots `CRATOR.exe`,
  `versions/<version>-<build>/` and `update-manifest.json`; the payload's signed integrity inventory (no unlisted
  file, no `gemini_config.json`); a changed stable launcher requires the website installer;
- staging and a verified incoming copy, then a journaled switch of `current.json`, a health check of the new
  payload (app, version, build, nonce, `integrity: ok`) and rollback to the previous known-good version on failure;
  the current and the previous version are kept.
- IT-managed installs (administrative install mode writes `HKLM\Software\CRATOR\DisableUpdates=1`) never update
  in the app ("Updates are managed by your IT team.").

Update checks and installation are blocked while CRATOR work is active. The UI updater dialog is intentionally blocking while an update is running and now reports:

- download byte count and percentage;
- verification/preparation;
- installation and restart;
- success, failure, or rollback.

`/updater/status` stays responsive during downloads because updater operation locking and short status locking are separate. Terminal success/rollback state is persisted atomically under the per-user update directory so the reconnected UI can show the outcome after restart. Failure to write UI status is best-effort and must never prevent rollback.

The Gemini key file is user state, never part of a release: an installed Windows 2.0 copy reads
`%APPDATA%\CRATOR\settings\gemini_config.json` (copied once from an older installed copy's file, else created
blank; ADR-026), so updates never touch it. Windows 1.x copies (the private `SiddiumCore/OMR` feed) and source
copies cannot update in the app to 2.x: they install 2.x from the website.

macOS uses a separate assisted update contract because a signed `.app` bundle,
its required symlinks, Gatekeeper, and installation permissions are not
compatible with the Windows file-replacement helper. It selects the exact asset
`CRATOR-macOS-arm64.zip`, verifies the signed feed's size and SHA-256 during
download, atomically saves a versioned copy to `~/Downloads`, and opens it. The
user then quits CRATOR, opens it, and replaces OMR CRATOR in Applications (2.0: verified with a signed TEST
feed by the Mac updates gate). The known-good
running app is never modified. The packaged Mac verified current-version checks,
busy-work rejection, asset selection, failure state, and unchanged-app behavior;
unit/integration tests cover verified download, open-result reporting, and
terminal-state persistence. A true newer-version download/open/manual-replacement
cycle was not run because no newer release or private test channel was published.
Fully automatic Mac replacement should use Sparkle 2 after Developer ID
signing/notarization is established.

A shared version's release in `SiddiumCore/CRATOR-releases` lists both platforms in its `release.json`
(`CRATOR.zip` and `CRATOR-macOS-arm64.zip` plus the versioned names). If a platform joins later, only
`release.json` and its signature are replaced; the other platform's entry stays byte for byte.

## Important source map

- `agent/version.py` — canonical app ID/name/version. Bump here before every newer release.
- `agent/run_server.py` — packaged agent entry point, local server/browser startup.
- `agent/app.py` — FastAPI routes, path validation, job orchestration, child processes, progress, shutdown, and UI serving.
- `agent/updater.py` — release discovery, validation, installation helper, health check, rollback, and manifest builder.
- `agent/cpu_budget.py` — processor detection, reservations, and OMR thread clamping.
- `agent/session_store.py` — per-session working state.
- `agent/api.py`, `agent/api_drawer.py`, `agent/api_eval.py`, `agent/api_design.py` — generic-platform routes (templates/runs/calibration, drawer, evaluation, designer/print); `agent/jobs.py` background jobs; `agent/eval_worker.py` spawned grading.
- `src/generic/` — generic runner (`runner.py`), template model (`fields.py`), library (`library.py`), run record (`runstore.py`), exports (`export.py`), zones/barcodes (`zones.py`), boxed ICR (`icr.py`), handwriting process (`handwriting.py`, offline reader `handwriting_local.py`), calibration (`calibrate.py`), review helpers (`review.py`); models in `src/generic/models/` (see `MODELS.md`).
- `src/drawer/` — drawer vision (upload/PDF, align, markers, bubble and code detection); `src/design/` — sheet designer (model, layout, render, compile, presets); `src/scoring/` — evaluation (config, engine, Excel/PDF reports).
- `src/engine/` — CRATOR's own sheet engine (ADR-024): `sheet.py` (`SheetTemplate`: template checks, bubble layout, `straighten`, `read`), `steps.py` (marker crop and the other straightening steps), `marks.py` (bubble measurement, thresholds, the bounded thin-stroke and Light marks looks), `settings.py` (config.json defaults and range checks), `labels.py`, `imaging.py`; `src/log.py`, `src/events.py` (progress events), `src/generic/crop_check.py` (crop acceptance).
- `src/contact_info.py` — contact crop and Gemini extraction.
- `src/standalone_contact.py` — standalone contact workflow/checkpointing.
- `src/contact_merge.py` — contact-to-OMR result merging.
- `src/tools/access_export.py` — Access output.
- `src/tools/jpg_compressor.py` and `src/tools/file_match.py` — optional tools.
- `templates/library/` — built-in generic templates (Olympiad + designer sheets); `templates/main/` — the Olympiad contact-path template and marker.
- `web/src/App.tsx` (shell, tabs), `web/src/pages/*` (screens), `web/src/editor/*` (drawer), `web/src/designer/*`, `web/src/evaluate/*`, `web/src/guide/*` (in-app Guide: chapters `content/*.md`, screenshots `shots/*.webp`, parser, search), `web/src/ui` (UI kit), `web/src/api/*` (typed clients), `web/src/styles/*` (tokens and styles).
- `tools/guide/` — synthetic demo data and screenshot capture for the Guide (runbook `Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring.md`); `src/tools/make_light_mark_examples.py` — the Light marks example bubbles and their engine table.
- `docs/` — GitHub Pages remote UI. It must be synchronized from the same `web/dist/` build whenever the UI changes.
- `build/nuitka/build_release.ps1` (with `tools/nuitka/`) — the Windows 2.0 release build (Nuitka payload, stable
  launcher, signed inventory and feed, `-Installer` Inno Setup); `build/nuitka/Publish-CRATOR.ps1` — the owner's
  sign-and-publish step. Steps: `build/nuitka/README.md`.
- `CRATOR.spec`, `CRATORRunner.spec` and `agent/build_with_ui.bat` — the retired 1.x PyInstaller build.
- `agent/safe_cleanup.ps1` — mandatory bounded generated-file cleanup.
- `agent/smoke_release.ps1` — packaged agent/UI/updater/config smoke test.
- `agent/smoke_omr_release.ps1` — packaged two-sheet CSV/Access OMR smoke test.
- `Updater.md` — detailed reusable updater design inherited from ZODO; CRATOR-specific current truth is this file and CRATOR source.
- `macos/` — everything Mac-specific: launcher and platform adapter, Mac self-test, Java Access helper,
  the 2.0 release build and owner signing (`release/`), release gates, Mac tests, and the docs
  (`README.md`, `PACKAGING.md`, `Mac_Progress.md`, `FINDINGS.md`, `WINDOWS_HANDOFF.md`). The 1.1
  PyInstaller files are in `macos/legacy_pyinstaller/`.
- `mac_updates.md` — temporary detailed queue for changes not yet replicated
  and verified on a real Mac. It now holds the generic-platform items
  CHG-20261003-01…08 (packages/spec, hybrid runner in a frozen app, user data
  locations, evaluation, designer/printing, drawer, offline ICR, worker count),
  CHG-20261004-01…03 (owner review rounds 2 and 3, Light marks) and the sync
  point / git-bundle transfer instructions for the Mac.
- `Knowledge/CRATOR/CRATOR.md` — Obsidian home for durable architecture,
  decisions, challenges/solutions, owner rules, and reusable runbooks.
- `.gitignore` — keeps caches, generated packages, Mac build products/Finder
  metadata, local Obsidian state, outputs, and the loose owner key out of source
  commits; release ZIPs are attached through GitHub Releases instead.

## Security and compatibility invariants

- Bind only to loopback by default. Browser API calls are origin-checked; keep the permitted local/GitHub Pages origins and existing CORS protections.
- Validate chosen input/output paths and never allow an output folder to equal or sit inside its input folder.
- Folder selection must use the current local-agent picker/path APIs; do not reintroduce Tkinter dialogs.
- Never recursively delete a computed path without resolving it and proving it is inside the intended workspace or owned temporary prefix.
- Preserve user inputs, outputs, templates, configs, docs, samples, dependencies, release ZIPs, and historical notes during cleanup.
- The Windows package is unsigned, so SmartScreen may warn.
- Keep `CRATOR_Files` beside `CRATOR.exe`; moving only the EXE breaks the application.
- Windows Access creation uses the existing Access/ACE route. macOS uses the
  bundled Java 17/Jackcess helper. Both publish atomically; a failed export must
  be reported honestly and must not corrupt the CSV or a prior valid database.

## Required release practice

### 1. Choose a version

- Check the public latest stable GitHub Release first.
- Set a strictly newer `X.Y.Z` in `agent/version.py`.
- Do not reuse a published tag/version for different bytes.

### 2. Safe cleanup — mandatory before every EXE/ZIP build

Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\agent\safe_cleanup.ps1
```

This script resolves and bounds every deletion to the workspace, refuses to run while CRATOR owns port 5757, and removes only reproducible build/cache/log artifacts plus unneeded Finder/AppleDouble transfer metadata. It deliberately preserves the previous `dist/CRATOR.zip` until the new build reaches the packaging step, all Windows and Mac release artifacts (including `.app` bundles), inputs, outputs, templates, configs, docs, samples, history, runtimes, and dependency trees. Never let cleanup recurse into a verified `macos/dist/CRATOR.app`.

After intentionally running the broad upstream sample suite, add
`-RemoveKnownTestOutputs` to remove only its three deterministic output paths
(`outputs/answer-key`, `outputs/community`, and `outputs/src/tests`). This switch
is off by default so ordinary cleanup never guesses about user output.

The retired 1.x `agent/build_with_ui.bat` called this cleanup as step `0/5`. The 2.0 build
(`build/nuitka/build_release.ps1`) stages and compiles in its own `CRATOR-nuitka` work folder and does not call
it, so run the cleanup yourself before a requested build (owner rule).

### 3. Validate source before packaging

Use the `omr` conda environment:

```powershell
conda run --no-capture-output -n omr python -m pytest -q tests/test_cpu_budget.py tests/test_contact_merge.py tests/test_updater.py tests/test_access_export.py tests/test_recent_logs.py tests/test_run_server.py tests/test_current_omr_samples.py tests/test_contact_info.py tests/test_standalone_contact.py tests/test_jpg_compressor.py tests/test_macos_metadata_scanning.py tests/test_matplotlib_lazy_import.py tests/test_sheet_engine.py
conda run -n omr python -m compileall -q agent src
conda run -n omr python -c "from pathlib import Path; from src.engine import SheetTemplate, load_settings; SheetTemplate(Path('templates/main/template.json'), load_settings(Path('templates/config.json'))); print('template ok')"
```

For a Windows 2.0 release, no Gemini config may be packaged (the build, the installer builder and the updater
refuse one; ADR-026) and `gemini_config.example.json` stays blank. For a Mac build, verify that the dedicated
Mac seed is exactly `{"gemini_api_key": ""}` and that no Windows/source credential enters the app or either ZIP.

Generic platform gate (in addition to the above): the whole `tests/` folder
(`python -m pytest -q tests`), which includes the real-subprocess runs,
drawer/designer/evaluation API tests, ICR model integrity and accuracy, offline
handwriting, calibration, unicode paths, re-run safety and PDFium concurrency;
then `npx tsc --noEmit -p .` and `npm run build` in `web/`, and copy `web/dist`
to `docs/`.

Historical note: the upstream OMRChecker suite (`src/tests`, with obsolete sample snapshots and JR/SR/default-template assumptions) was never the release gate and was removed with the old engine on 7 October 2026 (ADR-024); its current-product tests now live in `tests/`.

### 4. Build one canonical ZIP

From the project root:

```powershell
.\build\nuitka\build_release.ps1 -Test -Entitlement paid -EvidenceDirectory <evidence>
```

The v2 script builds the React UI, shared Nuitka payload, encrypted models, signed inventory,
stable launcher and schema-2 manifest in `dist/nuitka/CRATOR-2.0.0-win-x64.zip`.
The fresh-install pointer is separate. TEST artifacts must never be published.

### 5. Audit and smoke-test the actual ZIP

```powershell
.\agent\smoke_release.ps1 -ZipPath .\dist\nuitka\CRATOR-2.0.0-win-x64.zip `
    -ExpectedVersion 2.0.0 -Port 18796 -EvidenceDirectory <evidence>/smoke
.\agent\smoke_omr_release.ps1 -ZipPath .\dist\nuitka\CRATOR-2.0.0-win-x64.zip `
    -InputPath .\inputs -LicenceKey <paid-TEST-key> -Port 18796 -EvidenceDirectory <evidence>/omr
```

Before publishing, audit that:

- the ZIP contains only the three allowed roots (`CRATOR.exe`, `versions/`, `update-manifest.json`);
- the schema-2 manifest's app ID, version, build and launcher hash are exact and the payload verifies against
  its signed inventory;
- no `inputs`, `outputs`, `agent_work`, caches, build folders or `gemini_config.json` are present;
- the packaged template ratio is 18;
- UI and required updater/shutdown endpoints respond;
- both sample images, run with the built-in `olympiad-50` template, produce two CSV rows with status OK in the generic output contract (67 columns: `File`, the template's 62 columns, `Status`, `Review Notes`, `Folder`, `File Path`), 50 populated answer fields each and blank contact fields when Gemini is off (`smoke_omr_release.ps1` since v1.2.0; before the generic platform it checked the 65-column legacy `Main` CSV);
- the Excel file and the Access file (requested explicitly; Access is off by default) are non-empty, and shutdown releases port 5757 (the script stops the one-file app's whole process tree if anything fails).

### 6. Keep documentation current

- Replace obsolete facts in this file; do not pile a second canonical handoff above the old one.
- Copy the production UI build to `docs/` whenever the UI changes, preserving any deliberate documentation-only files.
- Record the release version, ZIP size, SHA-256, validation results, and any important new invariant here.
- Keep `Full_History_progress_Do_Not_delete.md` as the untrimmed archive.

## GitHub publication contract for the next release

Releases are published in the public `https://github.com/SiddiumCore/CRATOR-releases` (since 2.0.0; the
private `SiddiumCore/OMR` keeps the source and its old v1.x releases). Steps: `build/nuitka/README.md`
("Production release in two steps") and [[Knowledge/CRATOR/04_Runbooks/GitHub Releases and Pages|GitHub Releases and Pages]].

1. Only on the owner's instruction: set a version strictly newer than the latest release in `agent/version.py`
   (the same version on both platforms); never replace bytes under a published version.
2. Run the safe cleanup and the full source gate (tests, `tsc`, UI build, `web/dist` = `docs`, Guide check).
3. Compile unattended: `build/nuitka/build_release.ps1 -Production -Unsigned -Entitlement paid -ReleaseKeyId
   rel-2026a` (writes `pending-signature.json`; no key needed).
4. The owner runs `build/nuitka/Publish-CRATOR.ps1` (one hidden passphrase prompt): it signs the inventory,
   writes the ZIP, the signed `release.json` and the installer (publisher Eleway), verifies the feed and both
   hashes, smoke-tests the signed ZIP, waits for Enter, uploads release `v<version>` as latest (installer +
   `.sha256`, versioned ZIP, the `CRATOR.zip` alias, `release.json`, `.sig`), and switches the website download.
5. The Mac build adds its entry to the same version's `release.json` (Windows entry byte for byte,
   `macos/release/feed.py`) and uploads its ZIPs; a release with both platforms then lists both.
6. Record the version, file names, sizes, SHA-256 and checks in this file and in the Status Dashboard.

Every future version handoff must include the release tag, exact file names, hashes and sizes, the website
step, the platform-specific update test, and any first-time or manual-update warning.

## v1.2.0 Windows candidate rebuild validation record (5 October 2026, owner review round 4)

- Version: `1.2.0` kept (never published; latest published release `v1.1.2`).
- Source gate: `pytest tests` 780 collected: 777 passed, 0 failures, 3 skipped (1 Windows symlink skip, 2
  documented drawer xfails); `src/tests` exactly the 16 known legacy failures; `tsc` clean; guide check 14 chapters,
  615 ids, 70 screenshots, no problems; integrated browser QA of every changed screen (light/dark, 1280×720 and
  1440×900, about 310 states, no console errors) with its 11 findings fixed and re-verified.
- Build: `agent\build_with_ui.bat` from `f307b36` (safe cleanup 0/5; Python 3.10.19, PyInstaller 6.17.0, Node
  24.11.0, npm 11.6.1); the UI build committed as `2d3be16`, `web/dist` == `docs/` (89 files).
- ZIP audit: `dist/CRATOR.zip` 310,290,524 bytes, SHA-256
  `07EC7360A55D6BB3C37F70CD019FD937626E816B6F74E0BC0D48BEF7C898D494`; 121 entries, exact roots; no
  inputs/outputs/agent_work/cache/build entries; manifest `crator-omr` / `1.2.0` (5 managed, 1 seeded path);
  packaged Gemini config equals the root config (compared by hash, key not shown), example config blank;
  packaged UI == `web/dist` (89 files); five built-in library templates; legacy marker ratio 18; `CRATOR.exe`
  157,705,386 bytes, `CRATORRunner.exe` 145,608,736 bytes.
- Packaged self-test (new): agent 13 checks and runner 7 checks all ok in the frozen build, including
  `reportlab_barcodes` (20 symbologies drawn), `designs` (4 presets laid out, rendered, rasterised, 2 codes read
  back), `checked_sheets` ("font Geist") and `handwriting_plan`.
- `smoke_release.ps1 -ExpectedVersion 1.2.0`: health ok, `crator-omr` 1.2.0, UI 200, updater packaged, Gemini
  configured (model `gemini-3.1-flash-lite`), required routes present, self-tests passed.
- `smoke_omr_release.ps1`: `olympiad-50`, 2 rows, 67 columns, both status OK, 50 answers each, contacts
  blank, Excel 7,425 bytes, Access 454,656 bytes.
- Packaged checked sheets: 48 synthetic students graded through the packaged agent with "Checked sheets (images)":
  48 images, no warnings, the packaged process tree grew from 3 to 11 processes while drawing (the frozen spawn
  pool started, not the thread fallback), on-demand image 200 `image/jpeg`; header in Geist, section percentages
  correct.
- Packaged speed (the extracted ZIP's own agent with an isolated user-data folder holding a copy of the owner's
  template; owner's 1,289 EBSR scans; 27 workers = 12 × 2; handwriting off): reading 5,392 and 5,386 sheets/min
  (previous v1.2.0 build 5,338 / 5,354).
- Port 5757 released after every packaged test; post-validation safe cleanup run (`-RemoveKnownTestOutputs`); only
  `dist/CRATOR.zip` remains in `dist/`.

## v1.2.0 Windows candidate validation record (4 October 2026)

- Version check: latest published GitHub release `v1.1.2` (`gh release list`);
  `agent/version.py` set to `1.2.0`.
- Source gate: `pytest tests` 687 collected: 684 passed, 0 failures, 3 skipped
  (1 Windows symlink skip, 2 documented drawer xfails); `src/tests` exactly the
  16 known legacy failures; `compileall agent src` clean; production template
  (`templates/main`) loads; `tsc` clean; guide check 14 chapters, 601 ids, 66
  screenshots, no problems; `web/dist` == `docs/`.
- Windows release: root `gemini_config.json` configured (key not shown),
  `gemini_config.example.json` blank.
- Build: `agent\build_with_ui.bat` (safe cleanup 0/5 passed; Python 3.10.19,
  PyInstaller 6.17.0, Node 24.11.0, npm 11.6.1). The build's UI step reproduced
  the committed `web/dist` byte for byte.
- ZIP audit: 117 entries, exact roots; no inputs/outputs/agent_work/cache/build
  entries; manifest `crator-omr` / `1.2.0`, managed `CRATOR.exe`,
  `CRATOR_Files/CRATORRunner.exe`, `CRATOR_Files/ui`, `CRATOR_Files/templates`,
  `update-manifest.json`, seeded `CRATOR_Files/gemini_config.json`; packaged
  Gemini config equals the root config; packaged UI == `web/dist` (85 files);
  five built-in library templates; legacy `templates/main` marker ratio 18;
  `CRATOR.exe` 157,277,950 bytes, `CRATORRunner.exe` 141,520,454 bytes (rebuild from
  `af8f04c`; `src.utils.power` present in both builds' module graphs).
- `smoke_release.ps1 -ExpectedVersion 1.2.0`: health ok, `crator-omr` 1.2.0,
  UI 200, updater packaged, Gemini configured, required routes present.
- `smoke_omr_release.ps1` (updated to the generic output contract):
  `olympiad-50`, 2 rows, 67 columns, both status OK, 50 answers each,
  contacts blank, Excel 7,426 bytes, Access 454,656 bytes, port 5757 released,
  temporary folder removed.
- Packaged speed (the extracted ZIP's own agent, owner's 1,289 EBSR scans, 27
  workers = 12 × 2): 14.5 s, 5,338 and 5,354 sheets/min, all 28 logical CPUs
  busy, workers opted out of power throttling.
- Post-validation safe cleanup run; only `dist/CRATOR.zip` remains in `dist/`.

## v1.1.1 validation record

- Safe pre-build cleanup passed and was also invoked automatically by the canonical build.
- Python 3.10.19, PyInstaller 6.17.0, Node 24.11.0, and npm 11.6.1 were used.
- All 24 focused current-product tests passed.
- Python compilation and production-template loading passed.
- The production UI build passed and `docs/` matches it.
- Both EXEs built successfully in the `omr` conda environment.
- ZIP audit passed: 16 files, exact roots, no forbidden generated/user-work entries, correct manifest/version, real packaged Gemini config, marker ratio 18.
- Packaged agent smoke passed: health, identity/version, UI asset, Gemini settings, updater status, required routes, controlled shutdown, and temporary-directory cleanup.
- Packaged OMR smoke passed on `Input_1.jpeg` and `Input_2.jpeg`: two rows, 65 columns, `Main` for both, 50 populated answer fields per sheet, blank Gemini-off contacts, and a non-empty Access file.

## v1.1.2 Windows candidate validation record (17 September 2026)

- The owner accepted the shared implementation and authorized `v1.1.2`.
  `agent/version.py` is the sole version source and now declares `1.1.2`.
- Mandatory bounded cleanup passed before the build and ran again inside the
  canonical build. Inputs, outputs, configs, dependencies, Mac artifacts, and
  user data were preserved.
- The focused current-product gate passed **68 tests with one expected Windows
  symlink-privilege skip**. Python compilation and production-template loading
  also passed.
- The React/TypeScript production build passed. `web/dist/` and `docs/` are
  byte-identical and contain only active assets `index-4z1FiQMs.js` and
  `index-TQ4iD48S.css` plus the matching index and icons.
- Both Windows EXEs built successfully with Python 3.10.19 and PyInstaller
  6.17.0 through `agent/build_with_ui.bat`.
- Candidate: `dist/CRATOR.zip`, **212,365,195 bytes**, SHA-256
  `78C0204969EBD21B4389819B10E0A39FB93AE125EF49906D1234FD831F68D739`.
- Archive audit passed: 16 entries, CRC clean, exact three-root layout and
  expected payload, manifest `crator-omr`/`1.1.2`, configured Windows seed,
  source-identical UI/templates, marker ratio 18, and no unsafe, unexpected,
  cache, Finder, or macOS entries.
- The packaged-agent smoke passed: health `ok`, identity `crator-omr`, version
  `1.1.2`, current hashed JS/CSS served with HTTP 200, updater packaged state,
  configured Gemini model `gemini-3.1-flash-lite`, required routes, controlled
  shutdown, and port release.
- The packaged OMR smoke passed on both bundled inputs: two rows, 65 columns,
  template `Main`, 50 answer fields per sheet, blank contacts when Gemini is
  off, and a non-empty 446,464-byte Access database.
- The Windows source config is configured and included without printing the
  key; the dedicated Mac seed remains semantically exactly
  `{"gemini_api_key": ""}`.
- This is a verified local Windows candidate, not yet a public release. The
  matching Mac candidate is also verified; dual-platform GitHub publication is
  pending.

## v1.1.2 Mac candidate validation record (17 September 2026)

- The actual Apple-silicon gate passed **131 tests with one deliberate
  deselection and one warning**. Compilation, dependency checking, the final
  bundle verifier, and packaged smoke passed.
- OMR produced two 65-column rows; one-worker and four-worker results matched.
  Two Access databases reopened through bundled Java/Jackcess, and two JPG
  outputs were verified.
- Normal operation created zero Matplotlib cache files. The additional manual
  level-6 harness was not counted as a pass because its expected warning text
  was not captured; existing lazy-loading and diagnostic-worker regression
  gates passed.
- Stable candidate: `CRATOR-macOS-arm64.zip`, **153,249,402 bytes**, SHA-256
  `F886AEDDCF845A5D4D1E121A6BB9233B98EFA41969FADEA7976FCC4F5CE9E8DE`.
  `CRATOR-macOS-1.1.2-arm64.zip` has identical bytes. Both integrity checks and
  clean extraction passed.
- Bundle ID is `org.crator.omr`; short/build versions are `1.1.2`; all 341
  Mach-O files are arm64-only; minimum macOS is 26.0.
- Strict codesign verification passed. The signature remains ad-hoc with no
  TeamIdentifier; Gatekeeper rejected it and no notarization/stapling ticket is
  present.
- The blank Mac Gemini seed and absence of the Windows/development credential
  were confirmed without exposing any key. Mac `web/dist`, `docs`, and bundled
  UI were byte-identical with no stale hashed assets.
- The Mac artifact is release-ready under the accepted unsigned distribution
  policy. Successful live Gemini with a valid key, Developer-ID signing,
  notarization/stapling, signed-replacement Keychain continuity, and the real
  `v1.1.1` to `v1.1.2` assisted-update cycle remain follow-up checks.

## Post-v1.1.1 source validation (17 September 2026)

### Canonical-source merge

- The pre-merge 24-test Windows gate passed, establishing a clean baseline.
- The newer shared Mac portability/robustness layer was merged without copying
  incoming configs, artifacts, caches, outputs, or stale generated UI.
- The expanded 50-test Windows-compatible gate passed 49 tests; the only skip
  was the symlink-equivalence test because that Windows account lacked directory-
  symlink privilege. Seven Mac-launcher logic tests also passed on Windows.
- Python compilation, the React TypeScript/Vite production build, Windows API
  platform/config/updater checks, and the Windows-only 404 for the Mac template
  folder route passed. `web/dist` and `docs` were regenerated together.

### Actual-Mac merged-source gate

- On Apple silicon, the focused current-product gate passed 131 tests with one
  deliberate deselection and one warning in 6.09 seconds. The broad historical
  run finished in 12.39 seconds with 131 passes and the same warning; its 15
  failures were exactly the 14 obsolete `test_all_samples` snapshots plus the
  already documented legacy edge-dimensions case. No new regression was hidden
  by that legacy boundary.
- The packaged smoke processed nested `Input_1.jpeg` and `Input_2.jpeg` at one
  and four workers with identical two-row, 65-column `Main` output, reopened
  both Access databases through bundled Java/Jackcess, ignored Finder metadata,
  exercised JPG compression and cancellation, rejected duplicate starts,
  retained writable templates across relaunch, and released port 5757.
- OMR and Gemini ran as separate equal-priority process groups; OMR completed
  while the credential-rejected Gemini request was still active. Standalone
  checkpoint resume and partial failure still produced final CSV and Access
  output. The configured credential available for the live provider check was
  rejected with `API_KEY_INVALID`, so a successful live-provider extraction is
  not claimed.
- Native Keychain create/read/replace/delete passed without exposing the secret,
  and Mac credential discovery is strictly environment then login Keychain;
  it never falls back to the Windows root JSON. In a cross-build test, the
  disposable item and filesystem data persisted, but the new ad-hoc-signed app
  waited for macOS authorization because its signing identity changed. The item
  was cleaned up with the preserved app. A stable Developer-ID-signed build must
  prove seamless production Keychain access through manual replacement.
- Ordinary packaged startup and OMR created zero Matplotlib font lists.
  Level-6 diagnostics built the cache once and reused it unchanged; macOS
  diagnostic display levels force one OMR worker because OpenCV windows are not
  thread-safe there. The final interactive diagnostic was deliberately stopped
  with Control-C at its OpenCV wait after zero processing errors.
- The browser showed the connected `v1.1.1` Mac UI plus the Mac-only
  template-folder and Keychain controls. Static source/bundle inspection
  confirmed both platform download labels/URLs; the offline-card visual was not
  reopened after the active tab changed. Collapsed logs made no tail/stream
  request; Show and Refresh each made exactly one capped request, with no live
  follow afterward. Both public stable URLs returned HTTP 200; the Mac URL still
  correctly serves the previously published artifact.
- The local app contains 803 regular files, 519 symlinks, and 187 directories.
  All 341 Mach-O files are `arm64` and require no more than the declared macOS
  26.0 minimum. Strict local code-signature verification passed, but the app is
  ad-hoc signed, rejected by `spctl`, and has no stapled notarization ticket.
- The local `CRATOR.app` contains 303,608,872 regular-file bytes (298,304 KiB on
  disk), payload-tree SHA-256
  `DF334C1E24D938C5AF524704CB2843DE2F9A4303C4A2D2D8410D504F31041B4A`,
  and main-executable SHA-256
  `52A739009E88E9B9A38AE0CE9CE4EED1772E6881E15E482BC942534953F593C7`.
  Both local ZIP names are 153,249,175 bytes and share SHA-256
  `C562F149ABC35C6080B447972FB96CD125B42C491E3A2F763B6139219CE86ADD`.
- The local Mac functional gates passed at `v1.1.1`. The rejected live Gemini
  key, ad-hoc signature/Gatekeeper status, missing notarization ticket, and
  untested cross-signature Keychain replacement remain explicit distribution
  limitations; do not claim those checks passed. The true newer-version
  assisted-update cycle is a post-publication check. No artifact from that Mac
  gate was uploaded as `v1.1.2`.

### Windows review of the Mac handoff

- The reported shared Python/UI changes are present and correctly guarded for
  Windows. The expanded portable gate passed 68 tests with one expected Windows
  symlink-permission skip; Python compilation, the corrected template-load
  smoke, Windows API/platform behavior, TypeScript, and a reproducible Vite
  build passed.
- The broad historical Windows run retained the documented 14 obsolete
  snapshots and legacy bubble-dimension failure, plus one Windows-only path-
  separator string assertion. These are outside the current-product release
  gate; the focused gate remains green.
- The transferred Mac `node_modules` lacked Rollup's Windows optional binary.
  `npm ci` restored dependencies from the portable lockfile, after which Windows
  reproduced the exact recorded `index-4z1FiQMs.js` and
  `index-TQ4iD48S.css`; `web/dist` and `docs` remain byte-identical.
- The cleanup audit found that the old recursive cache scan could enter
  `macos/dist/CRATOR.app`. `agent/safe_cleanup.ps1` now protects all Windows/Mac
  artifacts, app bundles, runtimes, dependency/virtual-environment/Git trees,
  and removes source-side caches plus Finder/AppleDouble transfer debris. A
  before/after Windows check proved both release ZIP hashes and the protected
  app tree stayed unchanged under the corrected cleanup.
- The first pre-fix cleanup had already removed cache members from the loose Mac
  app copied into this Windows workspace, so that loose `.app` is no longer the
  canonical verified candidate. The two Mac ZIPs remain byte-identical and the
  stable-name ZIP still has SHA-256
  `C562F149ABC35C6080B447972FB96CD125B42C491E3A2F763B6139219CE86ADD`.
  Use/rebuild the app on the real Mac; do not publish the loose Windows copy.
- The owner subsequently authorized `v1.1.2`; Windows and Mac were rebuilt and
  passed their candidate gates recorded above. Public publication now awaits
  upload of both fixed-name assets and the synchronized Pages build.

## Owner working preferences that must be retained

- Implement requested project work and validate it; do not rebuild EXE/ZIP unless explicitly asked.
- Before every requested build, perform the safe cleanup and preserve user data/results.
- After every new EXE/ZIP/version, provide exact GitHub Release and Pages upload steps.
- Include the owner's real current Gemini config/key in each fresh **Windows**
  ZIP, while keeping it updater-unmanaged. Mac packages must use the exact blank
  seed and Keychain/environment policy. Do not expose the secret or repeatedly
  warn/babysit the owner about the Windows packaging decision.
  - Superseded (2026-10-23): since 2.0 no package contains a Gemini key. Owner, 16 October 2026 (23:35 IST): "AI
    key: keep 2.0 as it is (no key shipped) and update my rule to say so. Customers add their own key." The release
    build (`tools/nuitka/release_build.py`, `check_payload`) and the updater (`agent/versioned_update.py`) refuse a
    `gemini_config.json`. Canonical rule:
    [[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]].
- Do not remove uncertain files during cleanup. List questionable items for the owner instead.
- Prefer fixes that preserve existing CSV, Access, marker, and basic OMR behavior; verify high-risk changes against the two current sample sheets.
- Every shared Windows change must be assessed for macOS parity. Record anything
  not tested on a real Mac in `mac_updates.md`; do not claim it in the verified
  Mac record until the owner confirms the Mac gate.
- Keep the repository root as the Obsidian vault. Maintain durable architecture,
  decisions, challenges/solutions, and runbooks under `Knowledge/CRATOR`, while
  keeping this file as the short first-read current handoff.

## Condensed decision history

- The product was consolidated from multiple visible template programs into one current `Main` OMR workflow; obsolete JR/SR switching must not return accidentally.
- Marker crop acceptance and bounded light-mark detection were corrected using the current two-sheet samples.
- Contact extraction was added from the ZODO/Student Entry concept, with four appended columns, cropped-image Gemini requests, configurable concurrency, and standalone mode.
- OMR and Gemini were separated into concurrent processes so network latency cannot slow OMR, with partial-failure finalization and independent progress.
- CPU budgeting was made runtime-aware and JPG/Gemini/system headroom was incorporated without lowering Gemini priority.
- Conditional tool cards/output buttons and the simplified Step 1/2 guidance/collapse UI were completed.
- A secure manifest-based GitHub updater with rollback was added in `v1.1.0`; visible download/install/rollback progress is included in `v1.1.1`.
- Safe, workspace-bounded cleanup is now a mandatory release step.
- Raw diagnostics were moved behind a bounded, on-demand 20-line snapshot; the
  browser no longer streams or rerenders hidden logs while progress cards run.
- The Mac port shares application logic but uses Application Support, Keychain,
  same-executable workers/process groups, and bundled Java/Jackcess. Its current
  public-safe update boundary is an assisted verified download; unattended app
  replacement is deferred until Developer ID/notarization and Sparkle are ready.
- Obsidian-linked Markdown under `Knowledge/CRATOR` is the durable engineering
  knowledge base; `Current_Progress.md`, `mac_updates.md`, `Mac_Progress.md`, and
  the full history retain distinct current/parity/evidence/archive roles.
