---
type: status
status: current
platforms: [shared, windows, macos]
last_verified: 2026-12-23
tags: [crator, status/questions]
---

# Open questions

Facts that could not be verified, and decisions only the owner can make.
When one is answered: record the answer, its date and the owner's words, move the outcome into its
canonical note, and tick it here. Raised on 23 October 2026 during the vault reconciliation unless stated otherwise.

## In-house edition (27 October 2026)

- [ ] **[[Knowledge/CRATOR/01_Current/Next Update - Several Inputs, NAS Destination|Next update: several inputs, a NAS destination]]** (26 December 2026): six questions for the owner, with a suggestion each. Not to be started before the answers.
- [x] **Real batches with Decide.** Done 27 October 2026 ("Go ahead the PC is free"): EBSR002 (1,289), EBSR125 (447)
  and RBSR018 (543) old against new, every changed answer looked at, Decide revised (shadows, stray lines, ticks, rings
  beside fills, codes), `tools/bench_speed.py` reading 11-16% slower; owner's answers recorded in
  [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]] (fill beside a drawn circle: fill only;
  lone dots: count every dot).
- [x] **Owner's own test in the app.** Done: he tested 2.2.0 on MBDL001 (1 November 2026) and gave the lists of
  ADR-041 to ADR-044; his saved templates are on Decide.
- [x] **First build.** 2.2.0, published to `SiddiumCore/CRATOR-SilverZone` on 29 October 2026 ([[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]).
- [ ] **Microsoft Defender flags the launcher (2 November 2026).** Definitions 1.463.73.0 (1 November 2026, 11:29 IST)
  detect the frozen root `CRATOR.exe` (SHA-256 `99f911ac...a49162`, shipped since 2.1.0) as
  `Program:Win32/Contebrew.A!ml`, a machine-learning verdict, not a named threat. On this PC Defender removed the
  2.3.0 build's copy (`dist/nuitka/package-2.3.0/CRATOR.exe`) and blocks reading `build/launcher/frozen/CRATOR.exe`;
  the 2.3.0 app files (`versions/.../CRATOR.exe`, `CRATORRunner.exe`) and the 2.2.0 installer scan clean. Until it is
  cleared, `Publish-CRATOR.ps1` cannot sign 2.3.0 (the launcher is missing) or start the signed copy, the
  launcher the tests compile is blocked too (`tests/test_launcher.py` and the `test_native_launcher_*` tests of
  `tests/test_inspection_fixes.py`; the suite was run without them: `--ignore=tests/test_launcher.py -k "not
  native_launcher"`), and company PCs with current definitions may block the installed
  2.2.0 `CRATOR.exe`. Owner's choice: report it to Microsoft as a false positive
  (https://www.microsoft.com/wdsi/filesubmission, "Software developer"; usually a few days) and then restore the file
  (Windows Security > Protection history > Allow on device, or `CRATOR.exe` from the v2.2.0 ZIP) and update the
  definitions; or a changed launcher (`-NewLauncher`; installed PCs then run the installer once, and a new launcher
  may be flagged as well); or Authenticode code signing (a paid certificate), the lasting fix. Nothing was allowed or
  restored by Claude. **The owner allowed it on this PC on 2 November 2026** (Windows Security); both copies are back
  with the pinned SHA-256. Other PCs still need the Microsoft report (or the same allowance on each).
- [x] **Sign and publish 2.3.0.** Done 2 November 2026: the owner signed build `2.3.0-b82c1de-20261101T201630Z` with
  `build\nuitka\Publish-CRATOR.ps1` and published v2.3.0 at 12:10 IST
  ([[Knowledge/CRATOR/08_History/Release Timeline|Release Timeline]]).
- [x] **Sign and publish 2.3.1.** Owner, 2 November 2026: "I signed and uploaded the build but we might have to build
  again", then "Yes, build 2.3.1 after checks". 2.3.1 is 2.3.0 plus one marker search per sheet (ADR-041, ported from
  the main CRATOR the same day: batches read with a template that does not fit them are fast again). Done 2 November
  2026: build `2.3.1-6c39330-20261102T073518Z` signed by the owner and published at 13:29 IST
  ([[Knowledge/CRATOR/08_History/Release Timeline|Release Timeline]]).
- [ ] **Guide screenshots.** `process-reading` and `drawer-light-marks` were taken again on 22 December 2026 with the
  synthetic demo (Decide the default, ADR-045's wording, the eight Second mark examples of ADR-072). Still to retake: the
  Results screenshots miss the **Save readings** icon (ADR-045).
  Since 8 November 2026 (ADR-049) `drawer-zone-panel`'s Kind of text help says "mobile number" (was "phone number").
- [ ] **Guide links land past their heading when Windows is scaled to 150 %** (found 23 December 2026 while 2.8.0 was checked, in 2.7.0
  too): a link to a section further down a chapter scrolls some hundred pixels too far, so the heading lies above the window
  (`process-scans-after` 176 to 365 pixels, `process-counts` about 430; headless Edge). At 100 % the links are right. Left for a later update
  (task master, 23 December 2026).
- [x] **Ask AI for every value of a sheet already sent?** (ADR-050 decision 4): owner, 8 November 2026: "get all its
  values from AI". Built; its real run on 1,000 MBDL001 sheets: 56 to 41 silent errors, ₹36.6 to ₹41.8.
- [x] **Flag a value when the two readers disagree?** (ADR-050 finding 6): owner, 9 November 2026: for mobile numbers
  only ("we make that option for mobile numbers"), AI's number in the cell. Built (ADR-051 decision 5, `hw_disagree`):
  in the real 1,000-sheet batch it fired 14 times, 8 of them where AI was wrong.
- [x] **Paper Type: a filled bubble taken for clean print** (found 23 December 2026, in 2.7.0 and 2.6.3): fixed in 2.8.0. In
  blocks of fewer than five rows the lightest bubble is the clean level, checked against the questions' clean bubbles. 69 Paper
  Type values on 54 of 23,651 sheets change, no other value
  ([[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]], "Correction: blocks of few rows").
- [ ] **Owner's tier at Google** (ADR-051): on Tier 1 at most 10 million tokens wait in batches at once (about 6,500
  sheets); more waits in CRATOR ("Google's queue is full") and goes when there is room. A higher tier would let more
  batches wait at Google at once; nothing to change in CRATOR.
- [ ] **Upload volume** (ADR-051): about 50 KB a sheet, 75 GB for 15 lakh; at the owner's line (about 1.2 MB/s with four
  uploads at once, 400 KB/s during a backup) about 17 hours in all. Smaller pictures would cut it but change what AI sees: only with a test of
  their accuracy first.
- [ ] **"Crossed out" on printed values** (ADR-050 finding 8): printed capitals E, F, L and bold printed names are
  flagged "crossed out" (MBDL001: Section 184, Participant name 173; 42 sheets go to AI for that alone). The strike
  test was tuned on the owner's 43-batch set; a change needs its own validation.
- [x] **Sign and publish 2.3.2.** Owner, 9 November 2026: "Yes do all, build the zip and exe and upload to the
  repository so that I can download in the office PC". 2.3.2 (ADR-044 amendment, ADR-045 to ADR-051) was pushed
  (`bfb76a3`), compiled as `2.3.2-bfb76a3-20261109T142308Z` and checked the same day. Done 9 November 2026: signed by
  the owner and published at 20:53 IST ([[Knowledge/CRATOR/08_History/Release Timeline|Release Timeline]]). His template `mbdl0012332` has the contact box of ADR-049: process it with
  2.3.2, not 2.3.1, which does not know value boxes.
  Owner: "Then i will test the program. Tell you if there is something to fix then we will build and push it". After
  his first test (the evening round, ADR-046) his MBDL template is back at 8 (with his "yes"), Light marks Sensitive
  and Paper_Type unflagged, as he set them. To decide after testing: the standard reading now flags every visible
  faint mark (MBDL001: 1,619 of 2,727 sheets; he asked "i wanna identify all the problems").
- [ ] **ERP and the paper type** (4 November 2026): tell the ERP developers that the result files now hold one
  answer per cell (the intelligent one by default) and that Status follows it; they should take the paper type from
  the barcode column (MBDL001: barcode read on 2,706 of 2,727 sheets; the bubbles blank on 321, `*B` on 3).

## Unverified facts (notes left unchanged until confirmed)

- [ ] **Production shop secrets.** The git-ignored names-only inventory `licensing/worker/secret-names.production.json`
  (17 October 2026, 09:32 IST) lists `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY` and `RESEND_API_KEY` for production,
  while the Claude Code memory of 12:15 IST the same day says the production keys are still pending. Not checked live,
  because that needs the owner's Cloudflare login. Check: `npx wrangler secret list --env production` (names only).
- [ ] **Staging shop tables.** `licensing/worker/README.md` says the staging shop tables must be reset before the
  revised single `0007` is applied there. Whether that was done is not recorded.
- [ ] **Sheet service token.** Where the owner keeps the Cloudflare Access service-token secret outside the Apps
  Script properties is not recorded in the repository (the Atlas brief of 23 October 2026 says Apple Passwords).
- [ ] **Batch names.** What the letters in the owner's batch names mean (E and R in EBSR, RBSR; JR and SR) is not
  explained anywhere.
- [ ] **Benchmark set.** Which folder the "5,000 benchmark sheets" row of the 17 October speed table in
  [[Current_Progress]] used (possibly the synthetic batch named in `website/SPEED.md`).

## Owner decisions

- [ ] **Next release.** Version number (2.0.1 or another), scope freeze and date. In source since 2.0.0: the F-fixes,
  the Tab fixes and the new grievance e-mail ([[Knowledge/CRATOR/01_Current/Status Dashboard|Status Dashboard]]), and
  the inspection fixes of 24 to 25 October 2026 (`3f7368f`, `ccf3f41`). It needs a Mac build of the
  same version, and its Windows build uses `-NewLauncher` once
  ([[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]): 2.0.0 users install it with the
  installer once.
- [ ] **Inspection items waiting for the owner** (raised 24 to 25 October 2026; options in
  [[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection findings]]): E5 keeping work on Stop
  and resuming after a crash; D4 regenerating the preset images; U8 the launcher hash in `release.json`; U11 a message when port 5757 is
  taken; Lc5 the licence state file's fingerprint tolerance; the Worker and website deploys Lc1 (server half), Lc8,
  Lc9, Lc10.
- [ ] **Mac acceptance.** CHG-20261016-01/02 are verified on the Mac and await the owner's acceptance ([[mac_updates]]).
- [ ] **Shop go-live items.** Cashfree USD enablement, Resend account and DNS, the CA's answers and the lawyer's
  review ([[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]]).
- [ ] **Domain renewal.** `eleway.in` expires on 23 January 2027 (registry RDAP, checked 23 October 2026). Is
  auto-renew on at GoDaddy?
- [ ] **Ideas waiting for a decision** ([[Current_Progress]]): the local AI assistant (Guide search plus a small local
  model); learning boxed ICR from reviewers' corrections; AI plus offline agreement as a safe combination (not
  measured); retraining the readers on full-resolution scans (deferred).
- [ ] **Later purchases and registrations** (Launch Plan and [[Current_Progress]]): a code-signing certificate, an
  Apple Developer account with notarization, Udyam, trademark and copyright registration.

## Gaps only the owner can fill

- [ ] **Accounts and recovery.** Who owns, and how to recover, each account: GitHub `SiddiumCore`, Cloudflare, GoDaddy,
  the Google account and its Cloud OAuth client, Cashfree, Resend. Record locations and recovery routes only, never
  passwords or codes.
- [ ] **Customers and sales.** The customer and lead list, how demo contact details are followed up, the support
  process, the marketing plan for after the checkout opens, and who already uses earlier versions (for example the
  client PC where the designer once failed).
- [ ] **Backups.** The git-ignored local files and the sibling `CRATOR_Film` and `CRATOR_Tutorial` folders are not on
  GitHub ([[Knowledge/CRATOR/07_Reference/Workspace and Local Files|Workspace and Local Files]]). Where are they
  backed up?
- [ ] **Tutorial.** The tutorial video shows v1.2.0; a 2.0 tutorial needs a fresh recording. When?

## Suggested repository changes (need a code session and the owner's approval)

- [ ] A lock or `requirements-test.txt` for the `omr` test extras (`jsonschema`, `playwright`, `scikit-image`,
  `scipy`, `pytest-asyncio`, `pytest-mock`), so a new PC gets the same test environment
  ([[Knowledge/CRATOR/04_Runbooks/Recreate CRATOR from Scratch|Recreate CRATOR from Scratch]]).
- [ ] A short root `AGENTS.md` that points any agent to [[Current_Progress]] and the Owner Rules note (there is no
  `CLAUDE.md` or `AGENTS.md` in the repository).
- [ ] Rebuild the lost reading-validation scripts inside the repository, and copy in the Codex rules file (on
  24 October 2026 still only in a temporary Claude Code scratchpad), so they cannot be lost.
