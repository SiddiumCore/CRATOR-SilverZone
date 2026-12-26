---
type: status
status: current
platforms: [shared, windows, macos]
last_verified: 2026-12-23
tags: [crator, status/current]
---

# Status dashboard

For exact published artifacts and hashes, use [[Current_Progress]] and [[macos/Mac_Progress|Mac Progress]]. This note summarizes the source direction without pretending pending work is released. Unverified facts and decisions waiting on the owner: [[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]].

## In-house (SilverZone) edition (27 October 2026)

- This folder is the owner's in-house edition, a separate project backed up to the private
  `SiddiumCore/CRATOR-SilverZone` ([[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]).
  **2.2.0** published there on 29 October 2026; **2.3.0** (the owner's lists of 1 November, the Intelligence switch of
  [[Knowledge/CRATOR/05_Decisions/ADR-044 - Intelligence Switch|ADR-044]]) published on 2 November 2026 (build
  `b82c1de`); Microsoft Defender now flags the launcher, allowed on the owner's PC only
  ([[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]]). **2.3.1** (2.3.0 plus one marker search per sheet,
  ADR-041: a batch read with a template that does not fit it is fast again) published the same day (13:29 IST, build
  `6c39330`); it is the edition's latest release. Second mark **Decide** answers every bubble
  question by the team's workbook without review flags ([[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]]; its marking rules as of 22 December 2026: [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]); result files have an `Error` column (1 = goes to a
  person, answers blank); alignment-unsure sheets are errors; builds need no licence and update only from the
  edition's own repository. Checked on the owner's real batches on 27 October 2026 (review pile 276 to 67 sheets on
  EBSR002; reading 11-16% slower). In source since 2.3.1 (owner's list of 4 November 2026, waiting for his test, then
  2.3.2): result files with one reading (the Intelligence switch's, on for a new batch; no `|`), **Save readings**,
  Light marks usable with Decide, a per-block "Flag unclear or double marks for review", Unclear-mark sensitivity 10
  by default and plain words for both settings ([[Knowledge/CRATOR/05_Decisions/ADR-045 - Field Review Flag and Unclear-mark Sensitivity 10|ADR-045]],
  ADR-044 amendment); the same evening drawer templates read inside the printed circle, faint and doubtful marks are
  flagged, and sensitivity is back to 8 ([[Knowledge/CRATOR/05_Decisions/ADR-046 - Reading Inside the Printed Circle|ADR-046]]);
  then, as nobody reviews the answers any more, Decide gives final unflagged answers and judges a doubtful mark by
  its pencil lines ([[Knowledge/CRATOR/05_Decisions/ADR-048 - Final Answers Without Review|ADR-048]], replacing [[Knowledge/CRATOR/05_Decisions/ADR-047 - Doubt Written Into the Answer|ADR-047]]);
  8 November: e-mail addresses and mobile numbers are checked, a contact box is read value by value offline first and
  AI reads the whole box for the values that fail, result files list the handwriting still to check, and Results
  lists every sheet ([[Knowledge/CRATOR/05_Decisions/ADR-049 - E-mail and Mobile Check, Value Boxes, Whole List|ADR-049]]);
  that evening blank boxes stopped being "unclear" for a scanner streak or a box's side, and AI's cost was measured
  on 1,000 sheets, old way against new; a sheet sent to AI now gets all its values from AI (owner's choice) ([[Knowledge/CRATOR/05_Decisions/ADR-050 - Blank Boxes, Long Dash, AI Cost per Sheet|ADR-050]]);
  9 November: every batch goes to AI in a Google batch at half price, checked every 2 minutes, its result files written
  when AI's answers are in; a sure mobile number AI reads differently is flagged; batches can be named ([[Knowledge/CRATOR/05_Decisions/ADR-051 - Google Batch, Readers Disagree, Batch Names|ADR-051]]).
  In source since 2.3.2 (10 November 2026): every result column, CRATOR's own too, can be moved and renamed in the
  files, in Results and with the drawer's **Columns**, and the Layers follow ([[Knowledge/CRATOR/05_Decisions/ADR-052 - Result Columns in Any Order and Any Title|ADR-052]]);
  the same evening an AI key pasted in Settings is saved (pywin32 refused bytes), a template's sheet can be changed in
  the drawer, one folder window at a time opens in front, and CRATOR opens a tab only when it is started ([[Knowledge/CRATOR/05_Decisions/ADR-053 - AI Key Saved, Template Sheet, One Window|ADR-053]]).
  In source since 11 November 2026 (SilverZone only): batches are named after their bundle folders (`E2-E4_M3`) and
  saved in the output folder's CSV, Excel and Access folders, with JPG copies in Compressed Files made on the Process
  screen beside the reading or alone ([[Knowledge/CRATOR/05_Decisions/ADR-054 - Bundle Batches, Shared Output Folders, JPG Copies on Process|ADR-054]]).
  The same day: printed details a student wrote on (name, class, section, parent) are found offline and the sheet
  gets 1 in a Correction column for the team to check (0 otherwise; no AI: tried with the real AI the same evening,
  then removed at the owner's word) ([[Knowledge/CRATOR/05_Decisions/ADR-055 - Printed Details Corrected by Hand|ADR-055]]);
  a column renamed in the drawer keeps its place.
  **2.3.2** (up to ADR-051) published on 9 November 2026 (20:53 IST, build `bfb76a3`); it is the edition's latest
  release. **2.3.3** (all of the above) compiled again on 11 November 2026 after AI was taken out of printed details
  (the first 2.3.3 build, `6e73869`, is superseded), waiting for the owner's signing; his printed-details template is
  live (he works with the source). Pending: the Defender report for the other PCs (they update to 2.3.2 while the repository is public), two Guide screenshots
  ([[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]]).
  In source since 2.3.3 (14-15 November 2026, the owner's list after a run of 1,07,000 sheets with the installed
  2.3.3; version **2.4.0**, not built): a large run starts at once and its result files are written in steps by a
  process of their own; Results reads a per-batch index and opens at a lakh of sheets
  ([[Knowledge/CRATOR/05_Decisions/ADR-056 - Large Runs - Start at Once, Finish in Steps|ADR-056]],
  [[Knowledge/CRATOR/05_Decisions/ADR-060 - Results Index Made Safe Under Load, Failure and Change|ADR-060]]); the
  scans read are moved to Processed_files and Error_files and the sheet count is in the file names
  ([[Knowledge/CRATOR/05_Decisions/ADR-057 - Scans Moved to Processed_files and Error_files, Sheet Count in File Names|ADR-057]],
  SilverZone only); the column order is kept in the template, with ticks, left-out columns and Replace on import
  ([[Knowledge/CRATOR/05_Decisions/ADR-058 - Column Order Kept in the Template, Ticks, Left-out Columns, Safe Saves|ADR-058]]);
  offline handwriting faster on the processor and on the graphics card, checked against the processor (this PC 45.3
  sheets a second with the card, 33.9 without, 22.0 with 2.3.3;
  [[Knowledge/CRATOR/05_Decisions/ADR-059 - Handwriting Read Faster and on the Graphics Card|ADR-059]]); **Do not
  read this value**, and printed values read once only where the processor reads
  ([[Knowledge/CRATOR/05_Decisions/ADR-061 - Printed Values Read Once, a Value Not Read|ADR-061]]); AI's e-mail
  addresses tidied and a doubtful letter settled by the parent's name
  ([[Knowledge/CRATOR/05_Decisions/ADR-062 - E-mail Letter Settled by the Parent's Name, AI E-mails Tidied|ADR-062]]);
  a file replaced while it is read is never taken for missing; Settings' **This computer's graphics card** panel with
  Check now (ADR-059 item 36; on this PC's RTX 4060 about 3 times as fast as the processor on CRATOR's test sheets,
  every value the same). Last tip `922d185` (`779d8ba` plus the speed probe's fix found by the 1-lakh run). The
  owner's four batches against
  2.3.3, the scans-move switch off and on: 0 differences in the record, CSV, Excel (but Run info's three run facts) and
  Access; file names differ by the count only. The 1-lakh run (1,09,080 sheets, 15 November): the first sheet 0.1 min
  after the click, the result files at 65.2 min, the agent at most 374 MB, Results worked throughout (808 actions, no
  failure, all 209 corrections saved); it found the speed probe's fault (72% of the handwriting read on the processor;
  no reading affected), fixed. Stated limit: a correction made at the moment a reading's handwriting is put into a large
  batch's record can wait up to about a minute (saved; ADR-060, Next steps). The fix proven on 40,905 and 59,994
  sheets (about 89% read by the card, every probe right; 1,09,080 sheets at those rates about 44-45 min to the result
  files); MBDL001 identical on all 2,727 sheets; on four processors the card kept (217 s against 267 s). Full suite on
  the last tip 12,765 passed (9 skipped, 2 expected failures), web tests 9 + 136, `tsc` and the Guide check clean.
  Next: the merge into `launch`, then the build and the owner's signing. For the main CRATOR: `Update_this.md` items
  37-45.
- **2.7.0, published on 23 December 2026:** new marking rules
  for Decide ([[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]): a crossed-out answer does not count beside one that is not crossed, a clearly lighter mark does not count
  beside a darker one, a tick's tail is no answer. Releases between 2.4.0 and 2.7.0: [[Current_Progress]] and
  [[Knowledge/CRATOR/08_History/Release Timeline|Release Timeline]].
- **Open incident, 26 December 2026:** the office PC's batch of 2,81,180 sheets stays at "Packing 0/280,918". The
  sheets are read; nothing was sent or paid. State, evidence and next steps: [[Knowledge/CRATOR/06_Challenges/Packing Stalled at 0 on a Very Large Batch|Packing stalled at 0]].
- **Latest: 2.8.1, published on 26 December 2026:** packing a very large Google batch goes on after any stop and needs little memory
  ([[Knowledge/CRATOR/05_Decisions/ADR-074 - Packing Goes On, Little Memory, Says Why It Stops|ADR-074]]); nothing that is read or sent changed.
- **2.8.0, published on 23 December 2026:** a sheet printed on another form is an error, and Process warns before a
  run when the scans do not look like the chosen template ([[Knowledge/CRATOR/05_Decisions/ADR-073 - A Sheet of Another Form Is an Error, a Warning Before the Run|ADR-073]]); Paper Type values that came out blank
  although marked are read ([[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]], "Correction: blocks of few rows").
- The sections below are the product's history up to the copy (product 2.1.0).

## Windows and Mac 2.1.0 (26 October 2026)

- **CRATOR 2.1.0 for Windows is published** (26 October 2026, 00:01 IST) in the public `SiddiumCore/CRATOR-releases` v2.1.0,
  marked latest, from `launch` `2171114`; the website's download links its installer and shows the new tab icon.
  Sizes, hashes and checks: [[Current_Progress]]. Windows 2.0.0 copies install it once with the installer (new
  launcher with the app icon, ADR-037).
- **OMR CRATOR 2.1.0 for macOS is published** (26 October 2026, 02:57 IST) in the same v2.1.0: `CRATOR-2.1.0-mac-arm64.zip`
  (= `CRATOR-macOS-arm64.zip`, 268,893,710 bytes, SHA-256 `08bf647a...d6d51cb49`) from build
  `2.1.0-541c77c-20261025T211119Z`, owner-signed with `rel-2026a`; the re-signed `release.json` lists both platforms.
  The website's Mac card links it (deployed the same morning). Every [[mac_updates]] item through CHG-20261025-03 is
  verified on the Mac and accepted by the owner (26 October 2026). Checks: `macos/Mac_Progress.md` section 9.
- Everything listed as "in source" or "committed" under Windows 2.0.0 below shipped in 2.1.0.

## Windows 2.0.0 (13 October 2026)

- **CRATOR 2.0.0 for Windows is published** (13 October 2026) in the public `SiddiumCore/CRATOR-releases` v2.0.0:
  the installer `CRATOR-Setup-2.0.0-win-x64.exe` (publisher Eleway) and the updater ZIP, from `launch` `17ac478`,
  signed by the owner through `build/nuitka/Publish-CRATOR.ps1`. Sizes and hashes: [[Current_Progress]].
- Contents beyond the October source work: lifetime licence (ADR-029), self-serve demo with name, mobile and e-mail
  (ADR-028, ADR-031), the business details in the legal pages, the second mark setting (ADR-030).
- The website `https://crator.eleway.in` has downloads on (the v2.0.0 installer) and the licence server runs on
  `crator-api.eleway.in` with migrations 0001–0006.
- Open: the installer is not Authenticode-signed (SmartScreen may warn). In source since 16 October 2026, for the
  next Windows release: the new grievance e-mail in the app's legal pages and the 22 Mac corrections of
  `macos/WINDOWS_HANDOFF.md` task 1 (`9aeda0a`, `ff3fbb8`), plus Tab in dialogs with a closed section
  (`71f0b5d`, `e4fc176`); since 17 October the owner-approved Mac findings (F23, F24, F27, F33, F36 and the
  smaller ones; see "macOS 2.0.0" below). Since 24 to 25 October 2026 (`3f7368f`, `ccf3f41`): the fixes from
  the inspection of 24 October ([[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection
  findings]]). The next Windows build uses `-NewLauncher` once, so 2.0.0 users install it with the installer
  ([[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]). Committed on 25 October 2026:
  the marker size hint (P1, [[Knowledge/CRATOR/05_Decisions/ADR-038 - Marker Size Hint per Batch|ADR-038]]; reading
  about 50% faster on the owner's EBSR002 scans, answers identical) and the cheaper folder watch (P4).
- The 2.0 packages carry no Gemini key (ADR-026; the owner's rule since 17 October 2026): customers add their own
  key; an installed copy reads `%APPDATA%\CRATOR\settings\gemini_config.json`, which starts blank.

## macOS 2.0.0 (16 October 2026)

- **OMR CRATOR 2.0.0 for Mac** (Apple silicon, macOS 14+) is built from `launch` `a3ca2e2`, the same source as
  the published Windows 2.0.0: Nuitka payload, native launcher, signed tamper check, encrypted models, hardened
  runtime ([[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]]).
- Verified on the built app: 14 Mac gates (licensing, demo, tamper, speed 10,489 sheets/min vs 7,527 from
  source, identical reading on 1,023 sheets, Quit stops every worker, Keychain, signed update download, UI
  corrections in WebKit and Chromium), 10,695 shared + Mac tests, five UI campaigns, and the owner's 990
  EBSR/RBSR sheets at 99.9 % agreement with 1.1 when each print variant has its template
  ([[macos/Mac_Progress|Mac Progress]]).
- **Published 16 October 2026:** the owner signed it; `CRATOR-2.0.0-mac-arm64.zip` (= `CRATOR-macOS-arm64.zip`,
  SHA-256 `9db8f9a1…9eae9bbe` since 17 October, which replaced the first file because of a Tab regression) is in
  the public v2.0.0 with the re-signed two-platform `release.json`. On the website since 17 October 2026 (`b0cef83`).
- Open: not notarized (users click "Open Anyway" once); a real Gemini key, the native folder chooser,
  Finder actions and folder-access prompts still need one manual check on the Mac.
- Shared-code findings (`macos/FINDINGS.md`, `macos/WINDOWS_HANDOFF.md`): F13, F15 (Mac licence requests) and
  F18–F22 are in the shared source since 16 October 2026 (`9aeda0a`). Owner-approved and in source on 17 October
  2026: F23 (centre look, ADR-034), F24 (wrong marker frames refused or flagged **Alignment unsure**, ADR-035), F27,
  F33, F36 and F2–F6, F8, F10–F12, F14, F16, F17, F25, F26, F28–F32, F34, F35 (UI build `f4e8c82`; Mac checks in
  [[mac_updates]] CHG-20261017-01 to -06). Reading speed old against new within ±1.4% at 18 workers on the owner's
  batches and 0.0% on 5,000 sheets ([[Current_Progress]]). Full suite 11,290 tests, 0 failures.

## Shop: Cashfree checkout and GST invoices (17 October 2026, closed)

- Built and pushed (`d093b81` to `68e597f`), **closed in production**: `SHOP_OPEN`, `CHECKOUT_OPEN` and
  `INVOICES_ON` are false; migration `0007_shop_orders.sql` is not applied to the production D1
  ([[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices|ADR-036]]). It replaces the Launch
  Plan's Razorpay phase.
- Price set by the server: ₹38,000 including GST in India, US$499 outside India; the key is shown on screen and
  e-mailed through Resend; automatic GST invoices stay off until the CA confirms.
- Sandbox test copy live on `siddharthkandwal-work.workers.dev` (`crator-licence-staging`, `crator-site-staging`, own
  D1 and signing key).
- Waiting on the owner: Cashfree USD enablement, Resend account and `eleway.in` DNS, the CA's answers, the lawyer's
  review, then the owner's go for each production switch
  ([[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]]). Marketing starts after the checkout works.

## Generic platform (source: 3 October 2026, owner review rounds 2 and 3 on 4 October 2026)

- Implemented and tested on Windows in source: template library, drawer,
  designer and printing, zone codes and ICR (boxed CNN + offline PP-OCR
  handwriting, Gemini kept), review with zoom-to-field, evaluation with PDF
  analysis, calibration on sample sheets, hybrid runner (measured 3,740
  sheets/min with 8 workers and 4,753 with 20 on the i7-14700K, round 3).
  Map: [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]].
- Owner review round 2 (`624f3e3` source, `4875fa6` UI build): Photoshop-style
  drawer/designer workspace, lock in place, "Use defaults", instant edits,
  Results bulk actions, EBSR drawer vision, zones outside the marker frame.
- Owner review round 3 (`c6863d7` source, `4504a90` UI build): in-app Guide
  ([[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020]]), review
  reasons, handwriting Read/Continue/Retry/Read again with partial results kept
  on Stop, Evaluate output folder, designer marker-area rules.
- Round 3 verification: `tests/` 674 collected (671 passed, 1 Windows symlink
  skip, 2 documented drawer xfails), `src/tests` 16 known legacy failures, `tsc`
  clean, `web/dist` = `docs`. Gates: [[Knowledge/CRATOR/04_Runbooks/Test and Release Gates|Test and Release Gates]].
- Light marks setting (`b758214`, [[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019]]):
  Standard / Sensitive / Very sensitive per template; higher levels only fill
  blanks and flag each one; Standard reads exactly as before. `tests/` 687
  collected (684 passed, 1 skip, 2 xfails).
- Owner review round 4 (`f307b36` source, `2d3be16` UI build, 5 October 2026):
  checked sheets ([[Knowledge/CRATOR/05_Decisions/ADR-021 - Checked Sheets|ADR-021]]),
  packaged self-test and the reportlab barcode bundling fix, ICR review reasons and
  expected values ([[Knowledge/CRATOR/05_Decisions/ADR-022 - Boxed ICR Review Rule|ADR-022]]),
  offline-first handwriting with AI optional
  ([[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]]),
  Process screen performance modes, guide Esc, attribution clean-up. `tests/` 780
  collected (777 passed, 1 skip, 2 xfails).
- **CRATOR's own sheet engine** (`9d48479`, 7 October 2026, source only,
  [[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]]): the
  OMRChecker-derived engine is replaced by `src/engine` with identical results on
  6,886 sheets and 1.7–2.3× the reading speed (400 Olympiad sheets 8,848/min
  and the owner's 1,289 scans 11,546/min with 24 workers). No OMRChecker code or
  files ship, so the MIT notice is gone from the product; `src/tests` and the
  legacy command-line pipeline were removed. Mac checks: [[mac_updates]]
  CHG-20261007-04.
- **Ink only inside the printed ring** (`fbe8aa8` source, `df37942` UI build, 12 October
  2026, [[Knowledge/CRATOR/05_Decisions/ADR-027 - Ink Inside the Printed Ring|ADR-027]]): the
  centre-ink and Light marks looks no longer count the printed outline (drawn templates'
  1.44x boxes reached it: up to 63 of 256 blank questions read on synthetic pink rings, 47
  outline reads at Very sensitive on the owner's 1,289 scans, now 0 and removed); bubble size
  edits in the drawer keep the centre. Checked on other sheet designs the same day; finder
  corrections `c7d87d0`, `8bc047a` (dense grids). Mac checks: [[mac_updates]] CHG-20261012-01.
- **Second mark setting** (`8e7ff4e` source, `627027b` UI build, merged `a769ba7`, 13 October 2026, [[Knowledge/CRATOR/05_Decisions/ADR-030 - Second Mark Setting|ADR-030]]):
  Process screen "How marks are read": Ignore it / Flag if strong (default, unchanged) / Always flag, with
  example images. Owner's 1,289 scans: default identical at all three levels; Ignore resolved 7 double marks,
  all correct, and flags crossed-out fills; Always flags 218 (Standard) / 722 (Very sensitive) real second
  marks. Mac checks: [[mac_updates]] CHG-20261013-03.
- **v1.2.0 Windows candidate** rebuilt and smoke-tested locally on 5 October 2026
  with round 4 (`dist/CRATOR.zip` 310,290,524 bytes, SHA-256 `07EC7360…C898D494`;
  packaged self-tests ok; packaged speed 5,392/min on the owner's 1,289 scans; full
  record in [[Current_Progress]]). Never published: superseded by 2.0.0, and its ZIP was
  deleted in the owner's cleanup on 15 October 2026.
- Mac parity: every [[mac_updates]] item through CHG-20261013-06 was verified on the 2.0.0 Mac app on
  15 October 2026 (item by item in `macos/PARITY.md`) and accepted by the owner on 17 October 2026 (cleared from
  the queue); see "macOS 2.0.0" above.

## Current product baseline

- Published version **2.0.0** on both platforms, in the public `SiddiumCore/CRATOR-releases` v2.0.0: Windows
  installer and ZIP since 13 October 2026, Mac ZIP (and its stable name `CRATOR-macOS-arm64.zip`) since 16 October
  2026, one signed two-platform `release.json`. Exact sizes and hashes: [[Current_Progress]].
- Windows: stable launcher, versioned payloads and an automatic signed updater with verified staged installation
  and rollback ([[Knowledge/CRATOR/03_Architecture/Release Build|Release Build]]).
- macOS: assisted updater, verified download and checking, then the user replaces OMR CRATOR in Applications.
  Automatic bundle replacement is not claimed.
- Licensing is live on `crator-api.eleway.in`; the admin panel `crator-admin.eleway.in` sits behind Cloudflare Access.
- The website `https://crator.eleway.in` offers the Windows installer and the Mac ZIP (since 17 October 2026), with a
  Download page that lights up the visitor's computer and shows the install steps for both. A new Mac version's
  link and SHA-256 are updated by hand in `website/config.json` (the publish script switches only Windows).
- The UI is progress-first: logs are not streamed; the user asks for a bounded 20-line snapshot only for
  troubleshooting. `web/dist` and `docs` are synchronised on `launch`.
- Earlier releases (to v1.1.2, 17 September 2026, both platforms) stay on the private repository's GitHub releases.

## Verification boundary

- Windows tests can validate imports, platform guards, UI production build, API behavior, and Windows packages.
- The Mac 2.0.0 app is arm64-only, needs macOS 14, and is ad-hoc signed with the hardened runtime: Gatekeeper
  asks once ("Open Anyway"); there is no notarization ticket until a Developer ID exists. Disclosed, not passed.
- Windows: live Gemini reading worked in the owner-approved paid tests of 6 and 7 October 2026 (50 hand-labelled
  sheets each; [[Current_Progress]]). Mac: the credential available in September returned `API_KEY_INVALID`, so a
  live reading on a Mac is not claimed until the pending manual check with a real key.
- Mac 2.0 keeps the licence key in the Keychain through `/usr/bin/security` (an Apple tool, so app updates never
  re-ask for it); an AI key saved by an older CRATOR may ask once ("Always Allow") after the app is replaced.
- The Mac 2.0 assisted updater downloaded and verified a newer version from a signed TEST feed (updates gate);
  replacing the app in Applications stays a user step.
- The Windows 2.0.0 installer is not Authenticode-signed, so SmartScreen may warn until a code-signing
  certificate exists. Disclosed, not passed.
- The 17 September Mac queue was accepted and reset. Every [[mac_updates]] item through CHG-20261013-06 was
  verified on the Mac 2.0.0 app on 15 October 2026 and accepted by the owner on 17 October 2026; CHG-20261016-01/02
  are verified on the rebuilt Mac app and await acceptance. Detailed Mac verification remains in
  [[macos/Mac_Progress|Mac Progress]].

## Watch items

- Keep Windows key policy unchanged while supporting Mac Keychain APIs.
- Keep the Mac template-folder route unavailable on Windows.
- Do not publish a shared latest tag until the intended Windows and Mac assets for that tag are present.
- Rebuild and synchronize `web/dist` and `docs` after every UI change.
- Never replace bytes under a published version; a fix is a new version. Adding one platform's files to a published
  version later replaces only its `release.json`/`.sig` ([[Knowledge/CRATOR/04_Runbooks/GitHub Releases and Pages|GitHub Releases and Pages]]).
- Record the known live-Gemini, Developer-ID/notarization, Gatekeeper, Authenticode, Keychain-replacement and
  assisted-update limitations truthfully; do not reopen completed implementation work merely because those
  distribution capabilities are not available.
