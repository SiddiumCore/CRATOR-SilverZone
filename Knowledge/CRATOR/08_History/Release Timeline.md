---
type: history
status: current
platforms: [shared, windows, macos]
last_verified: 2026-12-23
tags: [crator, history/releases]
---

# Release timeline

- **Pre-2026 consolidation:** browser/local-agent architecture, threaded OMR, barcode safety, and legacy multi-template work evolved.
- **June–July 2026:** product consolidated to one visible `Main` template; template preview/editor, JPG, matching, contact extraction, and workflow UI stabilized.
- **July–August 2026:** OMR/Gemini process isolation, CPU budgeting, standalone contacts, partial-failure merge, updater security/rollback, updater progress, and safe build cleanup completed.
- **v1.1.1 Windows:** updater-progress release package and focused packaged OMR smoke documented in [[Current_Progress]].
- **v1.1.1 Mac port:** Apple Silicon app, same-executable workers, Keychain, Jackcess, writable resources, and extensive Mac validation documented in [[macos/Mac_Progress|Mac Progress]].
- **17 September 2026 source integration and local Mac gate:** shared Mac portability changes and lazy Matplotlib were merged into canonical shared source; direct dual download buttons, stable `CRATOR-macOS-arm64.zip`, and assisted verified Mac updates were defined. The Apple-silicon functional gate passed 131 focused tests plus packaged OMR/Access, lifecycle, Keychain, templates, JPG, metadata, lazy diagnostics, browser, and bundle checks. The same-version ad-hoc candidate was not uploaded or published. At that gate, live Gemini success, Developer-ID signing/notarization and Keychain replacement persistence, a newer-version assisted-update cycle, and same-source Windows validation were recorded as unresolved; later entries state what was subsequently accepted or completed.
- **17 September 2026 v1.1.2 authorization:** the owner accepted the shared Mac
  implementation and authorized the next coordinated release. `APP_VERSION`
  advanced to `1.1.2`.
- **v1.1.2 Windows candidate:** safe cleanup, 68 focused current-product tests
  with one expected Windows symlink skip, compilation/template loading, both
  PyInstaller executables, packaged agent/UI/updater/config startup, controlled
  shutdown, and two-sheet CSV/Access OMR smoke passed. `CRATOR.zip` is
  212,365,195 bytes with SHA-256
  `78C0204969EBD21B4389819B10E0A39FB93AE125EF49906D1234FD831F68D739`.
- **v1.1.2 Mac candidate:** 131 tests with one deliberate deselection and one
  warning, compilation/dependency checks, bundle verification, packaged OMR,
  Access, JPG, credential, lazy-Matplotlib, and UI-parity gates passed. The two
  Mac ZIP names are byte-identical at 153,249,402 bytes with SHA-256
  `F886AEDDCF845A5D4D1E121A6BB9233B98EFA41969FADEA7976FCC4F5CE9E8DE`.
  The app is arm64-only for macOS 26.0+, ad-hoc signed, rejected by Gatekeeper,
  and not notarized/stapled. Both platform candidates are ready; public
  dual-platform publication remains pending.
- **3 October 2026 generic platform (source only, no release):** template
  library and model, template drawer, sheet designer and printing, zone
  codes/boxed ICR/offline handwriting, run record and review, evaluation,
  sample-sheet calibration and the hybrid runner (ADR-011…ADR-018), committed
  on Windows with the UI build synchronized to `docs` (`ac3737f`, record
  `22ddb35`). Not versioned, packaged or released; Mac items
  CHG-20261003-01…08.
- **4 October 2026 owner review round 2 (source only):** `624f3e3` source and
  `4875fa6` UI build — Photoshop-style editor workspace, lock in place, "Use
  defaults", instant edits, Results bulk actions, EBSR drawer vision,
  `ZONE_MARGIN` 0.5 and review outside the frame; `tests/` 580 collected (577
  passed, 3 skipped or xfailed); Mac item CHG-20261004-01.
- **4 October 2026 owner review round 3 (source only):** `c6863d7` source and
  `4504a90` UI build — in-app Guide (ADR-020), review reasons, handwriting
  partial results/Continue/Retry/Read again and process-tree stop, Evaluate
  output folder and per-question scoring choice, designer marker-area rules;
  `tests/` 674 collected (671 passed, 1 skip, 2 documented xfails), 3,740
  sheets/min with 8 workers and 4,753 with 20; Mac item CHG-20261004-02. Still
  no version bump, package or release.
- **4 October 2026 Light marks and v1.2.0 Windows candidate:** `b758214` source
  (Light marks setting, ADR-019; knowledge base and Mac queue brought up to date;
  version 1.2.0) and `a801d14` UI build. Windows `dist/CRATOR.zip` built with
  `agent/build_with_ui.bat` and verified (ZIP audit, `smoke_release.ps1`,
  `smoke_omr_release.ps1` updated to the generic output contract), then rebuilt
  from `af8f04c` after workers were found confined to the efficiency cores
  (Windows background throttling; fix `src/utils/power.py`): 305,519,812 bytes,
  SHA-256 `4EDE197933427E00D212C62B109F3EBC6C0F16F541DB2763A9D3236ED721B564`; packaged speed 5,338/min on the
  owner's 1,289 EBSR scans.
  Not published (no Mac v1.2.0 yet; owner instruction).
- **5 October 2026 owner review round 4 and v1.2.0 rebuild:** `f307b36` source and
  `2d3be16` UI build — checked sheets (ADR-021), packaged self-test plus the
  reportlab barcode bundling fix (a designer layout had failed on a client PC with
  the earlier v1.2.0 build), ICR review reasons and expected values (ADR-022),
  offline-first handwriting with AI optional (ADR-023), Process screen performance
  modes and dated folders, guide Esc, attribution clean-up (upstream "HOW TO RUN
  GUIDE" removed); `tests/` 780 collected (777 passed, 3 skipped). Windows
  `dist/CRATOR.zip` rebuilt: 310,290,524 bytes, SHA-256
  `07EC7360A55D6BB3C37F70CD019FD937626E816B6F74E0BC0D48BEF7C898D494`; packaged
  self-tests, both smoke tests, a packaged checked-sheet grading and packaged speed
  (5,392/min) verified. Mac items CHG-20261005-01…04. Not published.
- **13 October 2026 — CRATOR 2.0.0 for Windows, published:** first v2 release (Nuitka payload, stable launcher,
  signed updates, licensing with the lifetime licence and the self-serve demo with contact details). Production
  build from `launch` `17ac478`, compiled unattended, then signed by the owner with `Publish-CRATOR.ps1`, which
  verified the signed feed and files, ran the packaged smoke test, uploaded the public v2.0.0 to
  `SiddiumCore/CRATOR-releases` (installer 199,763,625 bytes, SHA-256 `9d53aa4d…6dfab1`; ZIP 230,688,450 bytes,
  SHA-256 `d75ac05d…bc4d7f0`) and switched on the download of `https://crator.eleway.in`. Publisher Eleway; not
  Authenticode-signed.
- **15–16 October 2026 — OMR CRATOR 2.0.0 for Mac:** first Mac build of 2.0 (Nuitka payload, native
  launcher, hardened runtime, FFmpeg-free OpenCV), from `launch` `b30ee06`; 14 Mac gates, 10,695 tests,
  five UI campaigns and the owner's 990 sheets passed ([[macos/Mac_Progress|Mac Progress]],
  [[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]]). Signed by the owner and published on
  16 October 2026 in the public v2.0.0 (two-platform `release.json`); on 17 October its Mac files were replaced by build `a3ca2e2` (SHA-256 `9db8f9a1…9eae9bbe`)
  because Tab stopped in the first-run dialog (a regression of the Mac F20 correction), before the website linked them. The project moved to one folder
  (`OMR_launch`) synced through the private GitHub repository `SiddiumCore/OMR`.
- **26 October 2026 (00:01 IST): CRATOR 2.1.0 for Windows, published:** the inspection fixes of 24 to 25 October, the reading
  validation (marker size hint, ADR-038: reading about 50% faster on the owner's EBSR002 scans with identical
  answers), the Mac findings adopted since 17 October, the new grievance e-mail, the owner's new app icon and a new
  launcher (ADR-037; Windows 2.0.0 copies use the installer once). Production build from `launch` `2171114`, signed by
  the owner with `Publish-CRATOR.ps1` (installer 198,993,544 bytes, SHA-256 `1fc1e4a0…6dae81d0`; ZIP 229,928,133
  bytes, SHA-256 `96a368b2…725f4fd8`); website download switched to 2.1.0 and the new tab icon deployed. Details:
  [[Current_Progress]].
- **26 October 2026 (02:57 IST): OMR CRATOR 2.1.0 for macOS, published** in the same v2.1.0, from build
  `2.1.0-541c77c-20261025T211119Z` (shared source of `25d2a5a` plus Mac commits `6970acc`, `541c77c`), owner-signed
  with `rel-2026a`: `CRATOR-2.1.0-mac-arm64.zip` = `CRATOR-macOS-arm64.zip`, 268,893,710 bytes, SHA-256
  `08bf647a...d6d51cb49`, and the re-signed two-platform `release.json`. Every Mac parity item through CHG-20261025-03
  verified on the Mac (`macos/PARITY.md`) and accepted by the owner; reading on the Mac +96% to +135% with P1. The
  website's Mac download switched to 2.1.0 and deployed the same morning. Details: [[Current_Progress]],
  `macos/Mac_Progress.md` section 9.

### In-house (SilverZone) edition ([[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]])

- **29 October 2026: CRATOR 2.2.0, in-house edition, published** in the private `SiddiumCore/CRATOR-SilverZone`
  v2.2.0 (first in-house build), from build `2.2.0-fdbc15e-20261029T084034Z`, signed by the owner with `rel-2026a`
  (publisher Eleway) through `build/nuitka/Publish-CRATOR.ps1`: `CRATOR-Setup-2.2.0-win-x64.exe` 199,189,174 bytes,
  SHA-256 `a2ff6918...a0252ef`; `CRATOR-2.2.0-win-x64.zip` = `CRATOR.zip` 230,173,284 bytes. No licence; Second
  mark Decide (ADR-040); `Error` column.
- **2 November 2026: CRATOR 2.3.0, in-house edition, published** (12:10 IST) in the private
  `SiddiumCore/CRATOR-SilverZone` v2.3.0, signed by the owner with `rel-2026a` through `build/nuitka/Publish-CRATOR.ps1`
  (12:02 IST; its smoke test: self-tests 14 + 8, `integrity: ok`, healthy in 1.6 s):
  `CRATOR-Setup-2.3.0-win-x64.exe` 199,396,679 bytes, SHA-256 `7013bf29...8d178d09`; `CRATOR-2.3.0-win-x64.zip` =
  `CRATOR.zip` 230,382,213 bytes, SHA-256 `bf0553a5...718ec714ef`. How it was built and checked: a first build
  `2.3.0-b75be87-20261101T193322Z` from `launch` `b75be87` (the owner's three lists of 1 November, ADR-041 to ADR-043,
  and the Intelligence switch, ADR-044). The payload passed the pre-signing check (self-tests; the samples, EBSR002 and
  MBDL001 equal to the source cell for cell; the switch through the packaged agent), which also found the crossed-out
  notes' order (`Update_this.md` item 20, fixed after). Microsoft Defender's definitions of 1 November 2026 then
  detected the frozen launcher (`Program:Win32/Contebrew.A!ml`) and removed the package's root `CRATOR.exe`
  ([[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]]). After the owner allowed it on this PC, compiled
  again as `2.3.0-b82c1de-20261101T201630Z` from `b82c1de` (with item 20): started through the root launcher from a
  temporary install, equal to the source cell for cell on the three batches with handwriting offline; that build is
  the one published. It does not have the one-marker-search fix ported the same afternoon (ADR-041).
- **2 November 2026: CRATOR 2.3.1, in-house edition, published** (13:29 IST, marked Latest; tag `v2.3.1` on
  `cc0c0a2`) in the private `SiddiumCore/CRATOR-SilverZone` v2.3.1, signed by the owner with `rel-2026a` through
  `build/nuitka/Publish-CRATOR.ps1` (13:25 IST; its smoke test: self-tests 14 + 8, `integrity: ok`, healthy in 1.5 s):
  `CRATOR-Setup-2.3.1-win-x64.exe` 199,400,208 bytes, SHA-256 `32ea8215...1aa7ef32ff`; `CRATOR-2.3.1-win-x64.zip` =
  `CRATOR.zip` 230,385,713 bytes, SHA-256 `5cfdb854...cf7037dd`. 2.3.0 plus one marker
  search per sheet ([[Knowledge/CRATOR/05_Decisions/ADR-041 - Marker Repair and Upright Crop Check|ADR-041]], `ac79c86`,
  ported from the main CRATOR; owner: "Yes, build 2.3.1 after checks"). Build `2.3.1-6c39330-20261102T073518Z` from
  `launch` `6c39330`. Pre-signing check: installed in a temporary folder and started through the root launcher;
  self-tests 14 + 8, `integrity: ok`; packaged against source cell for cell on the samples, EBSR002, MBDL001
  (handwriting offline) and EBSR002 with olympiad-50 (every sheet refused): 0 cells differ; the Intelligence switch
  through the packaged agent.
- **9 November 2026: CRATOR 2.3.2, in-house edition, published** (20:53 IST, marked Latest; tag `v2.3.2` on
  `1e394c9`) in the private `SiddiumCore/CRATOR-SilverZone` v2.3.2, signed by the owner with `rel-2026a` through
  `build/nuitka/Publish-CRATOR.ps1` (its smoke test: self-tests 14 + 8, `integrity: ok`, healthy in 1.5 s):
  `CRATOR-Setup-2.3.2-win-x64.exe` 200,076,606 bytes, SHA-256 `5f4cc38c...edef1d1e`; `CRATOR-2.3.2-win-x64.zip` =
  `CRATOR.zip` 231,169,717 bytes, SHA-256 `386f1fe3...b763e523`. 2.3.1 plus ADR-045 to
  ADR-051 (Decide without review, reading inside the printed circle, the e-mail and mobile check, value boxes, blank
  boxes, all values from AI on a sheet sent, the Google batch at half price, readers disagree, batch names; owner:
  "Yes do all, build the zip and exe and upload to the repository"). Build `2.3.2-bfb76a3-20261109T142308Z` from
  `launch` `bfb76a3` (pushed first, so the tag lands on it). Pre-signing check: installed in a temporary folder and
  started through the root launcher; self-tests 14 + 8, `integrity: ok`; packaged against source cell for cell on the
  repository's inputs, the EBSR fixtures, 200 EBSR002 sheets and 200 MBDL001 sheets (handwriting offline): 0 cells
  differ.
- **12 November 2026: CRATOR 2.3.3 compiled again and checked, waiting for the owner's signing** (owner: "Do all
  this then push, then create the exe and the zip ... in the morning i will sign it", then "do the best you can ...
  it should be able to catch all the cut outs ... when you build and test it, tell me and i will sign it"). 2.3.2 plus
  ADR-052 to ADR-055 (result columns in any order and title; the AI key saved in Settings, Change sheet, one folder
  window, tabs; bundle batches in shared CSV, Excel and Access folders, JPG copies, CRATOR's own folders refused; a
  column renamed in the drawer keeps its place; printed details a student wrote on, 1 in a Correction column for the
  team, never read with AI) and the 12 November changes (ADR-055): the drawer's Test reads printed details as a run
  does and shows a sheet written on; the printed-details zone orange on a sheet written on; Results shows CRATOR's
  own columns for the open sheet (**In the result files**); `Correction` blank on a sheet not checked; areas left out
  not looked at inside a value's box; a teacher's red pen counts; writing 30 px after the print counts. Build
  `2.3.3-c209e1f-20261112T110727Z` from `launch` `c209e1f`, unsigned (`build_release.ps1 -Production -Unsigned
  -Version 2.3.3 -ReleaseKeyId rel-2026a`, Nuitka 8 min 25 s), no Defender detection. Pre-signing check (scratchpad
  `presign_check_233f.py`): installed in a temporary folder and started through the root launcher; self-tests 14 + 8,
  `integrity: ok`; packaged against source cell for cell on the repository's inputs and 200 sheets each of MBDL001,
  EBDL004, EBDL002 with his Final_Template (name box ending above the red labels) and the same 200 EBDL002 with
  Handwriting Off: 0 cells differ (`Correction`: MBDL001 7, EBDL004 14, EBDL002 10 and blank on its 4 sheets not
  aligned; with Handwriting Off blank on all). EBSR002 and the EBSR fixtures were left out: his EBSR template was no
  longer in his app (deleted 12 November); the build before, which differs only in the printed-details check (a zone
  that template does not have), passed them with 0 cells different. Earlier 2.3.3 builds, not to be signed
  (`pending-signature.superseded.json`): `6e73869` (printed details read with AI), `ffab1e4` (before the 12 November
  changes), `5aa00ec` (before the areas-left-out fix) and `a9c0394` (before red pen and the closer gap). (The
  `Version 2.3.3` commit's message still describes the first build.)
- **15 November 2026: CRATOR 2.4.0 set in source, not built** (the owner's list of 14 November, after a run of
  1,07,000 sheets with the installed 2.3.3; owner: "YEs merge" into `launch` as soon as all passes, and "Yes install"
  `onnxruntime-directml` into `omr` at delivery). 2.3.3 plus ADR-056 to ADR-062: a large run starts at once and writes
  its result files in steps by a process of its own; Results at a lakh of sheets from a per-batch index; the scans read
  moved to Processed_files and Error_files and the sheet count in the file names; the column order kept in the
  template (ticks, left-out columns, Replace on import); offline handwriting faster on the processor and on the
  graphics card; Do not read this value and printed values read once where the processor reads; AI's e-mail
  addresses tidied and a doubtful letter settled by the parent's name; files replaced while they are read never taken
  for missing; Settings' This computer's graphics card panel with Check now (the owner, 15 November). Last tip on
  `wp-a`: `922d185` (`779d8ba`, the UI build on the merge of the panel, plus the speed probe's fix the 1-lakh run
  found). The owner's four batches against 2.3.3 (switch off
  and on): 0 differences in the record, CSV, Excel cell for cell (but Run info's Output folder, Started and Processing
  speed) and Access; names differ by the count only. The 1-lakh run on `779d8ba` (1,09,080 sheets): first sheet 0.1
  min after the click, result files at 65.2 min, move done at 66.7; Results worked throughout (808 actions, no failure);
  it found the speed probe's fault (72% of the handwriting on the processor, no reading affected), fixed before
  delivery; one correction at the finish's handover waited 49.6 s (saved), stated as a limit (ADR-060, Next steps).
  The fix proven on 40,905 and 59,994 sheets (about 89% read by the card, every probe right), MBDL001 identical on all
  2,727 sheets, four processors with the card kept. Full suite on `922d185` in the delivered `omr` environment: 12,765
  passed (9 skipped, 2 expected failures), web tests 9 + 136, `tsc` and the Guide check clean.
- **16 November 2026: CRATOR 2.4.0 compiled and checked, waiting for the owner's signing.** `launch` `5894717`
  (`80436d4`, the handwriting reader's start, and the release changes: `onnxruntime-directml` 1.23.0 in the build
  environment, its `DirectML.dll` in the package, DirectML's own licence in the notices, `make_build_env.ps1 -Update`;
  full suite 12,786 passed, 9 skipped, 2 expected failures). Build `2.4.0-5894717-20261115T222334Z`, unsigned
  (`build_release.ps1 -Production -Unsigned -Version 2.4.0 -ReleaseKeyId rel-2026a`, Nuitka 16 min 53 s with the PC in
  the owner's use), 1,907 files, 618 MB; the frozen launcher; no Defender detection. Pre-signing check (scratchpad
  `presign_check_240.py`): installed from a ZIP made as the release makes it (256,226,728 bytes, 1,907 entries,
  644,495,795 bytes expanded, largest ratio 11.6) and extracted by the updater's own `safe_extract`; self-tests
  15 + 9; MBDL001 (2,727 sheets) by the package and the source: with the graphics card every cell of CSV, Excel and
  Access the same, the card read on both (the package's own `DirectML.dll`); with it off 3 cells of
  `Subject_Printed` differ in spaces, the read-once layer's run-to-run variation (the source against itself: 9); card
  against off, the read-once differences ADR-061 lists for MBDL001; Settings' Check now ready (about 4 times the
  processor); Results, the move switch, the counted file names and the large-runs check passed; healthy `/health` in
  3.7 s after extraction. Setup over an installed copy proved by the installer's code and the October TEST gate only.
- **23 November 2026 (morning): CRATOR 2.5.0 compiled and checked; superseded the same day, never signed (next
  entry).** `launch` `51c053a`
  (`int-250`: sheets scanned upside down read upright, ADR-063; printed details not read, the correction window,
  ADR-064; the correction check, round 3 at half resolution, threshold 0.60, ADR-065; the Correction of the sheets its
  finder flags decided by AI in the Google batch, ADR-066). Full suite on `51c053a`'s tree: 12,891 tests, 12,851
  passed and the 9 that failed under the 4-shard load passed alone (8 updater redirect tests without the dead proxy,
  one upside-down timing test), 29 skipped, 2 expected failures; web tests 9 + 139, `tsc` and the Guide check clean;
  a headless UI check 14 of 14. Build `2.5.0-51c053a-20261123T002610Z`, unsigned (`build_release.ps1 -Production
  -Unsigned -Version 2.5.0 -ReleaseKeyId rel-2026a`, Nuitka 8 min 55 s; the first attempt stopped in the C
  compilation on 93 empty entries of the compiler cache left by builds of 17-20 November, removed, nothing else of the
  cache touched), 1,908 files, 620 MB, seven encrypted models; the frozen launcher; no Defender detection.
  Pre-signing check (scratchpad `presign_check_250.py`), every row passed: installed from a ZIP made as the release
  makes it (256,755,217 bytes, 1,908 entries, 645,817,692 expanded, largest ratio 11.6) and extracted by the updater's
  own `safe_extract`; self-tests 16 + 10 (the correction check included); a copy of Final_Template migrated by the
  owner's script (one window, Check with AI on, 70 columns, Correction last); MBDL001 (2,727 sheets) by the package
  and the source, with the graphics card and without: every cell of CSV, Excel and Access the same, card against off
  the same, the card read on both (the package's own `DirectML.dll`); Settings' Check now ready (0 of 1,536 values
  different); the 300 twins: the 60 turned read upright and every column equal to the upright twins'; Handwriting Off
  gives every straightened sheet its Correction, equal to the run with handwriting; Results, the move switch, the
  counted file names and the large-runs check passed; healthy `/health` in 3.2 s after extraction. One real AI check
  (the owner's approval): 100 sheets of New_Input2's EBDL006 through the package's own Google batch (the key only in
  that start's environment): done in 133 s for Rs 3.46; the record's finder flags (50) equal the frozen round-3
  copy's; Correction is AI's answer on all 50 flagged sheets (12 marked) and 0 on the 50 others; AI's answers equal
  WP-AI's frozen ones on all 49 sheets it has; the contact values equal WP-AI's source run's on 100 of 100.
- **23 November 2026 (afternoon): CRATOR 2.5.0 rebuilt with the Access file as a Jet 4 `.mdb`, checked, published
  15:31 IST.** `launch` `4c93cb9` (`f893cf7` and `wp-x`: the Access result file an Access 2002-2003 `.mdb`
  for the ERP, an older batch's `.accdb` listed and replaced when its files are written again, the Access text
  import's encoding fix; ADR-054 addendum, `Update_this.md` item 47). Full suite 12,912 tests: 12,873 passed and the
  8 updater redirect tests that fail under the dead proxy passed alone, 29 skipped, 2 expected failures; web tests
  9 + 139, `tsc` and the Guide check clean; Process and Settings show "Access (.mdb)". The morning's build's
  `pending-signature.json` renamed `pending-signature.superseded.json`. Build `2.5.0-4c93cb9-20261123T090708Z`,
  unsigned (the same command; Nuitka 8 min 34 s), 1,908 files, 620 MB, seven encrypted models, the frozen launcher, no
  Defender detection. Pre-signing check (`presign_check_250.py`, adapted to the `.mdb`), every row passed: the same
  rows as the morning's (the owner's template, migrated by then, copied as it is: one window, Check with AI on, 70
  columns, Correction last), and `M1_2727.mdb` a Jet 4 database ("Standard Jet DB", version byte 1) equal cell for cell
  to the CSV and the Excel file in the package's and the source's runs (rows matched by the scan's path: an Access
  table has no order); an older batch's `.accdb` in the output folder untouched by a plain run. Settings' Check now:
  the package answered 200 and its check ran and ended ready (0 of 1,536 values different), but in both runs of the
  check that day the connection was dropped while the check script read that answer (`WinError 10053`); the script
  then read the check's state and followed its job (the source agent, asked three times, never dropped it; not seen
  on the morning's build). The real AI check (the same 100 EBDL006 sheets): Rs 3.46, 204 s, the same results as the
  morning's (50 flagged, 12 marked by AI, 49 of 49 equal to WP-AI's frozen answers, contact values equal on all 100).
- **24 November 2026: CRATOR 2.5.1 compiled and checked; published by the owner at 00:27 IST.** `launch` `8c4b87e`
  (`int-251` from `53c0555` = the published 2.5.0: `wp-u` with `wp-s`, the processor split for 2.5.0's workload,
  ADR-059 addendum, and the Process tab made plain, ADR-067; `wp-gd`, the Guide rewritten for it; both merges without
  a conflict). Full suite 12,966 tests: 12,926 passed and the 8 updater redirect tests that fail under the dead proxy
  passed alone, 30 skipped, 2 expected failures; web tests 9 + 148, `tsc` and the Guide check clean (16 chapters, 659
  ids, 71 screenshots); a headless UI check of the new Process tab 44 of 44 (the three handwriting choices, the
  migration of saved choices, Settings > AI "When AI checks the handwriting", "Access (.mdb)", Save JPG copies in, the
  run panel during a run without AI and during one whose Google batch could not be sent). Build
  `2.5.1-8c4b87e-20261123T182205Z`, unsigned (`build_release.ps1 -Production -Unsigned -Version 2.5.1 -ReleaseKeyId
  rel-2026a`, Nuitka 12 min 56 s; the compiler cache checked first: 2,003 entries, none empty, 0-byte or dangling),
  1,908 files, 646,079,233 bytes, seven encrypted models, the frozen launcher; Defender found nothing (definitions
  1.463.429.0). Pre-signing check (scratchpad `presign_check_251.py`, WP-K's 2.5.0 check with two parts added), every
  row passed: installed from a ZIP made as the release makes it (256,898,991 bytes, 1,908 entries, 646,079,233
  expanded, largest ratio 11.6) and extracted by the updater's own `safe_extract`; self-tests 16 + 10; the owner's
  migrated Final_Template copied as it is (one window, Check with AI on, 70 columns, Correction last); MBDL001 (2,727
  sheets) by the package and the source, with the graphics card and without: every cell of CSV, Excel and Access the
  same, card against off the same, the card read on both (the package's own `DirectML.dll`); `M1_2727.mdb` a Jet 4
  database equal cell for cell to the CSV and the Excel file; an older batch's `.accdb` untouched; Settings' Check now
  ready (0 of 1,536 values different; its answer reached the check script this time); the 300 twins (60 turned read
  upright, every column equal); Handwriting Off gives Correction; Results, the move switch, the counted file names,
  the large-runs check; healthy `/health` in 3.7 s after extraction. New: JPG copies of 100 MBDL001 sheets made by the
  package beside a reading with offline handwriting, into the default folder (`Compressed Files\MBDL001`) and into a
  chosen folder (`<chosen>\MBDL001`, no Compressed Files made, the scans moved afterwards): 100 copies each, byte for
  byte the same in both folders, the scans unchanged; the processor split in each run's own status equal to
  `cpu_budget.py` for this PC (28 logical processors, above the 16 the new split applies to: 2.5.0's split, 13 bubble
  workers and 7 readers without JPG copies, 10 and 7 with 4 JPG workers at normal priority). The real AI check (the
  same 100 EBDL006 sheets through the package's own Google batch): Rs 3.46, 204 s, 50 flagged (equal to the frozen
  round-3 copy), 12 marked by AI, 49 of 49 equal to WP-AI's frozen answers, contact values equal on all 100.
- **29 November 2026: CRATOR 2.6.0 compiled and checked; published by the owner at 18:09 IST** (Latest, tag `v2.6.0`
  on `93ea305`; the ZIP, the Setup and `release.json` equal to GitHub's digests, the signature verified with the
  updater's own check; the migrated template exported as "Final_Template for 2.6.0 (mbdl0012332)" for the office PCs,
  which need 2.6.0 before they import it). `launch` `9def441`
  (`int-260` from `95c18cd` = the published 2.5.1: `wp-v` 541a762 squashed into one commit, `5dda5b4`: the corrected
  values of five printed details, ADR-068, with WP-REL's review findings fixed (a value column another zone writes is
  refused; a values request with no answer names the verdict's details); version 2.6.0; UI build). Full suite 13,012
  tests: 12,971 passed, the 8 updater redirect tests (dead proxy) passed alone, and one test that fails
  only after `test_integrity` in the same process (it leaves the thread below normal; both unchanged since 2.5.1) passed
  alone; 30 skipped, 2 expected failures; web tests 9 + 156, `tsc` and the Guide check clean; names check and leak scan
  clean. A headless and agent check on a copy of the owner's template migrated by `migrate_owner_values.py`, 35 of 35:
  the drawer's corrected-value fields, a value column of the contact box's refused by the agent and shown in the drawer,
  a 160-sheet run without AI (75 columns, the five blank, Correction the local check's, `.mdb` = CSV = Excel, JPG
  copies), stand-in AI values in the files (CSV = Excel = `.mdb` with non-English letters, the unclear one named),
  a values request with no answer naming the verdict's details, a batch made by 2.5.1 re-saved unchanged; its readings
  equal 2.5.1's on the same 160 sheets. The owner's template migrated by the task master the same day (backup "before
  the corrected values"). Build `2.6.0-9def441-20261129T112435Z`, unsigned (`build_release.ps1 -Production -Unsigned
  -Version 2.6.0 -ReleaseKeyId rel-2026a`, at below normal priority, Nuitka 11 min 52 s; the compiler cache checked
  first: 1,938 entries, none damaged), 1,908 files, 646,449,374 bytes, seven encrypted models, the frozen launcher;
  Defender found nothing (definitions 1.463.520.0). Pre-signing check (scratchpad `presign_check_260.py`, at below
  normal priority), every row passed: every row of 2.5.1's (MBDL001 package = source cell for cell with the card and
  without, `M1_2727.mdb` Jet 4 = CSV = Excel, an older `.accdb` untouched, Check now ready with 0 of 1,536 values
  different, the twins, Handwriting Off, the moves, the counted names, the ZIP within the updater's limits at
  257,023,333 bytes, healthy `/health` in 3.2 s, JPG copies in the default and a chosen folder byte for byte the same,
  the processor split in the run's status), the owner's migrated template copied as it is (75 columns, Correction then
  the five), the five blank on every sheet of the ten runs without AI, a batch made by 2.5.1 re-saved by the package
  with every cell unchanged (70 columns). The real AI check (the same 100 EBDL006 sheets through the package's own
  Google batch, now with its second round): Rs 4.01, 244 s; 50 flagged (equal to the frozen round-3 copy), 12 marked,
  49 of 49 equal to WP-AI's frozen answers; the contact values and AI's verdicts equal 2.5.1's step on all 100 (0
  verdicts, 0 Correction cells different); the values round asked 12 sheets: 10 with values (13 values), 2 with none of
  the five corrected, 3 details unclear, blank and named in Handwriting To Check, none failed; values only on sheets
  AI marked, each as laid; the batch's `E6_100.mdb` Jet 4 = CSV = Excel cell for cell with the values.
- **1 December 2026: CRATOR 2.6.1 compiled and checked; published by the owner at 12:33 IST** (tag `v2.6.1` on
  `967b742`; the ZIP, the Setup and `release.json` equal to the local build's digests). `launch` `80df6b7`
  (`int-261` from `635a0d9` = the published 2.6.0: `wp-w` ea55a05 squashed as `bb54231`, a cell that names a column
  names it by its title, ADR-069, `Update_this.md` item 50; version 2.6.1; UI build). The owner's ERP column names are
  titles in his template (the task master, revision 483d2decb1f51c40). Full suite 13,016 tests: 12,974 passed, the 8
  updater redirect tests (dead proxy) and two timing tests that failed under load (unchanged since 2.6.0) passed alone,
  30 skipped, 2 expected failures; web tests 9 + 156, `tsc` and the Guide check clean; names check and leak scan clean.
  The file rows of three batches built by 2.6.0's and 2.6.1's code: without titles every cell the same; with titles
  only Review Notes and Handwriting To Check differ. A headless and agent check on a copy of his live template, 16 of
  16: a 160-sheet run without AI ends with his list, every Handwriting_To_Check name a header column, Review_Notes by
  the titles, CSV = Excel = `.mdb` with the `.mdb`'s fields equal to the header, Results on screen under the columns'
  own names; a 2.6.0 and a 2.5.1 batch re-saved: the header as before, only their Review Notes cells naming a titled
  column changed, each by that title. Build `2.6.1-80df6b7-20261201T012956Z`, unsigned (`build_release.ps1 -Production
  -Unsigned -Version 2.6.1 -ReleaseKeyId rel-2026a`, at below normal priority, Nuitka 10 min 25 s; the compiler cache
  checked first: 2,026 entries, none damaged), 1,908 files, 646,475,168 bytes, seven encrypted models, the frozen
  launcher; Defender found nothing (definitions 1.463.548.0). Pre-signing check (scratchpad `presign_check_261.py`, at
  below normal priority), every row passed: every row of 2.6.0's (MBDL001 package = source cell for cell with the card
  and without, `M1_2727.mdb` Jet 4 = CSV = Excel, an older `.accdb` untouched, Check now ready with 0 of 1,536 values
  different, the twins, Handwriting Off, the moves, the counted names, the ZIP within the updater's limits at
  257,031,470 bytes, healthy `/health` in 3.7 s, JPG copies in the default and a chosen folder, the processor split,
  the five blank without AI); his ERP column names on the four MBDL001 runs (the header ends with his list, 3,930
  Handwriting_To_Check names all header columns, 2,100 Review_Notes notes by title and none by a titled column's own
  name, the Excel header and the `.mdb`'s fields equal the CSV header) and on the AI step's files; a 2.5.1 batch
  re-saved with only its 17 Review Notes cells naming a titled column changed, each by that title. Check now's answer
  was dropped on its way to the check script once (`WinError 10053`); the script followed the check's job, which ended
  ready. The real AI check (the same 100 EBDL006 sheets through the package's own Google batch, with its values
  round): Rs 4.01, 365 s, the same tokens as 2.6.0's step; 50 flagged, 12 marked, 49 of 49 equal to WP-AI's frozen
  answers; the contact values and AI's verdicts equal 2.6.0's step on all 100, and so do its 13 corrected values; 3
  details unclear, blank and named in Handwriting_To_Check; the batch's `E6_100.mdb` = CSV = Excel with the values.
- **6 December 2026: CRATOR 2.6.2 compiled and checked; published by the owner at 18:46 IST** (tag on `378da78`).
  `launch` `dffd3e1`
  (`int-262` from `967b742` = the published 2.6.1: `wp-co` 6a478f8 squashed as `6585878`, corrections only, ADR-070,
  SilverZone only, with the review's fixes F1-F4 and B1 in it; version 2.6.2; UI build). A template with no handwriting
  box whose correction window is checked with AI (the owner's Corrections_Only, for his old 1.27 lakh sheets) now sends
  the windows the check on this computer flags to AI with With AI check: the Google batch and its values round, or at
  once during the reading. Full suite 13,028 tests: 12,987 passed, the 8 updater redirect tests (dead proxy) passed
  alone, one 2.6.0 test failed once under load (a batch's check still marked running after 30 s; unchanged code) and
  passed alone 3 of 3 and with its file 45 of 45, 30 skipped, 2 expected failures; web tests 9 + 160, `tsc` and the
  Guide check clean; names check and leak scan clean (scratchpad `leak_scan_262.py`: the earlier scripts' sources were
  removed in the 4 December clean-up). A headless and agent check, 38 of 38, on private agents of 2.6.2 and of 2.6.1
  (160 MBDL001 sheets, a copy of his live template, a copy of the Corrections_Only zip, a plain bubble copy): the
  requests, worker split, files, records and the Google batch's 201 request lines of his full template and of the
  plain copy the same as 2.6.1's, and so are the full template's batch screens; Corrections_Only: 16 columns, FILENM,
  FILE, Folder, the barcodes and Correction equal to the full template's run, its batch only the 41 flagged windows
  (each request byte for byte the full template's), the screens counting and naming the windows, a run whose every
  window was refused saying so; 2.6.1 reads that template as Don't read and opens and re-saves its batches unchanged.
  Build `2.6.2-dffd3e1-20261206T102808Z`, unsigned (`build_release.ps1 -Production -Unsigned -Version 2.6.2
  -ReleaseKeyId rel-2026a`, at below normal priority, Nuitka 21 min 26 s: the compiler cache had 101 entries left after
  the clean-up, none damaged), 1,908 files, 646,493,483 bytes, seven encrypted models, the frozen launcher; Defender
  found nothing (definitions 1.463.631.0). The first attempt stopped before compiling: the clean-up had also removed
  the Dependency Walker cache (`CRATOR-nuitka\cache\downloads\depends\x86_64`), which a build must have.
  `depends22_x64.zip` was fetched again from dependencywalker.com (the file Nuitka fetches), taken only because its
  SHA-256 equals the build's pin, `depends.exe` and `depends.dll` unpacked from it; Defender found nothing in them.
  Pre-signing check (scratchpad `presign_check_262.py`, at below normal priority), every row passed: every row of
  2.6.1's, with the inputs the clean-up removed replaced (MBDL001 linked from Downloads, the 300 twins made again, a
  stand-in `.accdb` left byte for byte by a plain run, a 2.6.0 batch re-saved as 2.6.1 re-saved it, 2.6.1's recorded AI
  step for WP-AI's lists and answers); Corrections_Only imported from a copy of the zip (sha256 40567a41...): on the
  whole MBDL001 16 columns, 353 sheets flagged (= the full template's), FILENM, FILE, Folder, the barcodes and
  Correction equal sheet for sheet, the five blank without AI, `.mdb` = CSV = Excel. Two real AI steps on the same 100
  EBDL006 sheets, Rs 5.67 in all: Corrections_Only started as the Process screen starts it (With AI check, after the
  reading): a batch of the 50 flagged windows only, then the values of the 12 AI marked, Rs 1.66, 225 s, equal to
  2.6.1's step on every sheet (the flag, AI's verdict, Correction, the five corrected values, the unclear ones named in
  Handwriting_To_Check); the full template's Google batch: Rs 4.01, 264 s, the same tokens as 2.6.1's step, the contact
  values, AI's verdicts and the 13 corrected values equal.
- **9 December 2026: CRATOR 2.6.3 compiled and checked, waiting for the owner's signing.** `launch` `d5e10a9`
  (`int-263` from `378da78` = the published 2.6.2: `wp-g` 7e67427 squashed as `af7abb4`, ADR-071, AI's answers said
  plainly on Results, no easy second payment, unattended signing, with the review's fix (a confirmed re-send cancelled
  before any answer keeps the earlier answers in) and two wording points; version 2.6.3; UI build). Full suite 13,052
  tests: 13,011 passed, the 8 updater redirect tests (dead proxy) passed alone without it (84 of 84), one drawer timing
  test missed its budget under load (563 ms against 400) and passed alone 3 of 3 (with its file it misses it on 2.6.2's
  code too, about 505 ms; no drawer code changed), 30 skipped, 2 expected failures; web tests 9 + 169, `tsc` and the
  Guide check clean; names check and leak scan clean. A headless check of Results on private agents with a stand-in
  Google (the 8 December state; a run with no AI answer; a confirmed re-send cancelled before any answer): **AI's
  answers are in.** with the batch, its cost and the cancelled one; no plain send button; every paid send in the menu
  behind its question, Cancel focused, Enter sends nothing, a yes says `resend: true`; a request without it refused
  (409), the stand-in saw nothing. 2.6.2 and 2.6.3 write the same result files from runs 2.6.3 wrote (a re-send kept,
  the failed sheets read). Build `2.6.3-d5e10a9-20261209T061204Z`, unsigned (`build_release.ps1 -Production -Unsigned
  -Version 2.6.3 -ReleaseKeyId rel-2026a`, at below normal priority, the Dependency Walker cache checked first, Nuitka
  13 min 32 s), 1,908 files, 646,758,543 bytes, seven encrypted models, the frozen launcher unchanged; Defender found
  nothing (definitions 1.463.660.0). Pre-signing check (scratchpad `presign_check_263.py`, at below normal priority),
  45 of 45 rows passed: every row of 2.6.2's and the re-send guard. Two real AI steps on the same 100 EBDL006 sheets,
  Rs 5.67 in all (WP-AI's ledger Rs 279.36 to Rs 285.02), Google refused nothing: Corrections_Only (With AI check,
  after the reading) Rs 1.66, 347 s, equal to 2.6.2's step on every sheet (the flag, AI's verdict, Correction, the
  values, the unclear ones named); the full template's Google batch Rs 4.01, 323 s, the same tokens as 2.6.2's step, the
  contact values, AI's verdicts and the 13 corrected values equal. The re-send guard, on copies of those two runs, the
  package with a dummy key and a stand-in Google that records every connection and refuses it: a send without
  `resend: true` refused (409, "Not sent. AI has already read this batch: ..."), nothing reached the stand-in, no file
  and no batch changed; the control with `resend: true` reached `generativelanguage.googleapis.com`, then cancelled,
  the earlier answers still in. The AI key in none of the 1,203 files the check wrote.
- **22 December 2026: 2.7.0 planned, the new marking rules ([[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]).** 2.6.3 was published on
  9 December. From it (`launch` 7a5429b): the rules (`wp-m`: `8903a8d`; `6850a88` after AI
  reviewers judged every changed answer without knowing which was new; `ef6d63d`, final, which mends two answers), then their pictures, texts, Guide and notes
  (`wp-m-docs`). Decide leaves out a crossed-out fill beside a mark that is not crossed, a mark under two thirds as filled
  as the darkest, and a tick's tail. Everything else reads as in 2.6.3. The owner allowed signing and publishing this
  release if everything passes.
  The hidden key (738 clear questions, labelled by AI models, checked by no person): 588 right in 2.6.3, 719 in the first
  version (the only blind score), 725 in the final one.
- **23 December 2026: 2.7.0 compiled and checked.** `launch` `495592e` = `int-270`: `7a5429b` with `wp-m-docs` 652419f squashed
  (`d1d36a4`), version 2.7.0 (`4d64a24`), UI build. All 22 batches against 2.6.3: 2,205 of 719,078 answers change, on 1,307 of
  23,651 sheets; status, flags, standard reading and barcodes the same on every sheet (ADR-072). Full suite 13,016 passed, 31
  skipped, 10 failed: the 8 known redirect tests under the dead proxy (without it the file passes 84 of 84) and two that
  passed alone, 3 of 3 each. Web 9 and 170, `tsc` and Guide check clean. Build `2.7.0-495592e-20261222T222200Z`, unsigned
  (`-Production -Unsigned -Version 2.7.0 -ReleaseKeyId rel-2026a`, at idle priority with an empty compiler cache, 35 min),
  1,908 files, 647,722,767 bytes, the frozen launcher unchanged; Defender found nothing (definitions 1.467.121.0).
  Pre-signing check: 40 rows passed, none failed, 9 not run. Passed among others: MBDL001 read by the package differs from
  2.6.3 in exactly the 253 reviewed answers (148 sheets) and in nothing else; package = source on all 2,727 sheets, with and
  without the graphics card; a batch read by 2.6.3 and saved again keeps every cell. Not run: the rows that compare an AI
  step on 100 sheets with 2.6.2's, and the re-send guard on the package, because the records they need were lost from the
  scratchpad; no AI code changed since 2.6.3, and the guard is covered by `tests/test_ai_resend.py` and
  `web/tests/AiResend.test.tsx`. A small real AI step instead: 3 sheets at once and the same 3 as a Google batch, both
  answered, about Rs 0.51 (ledger Rs 285.02 to about Rs 285.53). The AI key in none of the 358 files the check wrote.
  **Published on 23 December 2026, 04:48 IST** with `Publish-CRATOR.ps1 -Unattended`, as the owner had asked: tag `v2.7.0` on
  `39e490d`, marked Latest; the signature verified, the signed copy started and its pages loaded before the upload; all six
  files on GitHub equal the local ones by SHA-256 (ZIP `c90961c1...cd309b`, Setup `21c69b0f...8ab615`).
- **23 December 2026: 2.8.0 planned: sheets of another form, a warning before the run, blank Paper Types.** From 2.7.0 (`launch`
  `fcf5a09`), branch `int-280`. A sheet printed on another form is an error instead of being read with wrong answers, and
  Process warns before a run when the scans do not look like the chosen template ([[Knowledge/CRATOR/05_Decisions/ADR-073 - A Sheet of Another Form Is an Error, a Warning Before the Run|ADR-073]]: `747c5e2`, and
  `73550b9` with the findings of an independent review: right sheets on calibrated templates had become errors). In Paper Type a filled
  bubble no longer passes for clean print ([[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]], "Correction: blocks of few rows": `0869cbe`). The owner allowed
  signing and publishing this release if everything passes.
  The 22 batches (23,651 sheets): one sheet becomes an error (DBDL0050217); 69 Paper Type values on 54 sheets change, 50 right,
  4 wrong, 15 that nobody can decide, looked at by the engineer and by the task master, by no person of the company. With a
  wrong template 91 % of the sheets become errors.
  Full suite on `0869cbe` (only the version number came after it): 13,209 tests, 13,168 passed, 32 skipped, 9 failed: the 8
  known redirect tests under the dead proxy (without it the file passes 84 of 84), and
  `test_a_thread_goes_below_normal_and_back`, which passes alone: `test_integrity.py`, run before it in the same process,
  leaves that process's main thread at low priority (the same with 2.7.0's sources; the program is not affected). Web 9 and
  178, `tsc` and the Guide check clean.
- **23 December 2026: 2.8.0 compiled and checked.** `launch` `27721b4` = `int-280`. All 22 batches with the finished 2.8.0 (`0869cbe`) against 2.7.0, 23,651 sheets, 1,298,550 values: exactly the 69 reviewed Paper
  Type values change; status and issues differ on DBDL0050217 only; the ordinary reading is the same on every sheet. 800 sheets of
  the sister form with their own template: no difference.
  Build `2.8.0-27721b4-20261223T030915Z`, unsigned, idle priority, 10 min with the compiler cache of 2.7.0; 1,908 files,
  648,358,086 bytes, the launcher the same as 2.7.0's; Defender found nothing (definitions 1.467.128.0).
  Pre-signing check: 51 rows passed, none failed, 7 not run (the AI steps on 100 sheets: the records they need were lost
  earlier, and no AI code changed). Among the passed: MBDL001 (2,727 sheets) and DBDL005 (509) read by the package equal
  2.7.0 but for the reviewed values and the one error sheet, package = source with and without the graphics card, the look
  before a run (right, wrong and mixed folders; nothing left behind), batches read by 2.7.0 and saved again keep every cell. A small
  real AI step (3 sheets at once and as a Google batch) was answered, Rs 0.51 (ledger Rs 286.03); the AI key is in none of the 504
  files the check wrote.
  **Published on 23 December 2026, 09:05 IST** with `Publish-CRATOR.ps1 -Unattended`, as the owner had allowed for this release: tag
  `v2.8.0` on `63f3643`, marked Latest; the signature verified, the signed copy started and its pages loaded before the upload; all
  six files on GitHub equal the local ones by SHA-256 (ZIP `d7bbc5f1...a45268`, Setup `1617c26a...da1a8e`).
- **26 December 2026: 2.8.1 compiled and checked: the packing of very large batches.** Why: the office PC's batch of 2,81,180 sheets went back to
  0 again and again ([[Knowledge/CRATOR/06_Challenges/Packing Stalled at 0 on a Very Large Batch|challenge note]], [[Knowledge/CRATOR/05_Decisions/ADR-074 - Packing Goes On, Little Memory, Says Why It Stops|ADR-074]]). `launch` `aa3200b` = `wp-pk` (ten commits) and the version. What is
  read, asked and sent is unchanged. The owner allowed signing and publishing this release if everything passes.
  Full suite on `aa3200b`: 13,317 tests, 10 failures, none new: 8 redirect tests that only meet the test setup's dead proxy (84 of 84 without it), the known
  timing test of the reader's growth (fails on 2.8.0 too), and one that met "Check now" in the moment a batch finishes (proven the same in 2.8.0, harmless).
  Build `2.8.1-aa3200b-20261226T162843Z`, unsigned, 12 min with the compiler cache; 1,908 files, 648,944,838 bytes; Defender: no threats (definitions 1.467.184.0).
  Pre-signing check: 47 pass, 0 fail, 11 not run: the paid AI steps. No real AI step was run for this release (the owner had not allowed one):
  `gemini_batch.py` is unchanged since 2.8.0 and the requests are byte for byte 2.8.0's.
  The built packer: killed at 11,160 of 21,808, it went on from 11,177; all 21,808 requests equal 2.8.0's, none twice; 0.93 GB at most.
  **Published on 26 December 2026, 22:23 IST** with `Publish-CRATOR.ps1 -Unattended`, as the owner had allowed for this release: tag `v2.8.1` on `615c2c7`,
  marked Latest; the signature verified, the signed copy started and its pages loaded before the upload; `release.json`, its signature and the
  ZIP then downloaded without signing in, the ZIP's hash equal to the signed one (ZIP `7e84eadb5d8a7061cbd077cb8b5df69d826f938508f2e5b407654af6c8589946`, Setup `2834d635e87abfa1abe06d36f31b59824d22fc8f3258bd5c9ac6d08a798326cc`).

Exact old logs and artifacts remain in [[Full_History_progress_Do_Not_delete]]. Add future release records using [[Knowledge/CRATOR/99_Templates/Release Record Template|Release Record Template]].
