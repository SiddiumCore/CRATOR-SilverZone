# Mac parity: every change since the last Mac release (1.1.2) and its status on the Mac

The root `mac_updates.md` (outside this folder) queues Windows/shared changes for Mac verification.
This table records the Mac result of each item for **OMR CRATOR 2.0.0 for macOS** (15 October 2026).
Copy the "Mac evidence" into `mac_updates.md` / `Mac_Progress.md` on Windows when you accept it.

How it was verified, in three layers:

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
