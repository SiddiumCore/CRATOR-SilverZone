# CRATOR macOS parity queue

Status (26 October 2026): **every item below, CHG-20261016-01 to CHG-20261025-03, is verified on the Mac** in the
published Mac 2.1.0 (26 October 2026, 02:57 IST, build `2.1.0-541c77c-20261025T211119Z`), item by item in
`macos/PARITY.md`, full record in `macos/Mac_Progress.md`. The owner accepted the Mac verification of every item
through CHG-20261013-06 on 17 October 2026; those items were cleared from this file then.

This file records shared or Windows-side changes that still need replication
and verification on a real Apple-silicon Mac. Items stay until the owner accepts
the actual-Mac verification; then fold the lasting lesson into the knowledge
vault, update `macos/Mac_Progress.md`, and reset the item.

Never copy the Windows root `gemini_config.json` into a Mac bundle. The Mac seed
must remain exactly `{"gemini_api_key": ""}`, and credentials must use
environment variables or the macOS login Keychain.

Overview of the October work: [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]].
Almost everything is shared Python/TypeScript; the Mac work is packaging,
process handling and verification.

## Sync point and how to bring the source to the Mac

- Mac baseline: `launch` `541c77c` (the shared source of `25d2a5a` plus the Mac commits `6970acc` and `541c77c`), the
  source of the Mac 2.1.0 files in the public v2.1.0 (published 26 October 2026, 02:57 IST, build
  `2.1.0-541c77c-20261025T211119Z`; `macos/Mac_Progress.md` section 9). Previous baseline: `a3ca2e2` (Mac 2.0.0).
- Sync (since 16 October 2026): both computers work in `OMR_launch`, a complete git repository with the private
  remote `https://github.com/SiddiumCore/OMR`; pull before work, push after
  ([[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]]). Never copy the working folder
  between the computers: it carries git-ignored local files such as the root `gemini_config.json`
  ([[Knowledge/CRATOR/07_Reference/Workspace and Local Files|Workspace and Local Files]]).
- Version: 2.1.0 is published for both platforms in one GitHub release v2.1.0 (Windows 26 October 2026, 00:01 IST;
  Mac 26 October 2026, 02:57 IST). New items are for the next release; a Windows release that changes shared code
  needs a Mac build of the same version before both are announced.
- On the Mac after pulling Windows changes: `macos/README.md`, "Updating the Mac app after Windows changes"; then
  record the completion evidence per item.
- Windows changes after `541c77c` without Mac impact (no item needed): the website's Mac download values (2.1.0) and
  the release records, 26 October 2026. (After `a3ca2e2`: `b4570f5`, `562a241`, the merges `c87ddbc` and `9e98997`.)

## CHG-20261016-01 — The 22 Mac text corrections are in the shared source

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified again").
- Source commits: `9aeda0a` (source), `ff3fbb8` (UI build) on `launch`, 16 October 2026.
- Windows/shared change: every `new` text of `macos/release/mac_text_patches.json` applied exactly (FINDINGS F13,
  F15, F18–F22): Mac licence requests send the macOS version and build; OMR CRATOR / macOS 14 wording; collapsed
  sidebar footer stacked and nav labels hidden visually only; dialogs and the lightbox move focus on Tab; the Mac
  key panel's environment-variable text; Evaluate writes no workbook when Excel is unticked.
- Behavioral contract: Windows behaves as before except the real fixes (F18, F19, F22; F20 now moves every Tab
  itself in all browsers).
- Shared files changed: `agent/{api_eval,updater}.py`, `src/licensing/client.py`, `web/src/{App.tsx,
  components/{ImageLightbox,Updater}.tsx, pages/SettingsPage.tsx, styles/layout.css, ui/index.tsx}`, Guide chapters
  01 and 12; tests `tests/test_licence_os_info.py` and one in `tests/test_eval_round3.py`.
- Mac files likely affected: none (the staged copy is no longer corrected).
- Mac commands and tests: `python -m pytest -q tests/test_licence_os_info.py tests/test_eval_round3.py`; the Mac
  release build's `ui` gate.
- Completion evidence: Mac build `ec168ca` (17 October): all 22 entries reported "already in the shared source"; 14 of
  14 gates incl. `ui` (WebKit + Chromium), samples identical on 1,023 sheets; full suite 10,698 passed (one Mac test
  updated in `3c498ec`). Production `a3ca2e2` published in v2.0.0. The JSON was emptied on 17 October because
  `179a4d8` reworked the F20 text (two entries no longer fitted).
  Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): `mac_text_patches.json` empty, the build applies 0 corrections;
  `ui` gate in WebKit and Chromium: AI key panel names the environment key, 7 named sidebar buttons, Expand works at
  its centre, Tab and Shift+Tab stay in dialogs (also a dialog on top) and in the lightbox, Evaluate with no file
  ticked writes no workbook (a request without `formats` still writes Excel).

## CHG-20261016-02 — Tab no longer stops at a closed section of a dialog

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified (code replaced by
  CHG-20261017-03)"). The code is replaced by the defensive Tab of CHG-20261017-03, verified with it in Mac 2.1.0.
- Source commits: `71f0b5d` (source), `e4fc176` (UI build) on `launch`, 16 October 2026.
- Windows/shared change: with the F20 focus handling, Chromium browsers stopped Tab in a dialog at a closed
  `<details>` (its fields report a layout box but cannot take focus). The content of a closed `<details>` in a dialog
  became `display: none` (`web/src/styles/components.css`) and the dialog summaries got `tabIndex={0}` (`Licence.tsx`,
  `OpenSourceLicences.tsx`).
- Behavioral contract: Tab and Shift+Tab visit every control of a dialog, including section toggles; Enter on a
  toggle opens it and the next Tab enters its first field.
- Completion evidence: reproduced on the published Mac build in WebKit **and** Chromium (Tab stuck 34 of 40 at E-mail;
  Open-source licences on every press). Fixed build `ec168ca`: Tab never stands still in either dialog, Enter opens the
  GST section and a licence component and the next Tab enters them (new checks in the `ui` gate, which fail on the old
  build). Mac files of v2.0.0 replaced with `a3ca2e2` on 17 October.
  Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): `ui` gate, both engines: Tab never stands still in "Start using
  CRATOR" or Open-source licences; Enter opens the GST section and a licence component and the next Tab enters them.

## CHG-20261017-01 — Mac findings adopted in the shared code: F4, F5, F6, F8, F10–F12, F14, F16, F17, F28

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified").
- Source commits: `00e7af8` (F4, F5, F6, F8, F10, F11), `8cc2fe6` (F12), `4b13caf` (F16, F17), `e285893` (F14, F28)
  on `launch`, 16–17 October 2026.
- Windows/shared change:
  - F4: the Mac update message says "open the ZIP" (`agent/updater.py`).
  - F5: `CRATOR_RESOURCE_ROOT` is honoured only by source runs; a packaged app reads its own signed payload
    (`src/runtime_paths.py`). The packaged-paths test now runs on win32 and darwin.
  - F6: the tamper check counts unlisted `.so` and `.dylib` files as injected code (`src/licensing/integrity.py`
    `CODE_SUFFIXES`).
  - F8: the notices tool reads package metadata as text (`tools/notices/build_notices.py`).
  - F10: `tests/conftest.py` loads `macos.tests.mac_guard` (`pytest_plugins`), so a plain `pytest` on a Mac isolates
    the Keychain, Finder, the folder chooser and the browser; nothing changes on Windows.
  - F11: the 11 shared tests of mac_guard's `WINDOWS_ONLY` list carry `skipif(sys.platform == "darwin")` with the same
    reasons; the 12th (packaged paths) holds on a Mac because of F5.
  - F12: the Windows release build replaces each staged constant's whole statement (AST) and stops when Nuitka drops
    a CRATOR module (`tools/nuitka/release_build.py`; Windows tool, the Mac builder already did this).
  - F16, F17: the agent's logging keeps the loggers made at import (uvicorn, `crator`), and with
    `CRATOR_NO_BROWSER=1` logs "UI available at … (browser not opened: CRATOR_NO_BROWSER=1)" (`agent/run_server.py`).
  - F14, F28: Guide ids `licence-have-key` and `licence-internet`; Guide 04 says when answers-only rows are sets.
- Mac files likely affected: `macos/tests/mac_guard.py`: empty `WINDOWS_ONLY` (the skips now live on the tests) and
  check that the packaged-paths test passes on the Mac. Nothing else expected.
- Mac commands and tests: `python -m pytest -q tests/test_integrity.py tests/test_local_data_paths.py
  tests/test_notices.py tests/test_nuitka_build.py tests/test_runtime_paths.py tests/test_update_attacks.py
  tests/test_update_hardening.py tests/test_run_server.py`; the whole `pytest -q tests macos/tests` with
  `WINDOWS_ONLY` empty; on the built app: the tamper gate passes, and a stray `.dylib` copied into the payload is
  refused; `CRATOR.log` gets uvicorn's start line and `crator` engine warnings once each.
- Expected results: as on Windows (247 tests of these files pass, none skipped).
- Risks and rollback: F6 would refuse a Mac payload whose inventory misses a shipped `.so`/`.dylib`; the Mac
  inventory lists the whole payload (Java runtime included), so the built-app tamper gate is the check.
- Completion evidence: Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): `WINDOWS_ONLY` emptied (`6970acc`); full
  suite incl. the packaged-paths test on darwin (F5) passes; F6 on the built app: a stray `.dylib` or `.so` in the
  payload makes 2.1.0 `tampered` / read-only (control: 2.0.0 stays `ok`); F16/F17: the agent log has uvicorn's
  "Started server process" and "UI available at … (browser not opened: CRATOR_NO_BROWSER=1)"; F14: Guide check 0
  problems; F4: Mac update message "open the ZIP" (source; `updates` gate passes); F12 is a Windows tool. Not checked
  separately: a `crator` engine warning line in `CRATOR.log`.

## CHG-20261017-02 — Mac licensing: a stable disk part (F2) and the key off the command line (F3)

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified").
- Source commits: `bb23d25` on `launch`, 17 October 2026.
- Windows/shared change: the Mac fingerprint's disk part reads `diskutil info /System/Volumes/Data` (stable) instead
  of `/` (the sealed system snapshot, whose Volume UUID changes with macOS updates and so dropped the signed local
  state: accepted Terms, pending seals, renewal back-off). `/` is read once more and reported as the previous disk
  part; `LicenceStore.load_state(fp, issued, previous=())` accepts a state signed with a previous fingerprint, and the
  manager's first write re-signs it. Licence matching (2 of 3 Mac parts) is unchanged; the server takes the new disk
  value at the next online renewal. F3: `protect_key` sends the `add-generic-password` command to `security -i` on
  standard input and reads the item back (`find-generic-password`, key not in argv); a mismatch raises.
- Shared files changed: `src/licensing/{fingerprint,manager,store}.py`, `tests/test_licence_primitives.py`.
- Mac files likely affected: `macos/tests/fake_bin/security` (the test stand-in) must accept `-i` and read its
  commands from standard input.
- Mac commands and tests: `python -m pytest -q tests/test_licence_primitives.py tests/test_licence_manager.py`
  (licence suites: 260 passed on Windows); on a real Mac with 2.0.0 activated: install the new build, start it: Terms
  are not asked again, a pending seal is kept, the state file is re-signed; `ps -ef | grep security` during
  activation never shows the key; the Keychain item reads back; a different Mac never opens the state.
- Expected results: as above; Windows unchanged.
- Risks and rollback: a Mac whose state was signed with neither the current nor the previous fingerprint asks for the
  Terms again (as before); restore the previous app.
- Completion evidence: Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): Stand-in reads `security -i` (`6970acc`).
  On this Mac `/` is an update snapshot and the Data volume has its own UUID. Activated with the 2.0.0 TEST app, then
  2.1.0 on the same data: licensed, Terms not asked again, state re-signed with the Data-volume fingerprint, Terms and
  clock kept, still licensed on a second start. Every `security` call logged by argv: 2.1.0 stores with `-i` only and
  reads back, the key on no command line (2.0.0 control: on its command line once). `keychain` gate: Apple's real
  `security -i` stored exactly one item in the login Keychain, read back after a restart, removed (CRATOR items 2
  before, 2 after). Not run: a pending demo seal across the upgrade (needs an offline demo); "a different Mac never
  opens the state" (one Mac; shared test passes).

## CHG-20261017-03 — Defensive Tab, editor/Results/Evaluate/print fixes (F25–F35)

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified (automated)").
- Source commits: `179a4d8` (Tab), `b8526cb` (F25, F26, F29, F30, F31, F34, F35), `7bfffdd` (F27), `2f1786e` (F33),
  `322af6e` (F32) on `launch`, 16–17 October 2026; UI build with the records of 17 October.
- Windows/shared change:
  - Tab (owner's request after the Safari/Chromium stop): `web/src/ui/index.tsx` `tabTargets(root)` (no fields of a
    closed `<details>`) and `moveFocus(items, backwards)` (if `focus()` did not land, tries the next control), used by
    `Dialog` and `ImageLightbox`. The `components.css` rule of `71f0b5d` is removed; the summaries keep `tabIndex={0}`.
  - F25: Ctrl/⌘+S right after typing saves the new text (Drawer blurs the box first; Designer reads the description from
    a ref). F26: "1 sheet" on the Process panel. F29: grading inputs show the stored value (`DecimalInput normalize`).
    F30: with a drawing tool active a drag never resizes the selection (Select tool only). F31: the Drawer's Read code
    sends the zone's Barcode type. F34: bulk Set value starts on the field the editor shows. F35: an invalid answer
    stays pending on Next field and leaving says "<field> was not saved".
  - F27: Question Analysis uses the default set when it has answers, else the first set with answers
    (`src/scoring/engine.py`). F33: bulk Undo restores a cell only while it still holds the bulk write
    (`src/generic/runstore.py`, `agent/api.py`). F32: one duplicate-barcode warning per repeated value with all its rows,
    at most ten, then "more values appear more than once" (`src/design/print_jobs.py`).
- Mac files likely affected: the `ui` gate's Tab checks of CHG-20261016-02 must pass with the new code (WebKit and
  Chromium) without the removed CSS rule.
- Mac commands and tests: `python -m pytest -q tests/test_drawer_units.py tests/test_scoring_oracle.py
  tests/test_scoring_regressions.py tests/test_results_bulk.py tests/test_design_print.py`; `cd web && npm ci &&
  npm test && npm run build`; the `ui` gate; in Safari and Chrome Tab and Shift+Tab (and Option-Tab in Safari) through
  "Start using CRATOR" with its GST section, Settings → Open-source licences and the Guide lightbox; ⌘+S in both editors
  right after typing.
- Expected results: as on Windows (headless Chromium: 30 of 30 Tab checks, F25/F29/F30/F34/F35 checks all pass).
- Completion evidence: Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): `ui` gate passes in WebKit and Chromium
  without the removed CSS rule; the named Python test files pass in the full suite; `npm test` in `web/` 21 of 21. Not
  done by hand: Option-Tab in Safari, ⌘+S right after typing in both editors.

## CHG-20261017-04 — The runner uses every worker when the budget does not divide evenly (F36)

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified").
- Source commits: `b50323e` on `launch`, 16 October 2026.
- Windows/shared change: `plan_parallelism` returns the total threads; `thread_shares` spreads them over the same
  processes, the first ones one more (9 → 3+2+2+2; 27 → three of 3 and nine of 2); each spawned worker takes the next
  share from a shared counter (`_worker_init(..., slot)`). `run.json` `workers` adds `threads`; `threadsPerProcess` is
  the smallest share. The Process panel says "(9 workers in 4 processes)" when uneven; Guide 02.
- Shared files changed: `src/generic/runner.py`, `tools/bench_speed.py`, `web/src/api/{agent,platform}.ts`,
  `web/src/pages/ProcessPage.tsx`, Guide 02, `tests/test_parallelism.py`, `tests/test_template_documents.py`.
- Mac files likely affected: none (spawn pools as before; `multiprocessing.Value` works in the frozen app like the
  pool itself).
- Mac commands and tests: `python -m pytest -q tests/test_parallelism.py tests/test_template_documents.py`; on the
  built app an odd worker budget (for example 9 on a 12-core Mac): `run.json` shows `threads` 9, the results equal a
  1-worker run, Stop leaves no worker; speed not below `a3ca2e2` on the 1,023 Mac sample sheets.
- Expected results: as on Windows. Windows speed (i7-14700K, 20 cores, Maximum 27 instead of 24 threads): no gain on
  long batches (5,000 sheets 7,285/min both ways), short batches of 400–550 sheets swing about ±3% either way
  (RBSR018 −2.8%, EBJR002 +2.9%); report the Mac's numbers per batch the same way.
- Completion evidence: Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): This Mac's maximum is 9 workers. Built
  2.1.0 runner with 9 on 1,200 olympiad sheets: 4 processes, `threads` 9 (2.0.0 control: 4 × 2 = 8), 8,255 sheets/min;
  every sheet identical to a 1-worker run. Not run: Stop during a 9-worker batch (the `lifecycle` gate stops a
  6-worker batch: 0 processes left).

## CHG-20261017-05 — A filled one- or two-bubble question is read from its centre, and flagged (F23)

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified").
- Source commits: `d910ae6` (source), ADR-034 `562a241`, on `launch`, 17 October 2026; UI build with the records.
- Windows/shared change: after every existing look, a question with one or two bubbles that is still blank but has
  one bubble whose centre (inside the printed ring, or a 17 % ellipse) is at least 95 % dark is read as that bubble and
  flagged `centre_mark` ("Read from the bubble's centre", Results filter "Read from centre"). Stats gain a sixth value.
  Decision: [[Knowledge/CRATOR/05_Decisions/ADR-034 - Centre Look for One- and Two-bubble Questions|ADR-034]].
- Shared files changed: `src/engine/{marks,sheet}.py`, `src/generic/{assemble,runner}.py`,
  `web/src/{pages/ResultsPage.tsx,components/SheetViewer.tsx}`, Guide 03 and 13, `tests/test_centre_marks.py`,
  `tests/test_second_mark.py`, `tests/test_sheet_engine.py`.
- Mac files likely affected: none (shared Python and web).
- Mac commands and tests: `python -m pytest -q tests/test_centre_marks.py tests/test_second_mark.py
  tests/test_sheet_engine.py tests/test_light_marks.py tests/test_ring_inside.py`; the 1,023 Mac sample sheets read
  identically to `a3ca2e2` except new `centre_mark` reads, each listed by file; the owner's 990 EBSR/RBSR sheets as in
  the Windows record (ADR-034).
- Expected results: as on Windows; reading CPU within the owner's 2 % (Windows: at most +0.7 % of a sheet's reading).
- Completion evidence: Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): 2.0.0 against 2.1.0 on the 1,023 Mac
  sample sheets (33 repository sheets, the owner's 990 with the bullseye template drawn in the 2.0.0 campaign):
  identical except `EBSR1250466` (crossed stream fills) and `RBSR0180511` (solid Absent, read blank with status OK in
  2.0.0), now read and flagged `centre_mark`.

## CHG-20261017-06 — A sheet lined up by wrong corner marks is refused, or flagged when unsure (F24)

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified").
- Source commits: `ea7a549` (source) on `launch`, 17 October 2026; UI build with the records. Decision:
  [[Knowledge/CRATOR/05_Decisions/ADR-035 - Wrong Marker Frames Refused or Flagged|ADR-035]].
- Windows/shared change: after the marker-crop validity check, `src/generic/frame_check.py` measures the four marker
  centres in scan pixels (`Straightened.marker_centres_original`, new). Within 5° of square and |log edge ratio|
  0.08: read as before, nothing else runs. Otherwise the straightened page is compared with the template's
  `reference.jpg` (printed ink within 1 px at 384 × 384): below 0.38 refused (Error, *Alignment markers not found: the
  marks found in the corners do not line up the sheet with its template*), below 0.59 flagged `frame_check`
  (**Alignment unsure**, answers kept), no usable picture flagged. The handwriting reader's own straightening refuses
  the same sheets. Results chip **Alignment unsure** after Errors; Guide 03, 12, 13.
- Shared files changed: `src/engine/sheet.py`, `src/generic/{frame_check,runner,handwriting,assemble}.py`,
  `web/src/pages/ResultsPage.tsx`, Guide 03, 12 and 13, `tests/test_frame_check.py`.
- Mac files likely affected: none (pure Python and web; the picture is read with OpenCV like every scan).
  `macos/release/build_release_mac.py` takes `src.generic` whole (`--include-package`), so the new module ships; the
  bundle's self-test and a refused sample confirm it.
- Mac commands and tests: `python -m pytest -q tests/test_frame_check.py tests/test_sheet_engine.py
  tests/test_centre_marks.py`; the 1,023 Mac sample sheets read identically to `a3ca2e2` except refusals or
  `frame_check` flags on unusual frames, each listed by file; on the owner's EBSR/RBSR sheets on the Mac, the same 8
  RBSR018 refusals as on Windows (`RBSR0180174`, `0190`, `0191`, `0900`, `0901`, `0903`, `0920`, `0921`).
- Expected results: as on Windows (2,995 sheets compared: only the 23 expected refusals, 8 expected flags and the
  phone photo's flag; 0 correct frames refused in every measurement); reading CPU +0.10 % to +0.25 %.
- Risks and rollback: a correct photo of a template without `reference.jpg` taken at a steep angle is flagged for
  checking (never refused); revert the commit to read every frame as before.
- Completion evidence: Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): All 9 wrongly aligned RBSR018 sheets of
  FINDINGS F24 are refused (`RBSR0180166`, `0174`, `0190`, `0191`, `0900`, `0901`, `0903`, `0920`, `0921`): 10° to 23°
  off square, page scores 0.107 to 0.318 (refused below 0.38). Windows names 8 of them: it measured with its own
  template; with this template `0166` is a wrong frame (23.2°, 0.211). No other sheet changed; 30 markerless sheets
  and `EBSR1250463` stay "markers not found" as in 2.0.0.

## CHG-20261025-01: Inspection fixes of 24 to 25 October 2026 (shared code, UI and Guide)

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified (shared tests,
  gates)").
- Source commits: `3f7368f` (source, tests, notes) and `ccf3f41` (UI build), pushed to `launch` on 25 October 2026.
- Windows/shared change: the fixes in
  [[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection findings]]. Shared: reading box sums on
  very large pages (E1), a worker-pool failure keeps the sheets read (E5 part), the end-of-run record swap retries up
  to 30 s (E3), a result file open elsewhere keeps its old contents with a warning and the run ends done (E4);
  Evaluate Multiple marks and Invalid counts (S1), stop during checked sheets (S3), the last grading message (S4), the
  band chart colour (S6); demo scans returned on a refused start (A2) and when the PC clock is ahead (Lc2), the
  integrity banner waits for its retries (Lc4); slow template, key-import and print calls off the event loop (A1, D2),
  the lazy page plan (D3), serial warnings (D1), the marker reach warning (D5), the preview copy number (D7), the "- "
  bullet indent (D8), logos in the fallback thumbnail (D9), the kept created date (D10), print-check row numbers as in
  the file (D11); the recent-results registry (U12); loopback health checks without the proxy (U1, used by the
  single-instance check on both platforms); "up to date" before "stale" (U7); the web UI fixes W1 to W6; Guide
  chapters 01, 02, 04, 07, 08, 12 and 14.
- Behavioral contract: as written in the findings note. Speed unchanged on Windows (-0.54% to +0.63%, answers
  identical on 1,689 sheets).
- Shared files changed: `agent/{api,api_design,api_eval,app,registry,run_server,updater}.py`,
  `src/engine/marks.py`, `src/generic/{export,library,run_folders,runner,thumbnails}.py`,
  `src/design/{layout,model,print_jobs,render}.py`, `src/licensing/{integrity,manager,messages}.py`,
  `src/scoring/{excel_results,pipeline,report_pdf}.py`, `web/src/{api/evaluate.ts,api/platform.ts,
  components/TestDialog.tsx,designer/PrintPage.tsx,evaluate/ResultsTab.tsx,pages/{EvaluatePage,ProcessPage,
  ResultsPage,ToolsPage}.tsx,ui/index.tsx}`, the Guide chapters above; tests `tests/test_inspection_fixes.py`,
  `tests/test_run_server.py`, `tests/test_versioned_updater.py`.
- Windows-only files changed: `agent/{update_files,update_processes,versioned_update}.py` (U2, U3, U6, U9),
  `build/launcher/crator_launcher.c` (U2, U4), `build/installer/crator.iss` (U2), `tools/nuitka/release_build.py`,
  `build/nuitka/build_release.ps1`, `build/launcher/launcher.lock.json`, `.gitignore` (U5,
  [[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]).
- Mac files likely affected: none expected. Check that the Mac native launcher has no equivalent of U2 (a deleted
  previous folder) or U4 (giving up on a held lock), and whether `macos/` release scripts have a launcher-hash pin
  like U5.
- Exact symbols/logic to merge: none (shared code reaches the Mac by `git pull`).
- Platform guards required: the Windows-only tests skip off Windows (E3 open-file rename, E4 Excel lock, native
  launcher tests).
- UI/docs/release impact: the next Mac build carries the UI and Guide changes; the Guide's launcher message (U4) is in
  the Windows paragraph.
- Mac commands and tests: `python -m pytest -q tests/test_inspection_fixes.py tests/test_run_server.py
  tests/test_versioned_updater.py`, then the full suite; the Mac `ui` gate; sample sheets read identically to
  `a3ca2e2` (E1 changes nothing below 8.4 million pixels).
- Expected results: as on Windows; on macOS a file open in another program does not block replacing it, so E4's
  warning should not appear there.
- Risks and rollback: each fix is a separate hunk named after its finding id; revert that hunk.
- Completion evidence: Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): `tests/test_inspection_fixes.py`,
  `test_run_server.py`, `test_versioned_updater.py` pass in the full suite (Windows-only cases skipped); `ui` gate
  passes; sample sheets identical (E1). The Mac launcher has no version folders or update lock (no U2/U4 equivalent)
  and the Mac build pins no launcher hash (a Mac update replaces the whole app; no U5). Not tested: E4's warning (a
  file open elsewhere does not block replacing it on macOS).

## CHG-20261025-02: Each batch tries its own marker size first (P1) and a cheaper folder watch (P4)

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Verified").
- Source commits: `8d6f476`, committed and pushed to `launch` on 25 October 2026.
- Windows/shared change: [[Knowledge/CRATOR/05_Decisions/ADR-038 - Marker Size Hint per Batch|ADR-038]]. The runner
  learns the batch's marker size from its first clear sheet; every sheet tries that size and its two neighbours first
  and falls back to the full search unless it clearly wins. The handwriting reader's folder watch waits at least 20
  times as long as a listing took (P4). E2 and E8 were validated and not kept.
- Behavioral contract: every sheet reads exactly as before (0 different results on 9,087 sheet reads on Windows);
  reading is faster (numbers in [[Knowledge/CRATOR/06_Challenges/Reading Validation 2026-10-25|Reading validation]]).
- Shared files changed: `src/engine/steps.py`, `src/engine/sheet.py`, `src/generic/runner.py`,
  `src/generic/handwriting.py`, `tests/test_inspection_fixes.py`.
- Windows-only files changed: none.
- Mac files likely affected: none (shared code reaches the Mac by `git pull`).
- Exact symbols/logic to merge: none.
- Platform guards required: none.
- UI/docs/release impact: none in the UI or Guide; the speed references in the runbook change.
- Mac commands and tests: `python -m pytest -q tests/test_inspection_fixes.py tests/test_sheet_engine.py`, the full
  suite, then the Mac speed gate old against new on the same machine (`tools/bench_speed.py`) and a sheet-by-sheet
  comparison of the outputs on the sample sheets.
- Expected results: identical outputs; faster reading on Apple silicon too (the search is the same OpenCV call).
- Risks and rollback: revert the hunks named P1 in the three engine files; the runner then never sets a hint.
- Completion evidence: Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): Results identical to 2.0.0 except the
  F23/F24 changes above (straightening matrices identical on every other sheet). Reading speed, built apps, 8 workers,
  median of 4 alternating rounds: 1,200 olympiad sheets 4,148 → 8,126 sheets/min (+95.9%), owner EBSR125 4,478 →
  10,542 (+135%), owner RBSR018 4,630 → 10,034 (+117%), 300-sheet benchmark 10,567 → 10,465 (−0.96%, inside the
  owner's 2%).

## CHG-20261025-03: Version 2.1.0 and the new app icon

- Status: **Verified on the Mac (26 October 2026)** in Mac 2.1.0 (`macos/PARITY.md`: "Done, published").
- Source commits: Windows 2.1.0 published 26 October 2026, 00:01 IST (`2171114`); the Mac production build read that
  published feed.
- Windows/shared change: `APP_VERSION` is `2.1.0` (owner, 25 October 2026: "1. a"). The app icon is the owner's
  emblem (owner: "2. a", "3. a"): `web/public/icon.png` is now the macOS-style rounded tile on Apple's 1024 grid
  (824 px tile, transparent outside), `web/public/icon.ico` the free-form emblem in 10 sizes, and the browser tab
  uses the ICO. The Windows launcher gets the icon as a resource, so it is a new launcher (ADR-037; 2.0.0 Windows
  users install 2.1.0 once with the installer). The website's tab icon changes with the next website deploy.
- Behavioral contract: no reading or UI behaviour changes; only the icon and the version number.
- Shared files changed: `agent/version.py`, `web/public/icon.png`, `web/public/icon.ico`, `web/index.html`,
  `web/dist/`, `docs/`, `website/assets/favicon.ico`, `tests/test_inspection_fixes.py`.
- Windows-only files changed: `build/launcher/` (`crator_launcher.rc`, `crator.ico`, `build_launcher.ps1`,
  `launcher.lock.json`), `tools/nuitka/release_build.py`, `build/nuitka/Publish-CRATOR.ps1`, `agent/smoke_*.ps1`.
- Mac files likely affected: none. `macos/release/build_release_mac.py` `make_icon` already builds `CRATOR.icns`
  from `web/public/icon.png` with `sips` and `iconutil`, so the Dock icon follows by `git pull`.
- Exact symbols/logic to merge: none.
- Platform guards required: none.
- UI/docs/release impact: the Mac 2.1.0 release joins the Windows 2.1.0 release on GitHub. Order: Windows publishes
  first (marked latest); the Mac production build reads that published feed, then adds its three files and the
  re-signed `release.json` and `.sig` to the same release (`macos/PACKAGING.md`). The release must stay mutable
  until then (checked 25 October 2026: immutable-releases off, v2.0.0 `"immutable": false`).
- Mac commands and tests: `macos/run_tests.sh`; the TEST build and all 14 gates; after the Windows publish,
  `macos/release/build.sh --mode production --entitlement paid --unsigned`, the owner's `sign_release.sh`. Check the
  Dock and Finder icon of the built `OMR CRATOR.app` (the new emblem on a light rounded tile) in light and dark mode.
- Expected results: `CFBundleShortVersionString` 2.1.0; the new icon in the Dock, Finder and Launchpad.
- Risks and rollback: none beyond the release itself; the old icon is in git history (`web/public/icon.png` at
  `3dd7cd5`).
- Completion evidence: Mac 2.1.0 (26 October 2026, from `macos/PARITY.md`): `CFBundleShortVersionString` 2.1.0,
  release date 2026-10-25 from the Windows feed; `CRATOR.icns` (10 sizes) made from the new `web/public/icon.png`; in
  the Dock (photographed) the new emblem on its light rounded tile, the same size and corner shape as its neighbours,
  in Dark and Light mode. Published 26 October 2026 in v2.1.0 (`Mac_Progress.md` section 9).

## Empty item template

```markdown
## CHG-YYYYMMDD-01 — Short title

- Status: Pending Mac replication
- Windows/shared change:
- Behavioral contract:
- Why it changed:
- Shared files changed:
- Windows-only files changed:
- Mac files likely affected:
- Exact symbols/logic to merge:
- Platform guards required:
- UI/docs/release impact:
- Mac commands and tests:
- Expected results:
- Risks and rollback:
- Completion evidence:
```
