# Mac parity: every Windows change and its status on the Mac

The root `mac_updates.md` (outside this folder) queues Windows/shared changes for Mac verification.
The tables below record the Mac result of each item, newest release first. On Windows, copy the "Mac evidence"
into the item's "Completion evidence" in `mac_updates.md` and keep the item until the owner accepts it. The full
record of each Mac build is `Mac_Progress.md`.

## OMR CRATOR 2.1.0 for macOS (26 October 2026)

Items after the Mac baseline `a3ca2e2`, verified on Apple silicon (M1 Pro, macOS 27.0.1) with the shared source of
`launch` `25d2a5a` plus the Mac commits `6970acc` and `541c77c`: `macos/run_tests.sh` (11,334 passed, 0 failed), the
TEST build `2.1.0-6970acc-20261025T191527Z` (14 of 14 gates), the 2.0.0 TEST app (`ec168ca`) against the 2.1.0 TEST
app sheet by sheet and for speed, and the published production build `2.1.0-541c77c-20261025T211119Z`.

| Item | Mac status | Mac evidence |
| --- | --- | --- |
| CHG-20261016-01 the 22 Mac text corrections in the shared source | Verified again | `mac_text_patches.json` empty, the build applies 0 corrections; `ui` gate in WebKit and Chromium: AI key panel names the environment key, 7 named sidebar buttons, Expand works at its centre, Tab and Shift+Tab stay in dialogs (also a dialog on top) and in the lightbox, Evaluate with no file ticked writes no workbook (a request without `formats` still writes Excel) |
| CHG-20261016-02 Tab at a closed section | Verified (code replaced by CHG-20261017-03) | `ui` gate, both engines: Tab never stands still in "Start using CRATOR" or Open-source licences; Enter opens the GST section and a licence component and the next Tab enters them |
| CHG-20261017-01 F4, F5, F6, F8, F10–F12, F14, F16, F17, F28 | Verified | `WINDOWS_ONLY` emptied (`6970acc`); full suite incl. the packaged-paths test on darwin (F5) passes; F6 on the built app: a stray `.dylib` or `.so` in the payload makes 2.1.0 `tampered` / read-only (control: 2.0.0 stays `ok`); F16/F17: the agent log has uvicorn's "Started server process" and "UI available at … (browser not opened: CRATOR_NO_BROWSER=1)"; F14: Guide check 0 problems; F4: Mac update message "open the ZIP" (source; `updates` gate passes); F12 is a Windows tool. Not checked separately: a `crator` engine warning line in `CRATOR.log` |
| CHG-20261017-02 F2 stable disk part, F3 key off the command line | Verified | Stand-in reads `security -i` (`6970acc`). On this Mac `/` is an update snapshot and the Data volume has its own UUID. Activated with the 2.0.0 TEST app, then 2.1.0 on the same data: licensed, Terms not asked again, state re-signed with the Data-volume fingerprint, Terms and clock kept, still licensed on a second start. Every `security` call logged by argv: 2.1.0 stores with `-i` only and reads back, the key on no command line (2.0.0 control: on its command line once). `keychain` gate: Apple's real `security -i` stored exactly one item in the login Keychain, read back after a restart, removed (CRATOR items 2 before, 2 after). Not run: a pending demo seal across the upgrade (needs an offline demo); "a different Mac never opens the state" (one Mac; shared test passes) |
| CHG-20261017-03 defensive Tab, F25–F35 | Verified (automated) | `ui` gate passes in WebKit and Chromium without the removed CSS rule; the named Python test files pass in the full suite; `npm test` in `web/` 21 of 21. Not done by hand: Option-Tab in Safari, ⌘+S right after typing in both editors |
| CHG-20261017-04 F36 every worker used | Verified | This Mac's maximum is 9 workers. Built 2.1.0 runner with 9 on 1,200 olympiad sheets: 4 processes, `threads` 9 (2.0.0 control: 4 × 2 = 8), 8,255 sheets/min; every sheet identical to a 1-worker run. Not run: Stop during a 9-worker batch (the `lifecycle` gate stops a 6-worker batch: 0 processes left) |
| CHG-20261017-05 F23 centre look for one- and two-bubble questions | Verified | 2.0.0 against 2.1.0 on the 1,023 Mac sample sheets (33 repository sheets, the owner's 990 with the bullseye template drawn in the 2.0.0 campaign): identical except `EBSR1250466` (crossed stream fills) and `RBSR0180511` (solid Absent, read blank with status OK in 2.0.0), now read and flagged `centre_mark` |
| CHG-20261017-06 F24 wrong frames refused or flagged | Verified | All 9 wrongly aligned RBSR018 sheets of FINDINGS F24 are refused (`RBSR0180166`, `0174`, `0190`, `0191`, `0900`, `0901`, `0903`, `0920`, `0921`): 10° to 23° off square, page scores 0.107 to 0.318 (refused below 0.38). Windows names 8 of them: it measured with its own template; with this template `0166` is a wrong frame (23.2°, 0.211). No other sheet changed; 30 markerless sheets and `EBSR1250463` stay "markers not found" as in 2.0.0 |
| CHG-20261025-01 inspection fixes | Verified (shared tests, gates) | `tests/test_inspection_fixes.py`, `test_run_server.py`, `test_versioned_updater.py` pass in the full suite (Windows-only cases skipped); `ui` gate passes; sample sheets identical (E1). The Mac launcher has no version folders or update lock (no U2/U4 equivalent) and the Mac build pins no launcher hash (a Mac update replaces the whole app; no U5). Not tested: E4's warning (a file open elsewhere does not block replacing it on macOS) |
| CHG-20261025-02 P1 marker size hint, P4 folder watch | Verified | Results identical to 2.0.0 except the F23/F24 changes above (straightening matrices identical on every other sheet). Reading speed, built apps, 8 workers, median of 4 alternating rounds: 1,200 olympiad sheets 4,148 → 8,126 sheets/min (+95.9%), owner EBSR125 4,478 → 10,542 (+135%), owner RBSR018 4,630 → 10,034 (+117%), 300-sheet benchmark 10,567 → 10,465 (−0.96%, inside the owner's 2%) |
| CHG-20261025-03 version 2.1.0 and the new icon | Done, published | `CFBundleShortVersionString` 2.1.0, release date 2026-10-25 from the Windows feed; `CRATOR.icns` (10 sizes) made from the new `web/public/icon.png`; in the Dock (photographed) the new emblem on its light rounded tile, the same size and corner shape as its neighbours, in Dark and Light mode. Published 26 October 2026 in v2.1.0 (`Mac_Progress.md` section 9) |

Found on the way (Mac gate tooling, fixed in `541c77c`; no shared code): the gates asked `/api/licence` once right
after start-up and saw "checking" (F2's second `diskutil` call ends the licence load about 0.1–0.2 s after the
integrity check; FINDINGS F37); the launcher gate ran the Keychain stand-in from `~/Documents`, so the Dock-opened
TEST app needed the owner's Documents permission (macOS asked on screen once, at 00:55 on 26 October).

## OMR CRATOR 2.0.0 for macOS (15 October 2026)

Items through CHG-20261013-06, accepted by the owner on 17 October 2026. How they were verified, in three layers:

- **Shared suite on the Mac** — `macos/run_tests.sh tests macos/tests` on Apple silicon with the
  release package versions: 10,695 tests pass, 0 fail; Windows-only tests are listed with reasons in
  `macos/tests/mac_guard.py` and replaced by Mac counterparts where the behaviour exists on a Mac.
- **Built-app gates** — `macos/release/gates/run_gates.sh` on the compiled TEST app (see `Mac_Progress.md`).
- **UI campaigns** — five independent Codex (GPT-6.1-Sol, xhigh) agents drove every screen of the
  built app in WebKit (Safari's engine) and Chromium; every finding was re-checked by Claude.

| Item | Mac status | Mac evidence |
| --- | --- | --- |
| CHG-20261003-01 runtime dependencies and bundle contents | Done, new Mac build | Nuitka payload with every module, model, pdfium, zxing, onnxruntime, reportlab barcodes; agent self-test 14/14, runner 8/8 in the built app |
| CHG-20261003-02 hybrid process × thread runner in a frozen app | Verified | Built runner uses spawn pools (5 runner processes during a batch); identical results 1 vs many workers in the samples gate; Stop and Quit leave 0 processes (lifecycle gate) |
| CHG-20261003-03 template library and user data | Verified | UserData under `~/Library/Application Support/CRATOR/UserData`; built-ins read from the signed payload (read-only image gate passes) |
| CHG-20261003-04 output contract, run record, Access off by default | Verified | Licensing gate batch: 2 rows, 67 columns, CSV + XLSX + ACCDB (Java/Jackcess round trip) |
| CHG-20261003-05 new UI build | Verified | UI built from source per build; campaigns A–E |
| CHG-20261003-06 PDF fonts | Verified | Designer/print PDFs in self-test (`designs`, `pdf_fonts`); campaign B |
| CHG-20261003-07 offline ICR and handwriting reader | Verified | Self-test `icr` (5 models) and `offline_handwriting` in agent and runner; models encrypted per build |
| CHG-20261003-08 recommended worker count | Verified | M1 Pro (10 cores): recommended 8; speed gate at 8 workers |
| CHG-20261004-01 editor workspace, bulk actions, review outside the frame | Verified | Campaigns A and B (Cmd shortcuts, Option align keys, trackpad zoom) |
| CHG-20261004-02 Guide, review reasons, handwriting states, Evaluate/designer fixes | Verified | Campaign D (Guide, F1/Fn+F1, Esc), A (Results), C (Evaluate); `/gemini/settings` `configPath` null on macOS (shared tests) |
| CHG-20261004-03 Light marks | Verified | `tests/test_light_marks.py` on the Mac; campaign A/B |
| CHG-20261004-04 Windows background throttling | Mac counterpart added | macOS has no such API; the native launcher holds an App Nap exemption (`NSActivityUserInitiated`); speed measured with the app in the background |
| CHG-20261005-01 packaged self-test, reportlab barcode modules | Verified | `--self-test` in both executables plus the Mac self-test (`--mac-self-test`) |
| CHG-20261005-02 checked sheets | Verified | Licensing gate (demo evaluation draws checked sheets); campaign C with 60+ sheets (spawn pool) |
| CHG-20261005-03 boxed ICR review rules | Verified | `tests/test_icr_decision.py` (incl. synthetic combs) on the Mac |
| CHG-20261005-04 offline-first handwriting, performance modes, dated folders | Verified | Self-test `handwriting_plan`; campaign A |
| CHG-20261006-01 per-box handwriting engine, editor zoom | Verified | Shared tests; campaign B (Meta+wheel zoom) |
| CHG-20261006-02 checked-sheet colours and header | Verified | Self-test `checked_sheets` (font Geist, 1600×128 header); campaign C |
| CHG-20261006-03 ICR faint strokes, two digit models, class reader, "Same on every sheet" | Verified | Self-test `icr` reports all models; shared ICR tests |
| CHG-20261006-04 Evaluate calculation audit | Verified | `tests/test_scoring_oracle.py` on the Mac; campaign C recomputes totals |
| CHG-20261006-05 Student details header preview | Verified | Campaign C |
| CHG-20261006-06 AI requests up to 268 | Verified | Shared tests; Settings in campaign D |
| CHG-20261007-01 one AI picture per sheet | Verified | Shared tests (`test_ai_picture.py`) |
| CHG-20261007-02 bubble reading hands over the straightening | Verified | Shared tests (`test_handwriting_boxes.py`, end-to-end offline run) |
| CHG-20261007-03 reading again reuses the saved straightening | Verified | Shared tests |
| CHG-20261007-04 CRATOR's own sheet engine | Verified | Samples gate: built app == source on 20 sets / 1,023 sheets; OpenCV equivalence (2,059 images) |
| CHG-20261008-01 AI for unsure handwriting | Verified | Shared tests (`test_ai_unsure.py`) |
| CHG-20261009-01 AI for unsure boxed fields | Verified | Shared tests |
| CHG-20261012-01 ink inside the printed ring | Verified | `tests/test_ring_inside.py` on the Mac |
| CHG-20261009-06 runtime paths, integrity, encrypted models | Done for the Mac | Signed inventory over the whole payload; tamper gate (changed byte → read-only, restored → ok); six encrypted models, no plain ONNX |
| CHG-20261009-02 demo batches, protected templates, marks | Verified | Licensing gate: demo ticket, seal, DEMO marks in Excel/PDF/report cards, runner without ticket exits 24 |
| CHG-20261009-03 licence client and activation screens | **Fixed for the Mac** | Every Mac licence request was refused by the server (`os.build` > 40 chars, FINDINGS F15); corrected in the Mac build; licensing and Keychain gates pass |
| CHG-20261009-05 signed releases and updates | Verified | Updates gate: signed TEST feed → verified download to Downloads → bundle unchanged; `macos/release/feed.py` merges the Mac asset into the published feed |
| CHG-20261009-04 usage statistics, privacy, agreement | Verified | Mac computer facts validate against `licensing/schema/telemetry.v1.json`; campaign D (privacy screens) |
| CHG-20261013-01 self-serve free demo | Verified | Licensing gate (demo start through the TEST server) |
| CHG-20261013-02 lifetime licence works offline | Verified | Shared tests (`test_licence_lifetime.py`) |
| CHG-20261013-03 Second mark setting | Verified | Shared tests (8,569 sensitivity cases) on the Mac |
| CHG-20261013-04 collapsible reading controls | Verified | Campaign A/B |
| CHG-20261013-05 demo contact details | Verified | Licensing gate sends name, phone, e-mail; campaign D (field errors) |
| CHG-20261013-06 legal values, production build split | Done for the Mac | Legal preflight in production builds; the Mac release is also split (build `--unsigned`, owner `sign_release.sh`); publisher Eleway |

Items whose Mac result depends on the UI campaigns are confirmed in `Mac_Progress.md` ("UI campaigns")
with the findings and their resolution.
