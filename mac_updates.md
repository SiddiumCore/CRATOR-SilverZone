# CRATOR macOS parity queue

Status: **Verified on the Mac, awaiting the owner's acceptance (16 October 2026).** Every item below through
CHG-20261013-06 was replicated and verified on the built OMR CRATOR 2.0.0 Mac app on 15 October 2026; the
per-item Mac result and evidence is in `macos/PARITY.md`, the full record in `macos/Mac_Progress.md`. The Mac
side found shared-code issues while doing it (`macos/FINDINGS.md`, handoff in `macos/WINDOWS_HANDOFF.md`).
When the owner accepts, reset the verified items here. New Windows changes after `b30ee06` go below as before.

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

# Phase 6b-2b Windows release note (9 October 2026)

Canonical source version is now **2.0.0**, the first Windows v2-layout release. The
earlier 1.2.0 references below are historical candidate records, not a version pin
for the next Mac build. Windows release tooling uses its isolated `crator_build`
environment and Nuitka; it does not change the Mac packaging toolchain or `omr`.
Mac updates remain assisted replacement (ADR-007), with no Windows version-folder
inference. Shared TEST feed selection is channel-gated and production still ignores
endpoint/test-key environment overrides. Smoke-only loopback-port/browser controls
do not change the Mac licence/user-data paths. No Mac binary was built or tested here.
The next Mac candidate must match 2.0.0 source and pass real-Mac packaging, signing,
Keychain, encrypted-model and assisted-update gates before publication.

## Sync point and how to bring the source to the Mac

- Mac baseline: `launch` `b30ee06`, the source of the published Mac 2.0.0 (built and verified 15–16 October 2026);
  every item below through CHG-20261013-06 was verified on that app (`macos/PARITY.md`).
- Sync (since 16 October 2026): both computers work in `OMR_launch`, a complete git repository with the private
  remote `https://github.com/SiddiumCore/OMR`; pull before work, push after
  ([[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]]). Never copy the working folder
  between the computers: it carries git-ignored local files such as the root `gemini_config.json`, which holds the
  Windows key ([[Knowledge/CRATOR/07_Reference/Workspace and Local Files|Workspace and Local Files]]).
- Version: 2.0.0 is published for both platforms (Windows 13 October, Mac 16 October 2026). A Windows release that
  changes shared code needs a new Mac build of the same version before both are announced.
- On the Mac after pulling Windows changes: `macos/README.md`, "Updating the Mac app after Windows changes"; then
  record the completion evidence per item.
- Windows changes after `b30ee06` without Mac impact (no item needed): `147af15` (Claude Code settings),
  16 October 2026 records and `build/nuitka/Publish-CRATOR.ps1` (Windows-only) now using `website/` in `OMR_launch`.

## Phase 6b-2a ? Mac unchanged (9 October 2026)

Windows now uses a stable launcher, `versions/` payloads, a durable update journal and nonce-bound
candidate health. None of those Windows installation transactions apply to Mac. `MacUpdateManager`
continues to download and verify the signed-feed ZIP, then open it for assisted complete-app
replacement; it never switches pointers or replaces a running bundle. It shares feed signature,
coverage, rollout policy, newest-seen history, lab policy and download deadline verification.
The shared `/health` adds `nonce` while retaining its existing fields. No Mac spec, bundle signing,
notarization, resource path, Keychain handling or Mac build changed in this phase. Actual-Mac assisted
replacement and clean-machine verification remain pending.

## CHG-20261009-06 — Phase 6b-1 runtime paths, integrity and encrypted models

- Shared source changes are described by ADR-026 and Release Build's phase-6b-1 status. No Mac spec,
  launcher, native environment, release payload or installer was built or changed here.
- Keep the established `~/Library/Application Support/CRATOR/UserData` licence/template data,
  launcher-owned Application Support work/resource cache, `~/Library/Logs/CRATOR`, existing writable
  Matplotlib cache and environment → login Keychain Gemini policy. Shared helpers preserve the Mac
  resource/log/cache overrides; Mac does not migrate/read a Windows Gemini settings file.
- Real Mac checks: fresh/old user profiles, read-only `.app`, two login users, existing work/templates,
  Keychain add/replace/remove/locked behavior, null settings `configPath`, and cache creation before
  config/logging/Matplotlib import. No Windows live config may enter the bundle.
- When a Mac enforced release is enabled, generate a signed inventory for its actual bundle payload
  and verify agent/worker roots. The combined `--crator-worker` launcher path currently calls
  `entry_point_for_args` rather than Windows `main.main`; it must invoke independent self-check
  before parsing/reading and preserve early `freeze_support()`. Do this with native bundle tests.
- Check CPU ONNX Runtime sessions from encrypted bytes, identical fixture outputs for all six models,
  wrong/missing key and corrupt tags before processing, process-local decrypt caches, no plain ONNX
  files/config seed in the release and notices/dictionary still shipped. Preserve model licences.
- The native Windows launcher/version-folder updater is a separate phase 6b-2 deliverable; existing
  Mac assisted updates, Developer-ID/notarization and Keychain survival still require their own gate.

## CHG-20261009-02 — Phase 3 demo batches, protected templates and marks

- Status: Pending real Mac verification; shared source implemented in the `launch` worktree, uncommitted for review.
- Shared files: `src/licensing/{demo,runtime,template_codec,template_conversion,marks,manager}.py`,
  `src/engine/template_documents.py`, `main.py`, agent batch/evaluation/handwriting routes,
  generic runner/handwriting/export and scoring renderer/PDF/Excel pipeline; React Templates,
  Results, Process and Licence UI; Guide chapter 14. See ADR-025 and Source Map for the full mapping.
- No extra dependency: use the already pinned `cryptography` AESGCM/HKDF and existing image/PDF/XLSX packages.
- Verify Keychain-protected pending seal credentials survive restart, with offline retry/backoff,
  and that ioreg/diskutil matching still opens templates after an allowed disk replacement.
- Verify spawned runner, handwriting pool, checked-sheet pool and evaluation worker register the
  verified codec/mark state; tickets are file paths only, never secrets on the command line.
- Check demo sample run → seal → Evaluate, Stop/failure partial records/refunds, simultaneous
  reservations, unchanged-image handwriting re-reads and polite corrupt/other-PC template imports.
  Activate a full licence and verify backup/plain/read-back/remove order; run snapshots stay locked.
- Independent review: check that permanent seal refusals stop after restart, that failed
  batches remain evaluable with a full licence, and that direct reads enforce the demo end.
  Check legacy template export gates, edited demo blocks, and grayscale checked-sheet marks.
- Commands: `python -m pytest -q`; `CRATOR_E2E_WORKER=1 python -m pytest -q tests/test_licence_worker_e2e.py`;
  `cd web && npm ci && npm run build`; `node tools/guide/check_content.mjs`; run
  `tools/licensing/measure_phase3.py --out <Mac TEST scratch folder>` and the loopback browser checks.
- Compare paid/dev reading within 1% of the pre-phase source and unchanged CSV/checked images,
  PDF text/pages, XLSX cells/properties. Check demo mark placement at Retina scaling and both
  evaluation PDF footers. Capture light/dark screenshots at 1440×900; packaging/signing remains owner work.

## CHG-20261003-01 — New runtime dependencies and bundle contents

- Status: Pending Mac replication
- Source commits: `e12b710` … `22ddb35` (3 October 2026, generic platform).
- Windows/shared change: generic engine, drawer, designer, evaluation and ICR modules.
- Shared files changed: `requirements.txt`, `CRATOR.spec`, `CRATORRunner.spec` (reference for what to bundle).
- Mac files likely affected: `macos/requirements-macos.txt`, `macos/environment.yml`, `macos/CRATOR-macOS.spec`, `macos/verify_bundle.sh`, `macos/build_app.sh` and `macos/setup.sh` (their import checks), `macos/launcher.py` (`_run_bundle_self_test`).
- Exact symbols/logic to merge:
  - Add packages. `requirements-macos.txt` uses exact pins; pin the versions tested on Windows: `zxing-cpp==3.1.1`, `XlsxWriter==3.2.9`, `reportlab==5.0.1`, `openpyxl==3.1.5`, `pypdfium2==5.1.0`, `onnxruntime==1.23.2` (offline handwriting reader, see CHG-20261003-07). Add the same modules to the import checks in `build_app.sh` and `setup.sh`.
  - Spec: `collect_submodules` for `src.generic`, `src.design`, `src.scoring`, `src.drawer`; `collect_data_files('reportlab')`, `collect_data_files('pypdfium2')`, `collect_dynamic_libs('pypdfium2_raw')` (libpdfium.dylib), `collect_dynamic_libs('zxingcpp')`; datas `templates/library/**` (built-ins) and `src/generic/models/**` (ICR models) when present; hidden import `matplotlib.backends.backend_agg`.
  - `verify_bundle.sh`: also require `src/generic/models/icr_*.onnx`, `src/generic/models/ppocr/PP-OCRv6_small_rec.onnx`, the pdfium dylib and the onnxruntime dylib inside the app.
  - Do not exclude anything now used: no new torch/scipy/skimage dependency (`src/tools/train_icr.py` is an offline tool, not bundled).
- Mac commands and tests:
  - A frozen app has no `python -c`: extend `macos/launcher.py` `_run_bundle_self_test` (run by `verify_bundle.sh` as `--crator-bundle-self-test`) to import `zxingcpp, xlsxwriter, reportlab, openpyxl, pypdfium2, onnxruntime` and render one PDF page with pypdfium2.
  - `pytest -q tests/test_generic_api.py tests/test_eval_design_api.py tests/test_drawer_api.py tests/test_calibration.py tests/test_runstore.py`
- Expected results: all pass; bundle self-test imports succeed; `pypdfium2` renders a page (designer preview, drawer PDF upload).
- Risks and rollback: missing dylib → PDF upload/preview errors; keep the previous bundle.
- Completion evidence:

## CHG-20261003-02 — Hybrid process × thread runner in a frozen app

- Status: Pending Mac verification
- Windows/shared change: `src/generic/runner.py` uses a spawn-context process pool (`plan_parallelism`: ≥4 workers and ≥48 sheets → `min(12, workers//2)` processes × 2 threads); falls back to threads on any pool failure. `main.py` calls `multiprocessing.freeze_support()` in `__main__`.
- Behavioral contract: identical results for any split; Stop kills every worker.
- Mac files likely affected: `macos/launcher.py` (`main`, `_run_worker`), `macos/runtime_hook.py`.
- Exact symbols/logic to merge:
  - The frozen worker path (`--crator-worker`) must call `multiprocessing.freeze_support()` **before** anything else so spawned pool children (`--multiprocessing-fork` argv) start as children, not as a second app. `macos/launcher.py` `main` already calls it first (line ~214, before both the worker and the agent paths): verify, do not add a second call.
  - `agent/app.py` already starts workers with `start_new_session=True` on darwin and stops them with `os.killpg(proc.pid, …)`; pool children inherit the group, so `killpg` must stop them too — verify no orphan `CRATOR` processes after Stop.
  - `CRATOR_RUNNER_PROCESSES=0` forces threads only (diagnostic switch).
  - The **agent** also spawns child processes now: grading runs in a spawned process (`agent/api_eval.py` → `agent/eval_worker.py`) so big gradings do not slow the API. `agent/run_server.py` calls `multiprocessing.freeze_support()`; on Mac the launcher's agent path (`macos/launcher.py main`) must call it before starting uvicorn. `CRATOR_EVAL_INPROCESS=1` falls back to in-process grading.
- Mac commands and tests: run 1,200 sheets with 8 and 12 workers; press Stop mid-run; `pgrep -fl CRATOR` afterwards.
- Expected results: rate higher than threads-only; 0 orphan processes; identical CSV for 1 vs 8 workers.
- Risks and rollback: if spawn misbehaves in the bundle, set `CRATOR_RUNNER_PROCESSES=0` in the launcher environment (threads only, still faster than v1.1.2).
- Completion evidence:

## CHG-20261003-03 — Template library and user data locations

- Status: Pending Mac verification
- Windows/shared change: `src/generic/library.py` `user_data_dir()` → `~/Library/Application Support/CRATOR/UserData` on macOS. Holds `templates/`, `drafts/`, `design_assets/`, `print_data/`, `recent_runs.json`.
- Built-ins: `<resource>/templates/library/<id>`; on Mac `_seed_packaged_resources` copies bundled `templates/**` into `Application Support/CRATOR/resources/templates` (hash-preserving logic unchanged). Built-ins are read-only in the app; edits create user copies.
- Mac commands and tests: create a template in the drawer and in the designer; quit; update the bundle; confirm user templates survive and built-ins refresh. Duplicate a built-in; delete the copy.
- Expected results: user templates untouched by updates; built-in changes appear after an update.
- Risks: a built-in removed in a later version stays in the seeded folder (harmless; consider pruning `library/` entries no longer in the bundle manifest).
- Completion evidence:

## CHG-20261003-04 — Output contract, run record, Access default off

- Status: Pending Mac verification
- Windows/shared change: generic runs write `<output>/.crator/` and `<folder>.csv` / `.xlsx`; Access is optional and off by default (owner decision). `src/generic/export.py` calls `src.tools.access_export.export_csv_to_access`, which on Mac must route to the Java/Jackcess backend (`macos/access_export`).
- Mac commands and tests: run with Access enabled; open the `.accdb` with the Jackcess check used in v1.1.2.
- Expected results: CSV/XLSX columns `File`, template columns, `Status`, `Review Notes`, `Folder`, `File Path`; Access table has the same columns.
- Completion evidence:

## CHG-20261003-05 — New UI build and Pages docs

- Status: Pending Mac rebuild
- Windows/shared change: new React UI (Process, Results review, Evaluate, Templates, Drawer, Designer, Print, Tools, Settings). `web/dist` must be rebuilt and synced to `docs/` for GitHub Pages.
- Mac commands and tests: `cd web && npm ci && npm run build`; bundle; open every screen in Safari and Chrome; dark mode; window 1280×720.
- Expected results: no console errors; Safari renders the designer canvas (SVG) and the drawer canvas correctly.
- Completion evidence:

## CHG-20261003-06 — PDF fonts on macOS (designer PDFs)

- Status: Pending Mac verification
- Windows/shared change: `src/design/fonts.py` falls back to installed TrueType fonts for non-Latin text in **designer** PDFs (sheets, previews, print jobs); Mac candidates include `/System/Library/Fonts/Supplemental/Arial Unicode.ttf`, `Kohinoor.ttc` (Devanagari), `PingFang.ttc`.
- Not covered (both platforms): the evaluation Analysis PDF and report cards (`src/scoring/report_pdf.py`) use Helvetica unless a `fontPath` option is passed, and the grading pipeline never passes one, so non-Latin student names show as boxes there (known limitation, ADR-016). Do not test it as a Mac item.
- Mac commands and tests: design a sheet with a Hindi title and a Chinese text element; render the PDF and print a job.
- Expected results: glyphs render in the designer PDFs (no boxes); conjunct shaping is limited by reportlab (known).
- Completion evidence:

## CHG-20261003-07 — Offline ICR and local handwriting reader

- Status: Pending Mac verification
- Windows/shared change (ADR-013):
  - Boxed ICR (`kind: icr`): `src/generic/icr.py` `BoxedIcr`, three ~1.4 MB CNNs (`src/generic/models/icr_{digits,letters,alnum}.onnx`) on `cv2.dnn`, inside the OMR worker threads (one reader per thread).
  - Offline handwriting (`kind: handwriting`, `engine: "local"`, `charset` text|name|digits|email|alnum): `src/generic/handwriting_local.py` `LocalTextReader`, PP-OCRv6_small_rec ONNX (21 MB, `src/generic/models/ppocr/`) on **onnxruntime**, read in the handwriting process (`main.py --handwritingOnly --hwProcesses N`) by a spawn-context `ProcessPoolExecutor` (`handwriting.LocalZoneReader`).
  - `agent/cpu_budget.py` reserves `offline_handwriting_reserve` (2–8 processes) when a run reads offline zones; `agent/app.py start_run` passes it as `--hwProcesses`; a Gemini key is only required for Gemini zones.
  - Zones may extend up to `fields.ZONE_MARGIN` = 0.5 of the page beyond the marker frame (was 25% before round 2; `geometry.padded_rect`).
- Mac files likely affected: `macos/CRATOR.spec` (or the Mac spec equivalents), `macos/launcher.py` (worker path).
- Exact symbols/logic to merge:
  - Add `onnxruntime>=1.20` to the Mac requirements (arm64 wheels exist); spec: `collect_dynamic_libs('onnxruntime')` + `collect_submodules('onnxruntime.capi')` for BOTH the agent and the runner bundles (the agent reads offline zones in template tests); datas `src/generic/models/**` (incl. `ppocr/`).
  - The handwriting worker spawns child processes: the frozen worker path must call `multiprocessing.freeze_support()` first (same as CHG-02). `killpg` on Stop must also end the reader children.
  - `CRATOR_HW_PROCESSES` overrides the reader count; `--hwProcesses 0` reads in-process (diagnostic).
- Mac commands and tests: `pytest -q tests/test_icr_boxed.py tests/test_icr_real_sheet.py tests/test_icr_handwriting_local.py tests/test_handwriting_offline.py`; process the Olympiad samples with a template whose contact boxes are offline zones; press "Stop handwriting only" mid-run and check `pgrep -fl CRATOR`.
- Expected results: tests pass (model SHA-256s match MODELS.md); offline values in results.csv; 0 orphan processes after Stop.
- Risks and rollback: if onnxruntime is missing the app refuses offline-zone runs with a clear message (Gemini and bubbles unaffected); boxed ICR needs only OpenCV.
- Completion evidence:

## CHG-20261003-08 — Recommended worker count

- Status: Pending Mac verification
- Windows/shared change: `agent/cpu_budget.py` recommends `min(max, max(8, min(20, round(0.65 × max))))` (was `min(max, 8)`). Machines with ≤12 logical processors are unchanged; Apple M-series Pro/Max (12–16 cores) may get 8–10.
- Mac commands and tests: `pytest -q tests/test_cpu_budget.py`; benchmark 8 vs the recommended value on 1,200 sheets.
- Expected results: recommended value is not slower than 8.
- Completion evidence:

## CHG-20261004-01 — Editor workspace, results bulk actions, review outside the frame

- Status: Pending Mac verification
- Source commits: `624f3e3` (source) and `4875fa6` (UI build), 4 October 2026 (owner review round 2).
- Windows/shared change:
  - **Drawer and designer editors:**
    - collapsible tool rail with rich tooltips, options and status bars;
    - layers with lock and hide; marquee, smart guides, align/distribute;
    - `locked: true` kept in templates and designs; "Use defaults" on every form.
  - **Results:** multi-select with bulk actions; instant field edits.
  - **Review and template test:** show zones outside the marker frame (`review.view_extent`, `/api/runs/sheet/image?extent=1`).
  - **Drawer:** `reference_full.jpg` / `crator.referenceFull` (scan around the frame), `fields.ZONE_MARGIN` 0.5, colour-aware detection of faint dropout-ink rings, ICR comb detection.
  - **ICR/handwriting zones:** `flagUnclear: false` option.
  - **Dev-only, loopback:** `?agent=<port>` and `CRATOR_DEV_ORIGINS`.
- Mac files likely affected: none (shared web UI and Python). The bundle must include the new web build.
- Exact symbols/logic to check on Mac:
  - **Keyboard:** shortcuts accept Cmd as Ctrl (`metaKey`). Align/distribute use `event.code` (Alt = Option), so Option+A/D/H/W/S/V must align and must not type characters into the page. Check Cmd+/ (lock), Cmd+= / Cmd+- / Cmd+0, Shift+0 (100%), `?`, and Space+drag pan in Safari/Chrome.
  - **Trackpad:** a pinch zooms the sheet (Ctrl+wheel event), two-finger scroll pans.
  - **Images:** run `python -m src.design.build_presets` only if the designer presets change (they did not in this round).
- Mac commands and tests: `pytest -q tests` (580 collected on Windows at this commit; see the sync-point section for the current count); open the drawer on an EBSR sheet and check the dashed frame with the boxes below it; open a run in Results and click the mobile-number zone.
- Expected results: tests pass; the shortcuts behave as on Windows; the review zooms to zones below the frame.
- Completion evidence:

## CHG-20261004-02 — In-app guide, review reasons, handwriting states, evaluate and designer fixes

- Status: Pending Mac verification
- Source commits: `c6863d7` (source) and `4504a90` (UI build), 4 October 2026 (owner review round 3).
- Windows/shared change:
  - **Guide:** new `#/guide` screen (`web/src/guide/*`, lazy chunk with the chapters in `content/*.md` and screenshots in `shots/*.webp`); sidebar entry; F1 opens the current screen's chapter; "?" `GuideLink`s next to page titles. In the editors and Evaluate the guide opens in a new browser tab (`window.open` / `target="_blank"`).
  - **Offline handwriting reader:** word gaps and the dots/apostrophes/hyphens of names no longer lower a value's confidence (`handwriting_local.SEPARATORS`).
  - **Results:** status reasons, "Needs review because" list, filter tooltips, a "Wrong format" chip, chip counts count sheets; run summary `handwriting` block; `POST /api/runs/handwriting {again}`; Read / Continue / Retry / Read again states; "Back to …" from Evaluate.
  - **Evaluate:** one scoring choice per question (`config.normalize_config`), per-chip set delete, `outputDir` for graded files with `POST /api/eval/open`, `POST /api/eval/key-template`, Students state in the URL.
  - **Designer:** elements stay inside the marker area, markers at least 6 mm (older designs still open and print), stepper arrows, no printed "LOGO" placeholder, real-date check.
  - **Drawer:** one column per answer for Choice blocks, Shift/Ctrl+drag moves, offline handwriting by default (`GET /api/drawer/capabilities`), auto-detect numbering continues, unique duplicate names.
  - **Process/Tools/Settings:** elapsed time survives leaving the screen (`/sessions/active` `startedAt`); stopping compression is a "stopped" notice, not an error; the Windows Gemini-key wording is platform specific (`ProcessPage`, `SettingsPage`).
- Mac files likely affected: the Mac test environment needs `psutil` for the process-tree test (add it to the Mac dev/test requirements; it is not a runtime dependency). No spec change for the guide: Vite emits the chapters and the 65 screenshots as hashed files in `web/dist/assets`, the Mac spec bundles all of `web/dist` as `ui` (`macos/CRATOR-macOS.spec`), and `verify_bundle.sh` compares the bundle with `web/dist` and `docs`.
- Mac documentation to correct while applying this item (stale since the generic platform): `macos/README.md` gives editable templates as `…/CRATOR/resources/templates/` (user templates are in `~/Library/Application Support/CRATOR/UserData/templates`, `src/generic/library.py`), describes "Advanced settings → Save key / Open Templates Folder" (now Settings → Add key / Replace key + Save, and Templates → **Open folder**), and lists only the v1.1.2 features; `macos/Mac_Progress.md` still heads with v1.1.1 and lacks the accepted v1.1.2 Mac evidence recorded in `Current_Progress.md`; `macos/smoke_candidate.py` checks only the legacy 65-column `Main` CSV (add a generic-template run).
- Exact symbols/logic to check on Mac:
  - **F1:** on Mac keyboards F1 may need Fn. The guide must also open from the sidebar, and Cmd is accepted where Ctrl is (Ctrl+K / `/` focus the guide search). In the guide Cmd+P prints the current chapter (`GuidePage.tsx`); in Results Cmd+A selects all rows and Cmd+click ticks a row (`ResultsPage.tsx`).
  - **New tab:** `window.open(..., "_blank", "noopener")` from the editors in Safari/Chrome; the source tab keeps its unsaved work.
  - **Settings and Process wording:** on macOS the Gemini key texts still say "Add it in Settings" (Keychain), not `gemini_config.json`; `GET /gemini/settings` returns `"configPath": null` on darwin (`agent/app.py`, `get_gemini_settings`) and never the key. Add a test for this to `macos/tests/test_app_platform.py`.
  - **Stop reading handwriting:** the post-run reading job is stopped as a whole process tree (`agent/api.py` passes `terminate=ctx.terminate_tree`; `agent/jobs.py`). On darwin the reader is started with `start_new_session=True` and stopped with a single `os.killpg(pid, SIGTERM)` and no SIGKILL follow-up (`terminate_child(..., wait_for_exit=False)` in `agent/app.py`). Press Stop during a reading and check `pgrep -fl CRATOR`: no reader process may survive. The finished panel then says "Handwriting reading stopped after N sheet(s); what was read is kept" and Results offers **Continue reading handwriting**; `GET /api/runs/handwriting/job` re-attaches to a running reading after a page reload.
  - **Open folder / Evaluate output:** the UI now opens the template folder with `/api/templates/open-user-folder` on both platforms (Finder should open `~/Library/Application Support/CRATOR/UserData/templates`; the Mac-only `/templates/open_folder` is no longer called). Evaluate's output folder is chosen with the AppleScript folder picker (`/api/pick/folder`) and opened with `POST /api/eval/open` (Finder `open`). The "output folder not found" message shows a Windows example path (`D:\Results`, `src/scoring/pipeline.py`); acceptable, but note it if it confuses Mac users.
  - **Download names:** Evaluate and design downloads send an ASCII `filename` plus RFC 6266 `filename*` (`agent/api_eval.py`, `agent/api_design.py`); check that Safari saves a file with a Hindi or accented name under the right name.
  - **Drawer:** auto-detect skips the printed "how to mark" example row (`src/drawer/bubbles.py` `marking_example`); after CHG-20261003-07 is applied, `GET /api/drawer/capabilities` must return `{"offlineHandwriting": true}` in the bundle (proves onnxruntime and the PP-OCR model are bundled).
  - **Print:** the guide's print styles in Safari (`@media print`).
- Mac commands and tests: `pytest -q tests` (674 collected on Windows at this commit); open the guide, search "paper type", open a screenshot (lightbox), print a chapter to PDF; in Results open a flagged sheet under "Unclear handwriting"; start a handwriting reading, press Stop, `pgrep -fl CRATOR`.
- Expected results: tests pass (with the expected Mac skips listed at the top); the guide renders all chapters with screenshots; Mac-specific Gemini wording is unchanged; no orphan reader processes.
- Completion evidence:

## CHG-20261004-03 — Light marks setting (template reading level)

- Status: Pending Mac verification
- Source commits: `b758214` (source, also version 1.2.0) and `a801d14` (UI build), 4 October 2026.
- Windows/shared change: template setting `crator.review.lightMarks` (Standard / Sensitive / Very sensitive) and a second look at questions the Standard reading leaves blank (ADR-019). Standard reads exactly as before.
- Behavioral contract: a higher level never changes an answer Standard reads; every answer it reads gets the issue `light_mark` ("Light mark: read because Light marks is set to Sensitive"); Results filter **Light marks**.
- Shared files changed: `src/core.py`, `src/defaults/config.py` (`stroke_params`, `light_marks`, `LIGHT_MARK_LEVEL_PARAMS`), `src/schemas/config_schema.py`, `src/generic/{fields,runner,assemble,calibrate,review}.py`, `agent/api.py`, `agent/api_design.py`, `src/tools/make_light_mark_examples.py`, web UI (`web/src/components/LightMarks.tsx`, `web/src/components/light-marks/*`, `Inspector.tsx`, `TestDialog.tsx`, `ResultsPage.tsx`), guide chapters and screenshots.
- Windows-only files changed: none.
- Mac files likely affected: none (shared Python and web UI). The bundle must include the new web build (the 13 example bubbles are inlined into the bundle as small WebP data).
- Exact symbols/logic to check on Mac:
  - `tests/test_light_marks.py::test_examples_on_screen_are_what_the_engine_reads` renders the example sheet with pdfium and encodes JPEG/WebP with OpenCV. If it fails only on the Mac, report which example differs; do not regenerate `examples.json` on the Mac without telling the owner (the table is checked to hold under small rendering changes on Windows).
  - A template saved on Windows with `lightMarks` reads the same on the Mac; Standard templates have no `lightMarks` key.
- Mac commands and tests: `pytest -q tests/test_light_marks.py tests/test_calibration.py`; in the drawer, Template settings > Reading: switch Light marks and check the example strip in light and dark; in **Test on samples** change Light marks and see the samples re-read.
- Expected results: tests pass; the strip shows 7 / 9 / 11 of 13 examples read for Standard / Sensitive / Very sensitive.
- Also in this item: F1 on a Mac keyboard is Fn+F1 (Cmd+F1 is ignored by design); built-in preset thumbnails no longer
  show the LOGO placeholder (`src/design/build_presets.py` / `thumbnails.py` render with `placeholders=False`; report any
  difference rather than regenerating); "Flag sensitivity" is called "Unclear-mark sensitivity" everywhere.
- Risks and rollback: none platform specific; set the template back to Standard to read exactly as before.
- Completion evidence:

## CHG-20261004-04 — Worker processes opt out of Windows background throttling

- Status: Pending Mac verification
- Source commits: the commit after `0292896` (4 October 2026).
- Windows/shared change: `src/utils/power.py` `keep_full_speed()` (Windows `SetProcessInformation`,
  `ProcessPowerThrottling`, execution speed off), called in `main.py`, `src/generic/runner.py` `_worker_init`,
  `src/generic/handwriting.py` `_local_init` and `agent/eval_worker.py`. On macOS it returns False and does nothing.
- Why: Windows 11 kept the workers of an agent in a background console window on the efficiency cores (owner's
  1,289 sheets: 21 s instead of 14.6 s on an i7-14700K).
- Mac files likely affected: none required. macOS has a similar mechanism (App Nap / background QoS for apps that
  are not frontmost): run a 1,200-sheet batch with the browser in front and CRATOR in the background, then again
  with Activity Monitor watching CPU; if the workers drop to efficiency cores or the rate falls clearly, report it
  (a Mac counterpart would be an `NSProcessInfo` user-initiated activity or `setpriority` QoS in the launcher).
- Mac commands and tests: `pytest -q tests/test_power.py` (the Windows test skips; the no-op test runs).
- Completion evidence:

## CHG-20261005-01 — Packaged self-test, reportlab barcode modules, guide Esc, attribution clean-up

- Status: Pending Mac verification
- Source commits: owner review round 4 (5 October 2026), see `git log`.
- Windows/shared change:
  - **Bundling defect fixed:** reportlab creates its barcode widgets by `exec`-ing import strings when
    `reportlab.graphics.barcode` loads (any Code 128/QR use imports code39, code93, usps, usps4s,
    ecc200datamatrix, fourstate, lto). PyInstaller cannot see these, so the Windows v1.2.0 CRATOR.exe lacked six
    modules and a designer layout failed on a client PC: "No module named 'reportlab.graphics.barcode.code93'".
    `CRATOR.spec` now adds `collect_submodules('reportlab.graphics.barcode')`.
  - **Packaged self-test** (`src/utils/self_test.py`): `CRATOR.exe --self-test <report.json>` (agent: every bundled
    module of agent/src.generic/src.design/src.scoring/src.drawer/src.processors/src.utils imports; the six
    pre-processors load; all reportlab barcode symbologies and standard fonts; every designer preset lays out,
    renders to PDF, rasterises with pdfium and its barcode is read back with zxing; a chart PDF; Excel write/read;
    zxing; pdfium; ICR models; offline handwriting) and `CRATORRunner.exe --self-test <report.json>` (runner:
    imports, processors, Excel, zxing, ICR, offline handwriting). `agent/smoke_release.ps1` runs both and fails on
    any error; it also stops the one-file app's whole process tree on failure.
  - **Guide:** Esc closes the guide and returns to the screen it was opened from in this tab (one history step back
    when the reader stayed on the first guide page); a guide opened in its own tab (editors, answer key) closes the
    tab; a guide loaded directly goes to Process. The search box, an open menu, the screenshot view and dialogs take
    Esc first; menus now mark Esc as handled (`ui/index.tsx` Menu).
  - Original-author header lines removed from the code; `README.md` rewritten for CRATOR; the old upstream
    `HOW TO RUN GUIDE/` folder deleted (owner decision; nothing used it); the MIT notice of the original reading core
    kept in `THIRD_PARTY_NOTICES.md` (required by that licence); schema `$id`s renamed.
- Mac files likely affected: `macos/CRATOR-macOS.spec` (add `collect_submodules('reportlab.graphics.barcode')`),
  `macos/launcher.py` (route `--self-test <report.json>` to `src.utils.self_test.main("agent", …)` before anything
  else, and the worker path to `main("runner", …)`), `macos/verify_bundle.sh` (run the bundle's self-test and fail on
  a non-zero exit; it can replace part of `_run_bundle_self_test`).
- Mac commands and tests: `pytest -q tests/test_self_test.py`; the bundle's `--self-test` report must be all `ok`.
  In the app: open the guide with F1 from Results, press Esc → back on Results; open it from the drawer (new tab) →
  Esc closes the tab.
- Expected results: tests pass; self-test ok; Esc behaves as above in Safari and Chrome.
- Completion evidence:

## CHG-20261005-02 — Checked sheets (Evaluate)

- Status: Pending Mac verification
- Source commits: owner review round 4 (5 October 2026), see `git log`.
- Windows/shared change: Evaluate can write one JPG per student, the straightened scan with a score header and the
  marking drawn on it (green right, red wrong, blue the missed answer, dashed amber the answer of an unattempted
  question, a badge and the marks earned beside each question). New `src/scoring/checked_sheets.py`;
  `run_evaluation` gains `checked_sheets` / `checked_workers` / `checked_width`; the grading child starts a spawn
  `ProcessPoolExecutor` (it turns its own daemon flag off; workers watch the child); new
  `GET /api/eval/checked-sheet`; `/api/eval/open` accepts `which: "checked"`; option "Checked sheets (images)" and
  the student dialog's Checked sheet view. Decision: [[Knowledge/CRATOR/05_Decisions/ADR-021 - Checked Sheets|ADR-021]].
  Badges are never placed nearer the next question's number than their own bubbles; tightly packed columns show
  none. The packaged self-test gains `check_checked_sheets` (agent): the bundled Geist must load.
- Mac files likely affected: none expected. Fonts: `Contents/Resources/ui/assets` (Geist WOFF2: Pillow's FreeType
  needs brotli) or reportlab's Vera; names outside Latin-1 use `/System/Library/Fonts/Supplemental/Arial Unicode.ttf`.
- Mac commands and tests: `pytest -q tests/test_checked_sheets.py`; in the app grade at least 24 sheets with
  "Checked sheets (images)" on (the spawn pool runs only from 24 sheets) and confirm the folder fills and the
  dialog view loads; stop a grading midway and confirm no `.tmp-` folder remains; the bundle's self-test reports
  `checked_sheets` ok with "font Geist".
- Expected results: tests pass; images identical in layout to Windows.
- Risks and rollback: a frozen spawn pool started from a child process; if the pool cannot start the code falls back
  to threads in the child.
- Completion evidence:

## CHG-20261005-03 — Boxed ICR review reasons, expected values, comb segmentation

- Status: Pending Mac verification
- Source commits: owner review round 4 (5 October 2026), see `git log`.
- Windows/shared change: comb segmentation fixed for boxes a few px apart (double borders) and for a thin 1 against
  its border; review reasons name the box and the second reading ("box 7 is 7 or 1"); an empty box inside a value
  is "Incomplete"; new optional ICR zone `format` ("Expected value" in the drawer: every box filled, or a date
  DD MM YYYY / MM DD YYYY / YYYY MM DD) with issue code `icr_date` (Results chip "Invalid dates"); in a date zone a
  read 1 is accepted from 0.60. Decision: [[Knowledge/CRATOR/05_Decisions/ADR-022 - Boxed ICR Review Rule|ADR-022]].
- Mac files likely affected: none (pure Python and UI, no new dependencies).
- Mac commands and tests: `pytest -q tests/test_icr_decision.py tests/test_icr_boxed.py`;
  `python tools/bench_icr.py --sheets 100` runs and prints the three rules.
- Expected results: tests pass; benchmark figures match Windows within noise.
- Completion evidence:

## CHG-20261005-04 — Offline-first handwriting (AI optional), Process screen performance and dated folders

- Status: Pending Mac verification
- Source commits: owner review round 4 (5 October 2026), see `git log`.
- Windows/shared change: handwriting is one choice per run, Offline (default) | AI (only once a key exists) | Off,
  mapped to zones by `src/generic/handwriting_plan.py` (never edits the template); `POST /session/{id}/run` takes
  `handwritingEngine`; the worker `--hwEngine`; `run.json` records `handwriting: {choice, offline, ai, skipped}`;
  Results follows the recorded reader (Read with AI / Read handwriting again offline or with AI); the designer and
  drawer say Offline / AI with AI gated on the key; Test on samples follows the Process choice (AI answers cached
  while calibrating). "Gemini" appears only in Settings → AI handwriting (optional) and the guide's Set up AI
  section. Processing performance is Balanced / Maximum / Custom; optional "New dated folder for each run"
  (`src/generic/run_folders.py`, advertised in `/system/paths` `features`). Decision:
  [[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]].
- Mac files likely affected: `macos/CRATOR-macOS.spec` finds `handwriting_plan` and `run_folders` by static import
  analysis only (they are imported lazily): confirm with the bundle's self-test (`check_handwriting_plan`, agent and
  runner). Settings still stores the key in the Keychain (Add / Replace / Remove stored key; endpoints unchanged);
  AI appears on the Process screen only once a key is saved.
- Mac commands and tests: `pytest -q tests/test_handwriting_choice.py tests/test_results_round3.py
  tests/test_recent_logs.py`; the bundle's self-test `handwriting_plan` ok; in the app, a template with offline boxes
  shows Offline selected and AI absent before a key is saved; a dated-folder run creates
  `<scans folder> YYYY-MM-DD HH.MM` on APFS and opens in Results and Evaluate.
- Expected results: tests pass; no AI request without an explicit AI choice and a key.
- Completion evidence:

## CHG-20261006-01 — Handwriting follows each box's engine; finer editor zoom

- Status: Pending Mac verification
- Source commits: owner review round 5 (6 October 2026), see `git log`.
- Windows/shared change: the Process "Handwriting" choice is **As set in the template** (default) | **Offline only** |
  **Off**; a box set to Offline is never sent to AI. Choice values `template | local | off`; worker engines
  `template | local`; `ai`/`gemini` from older callers mean `template`. Without a key a run never fails (AI boxes with
  one value read offline, several-value boxes blank; run record no-key flag). The agent advertises
  `handwritingTemplate`. Editors: Ctrl/⌘+wheel 10 % per notch anchored under the cursor; Chrome/Edge trackpad pinch
  (ctrlKey wheel) follows the fingers; − / + and Ctrl/⌘+= / − step a preset ladder (`web/src/lib/zoom.ts`).
  Decision: [[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]] (round 5 amendment).
- Mac files likely affected: none (Keychain unchanged; removing the key now means AI boxes are read offline or left
  blank). Safari sends pinch as gesture events, which the editors do not handle (unchanged).
- Mac commands and tests: `pytest -q tests/test_handwriting_choice.py tests/test_results_round3.py`; in the app a box set
  to Offline with a Keychain key is read offline; ⌘+wheel zooms 10 % per notch in both editors.
- Completion evidence:

## CHG-20261006-02 — Checked sheets: colours by option, compact header, ordered student details

- Status: Pending Mac verification
- Source commits: owner review round 5 (6 October 2026), see `git log`.
- Windows/shared change: green around every option of the correct answer (filled = marked, empty = missed), red around
  wrong marks, grey on not-scored questions, no blue or amber; a 128 px header strip (no rank, no file name); the Grades
  & ranking "Student details" list is ordered (first = title) and drives checked sheets, report cards, PDF/Excel and
  the student dialog; default order names then ID (`src/scoring/config.py` `default_student_columns`). Decision:
  [[Knowledge/CRATOR/05_Decisions/ADR-021 - Checked Sheets|ADR-021]] (round 5 amendment).
- Mac files likely affected: none. Fonts as in CHG-20261005-02.
- Mac commands and tests: `pytest -q tests/test_checked_sheets.py`; the bundle's self-test reports `checked_sheets` with
  "font Geist, header 1600x128"; in the app the header strip is about 128 px and only green/red boxes appear.
- Completion evidence:

## CHG-20261006-03 — ICR: faint strokes and ink on borders, two digit models, class reader, "Same on every sheet"

- Status: Pending Mac verification
- Source commits: owner review round 5 (6 October 2026), see `git log`.
- Windows/shared change: `src/generic/icr.py` segmentation (hysteresis for faint strokes, ink on printed borders kept),
  digits read by two models (`icr_digits.onnx` + new `icr_digits_b.onnx`, disagreement = unsure; "Every box filled"
  accepts from 0.85), new class reader (`icr_class.onnx`, Expected value "Class (1 to 12)"), new ICR zone option
  `same` ("Same on every sheet", applied in `runstore.load_run`) with issue code `icr_differs` (Results filter
  "Differs from other sheets"). New models are in `src/generic/models` (MODELS.md hashes). Decision:
  [[Knowledge/CRATOR/05_Decisions/ADR-022 - Boxed ICR Review Rule|ADR-022]] (round 5 amendment).
- Mac files likely affected: `macos/CRATOR-macOS.spec` does not bundle `src/generic/models` yet; that is queued in
  CHG-20261003-01/-07 (datas `src/generic/models/**`). The two new `.onnx` files come with that folder; `BoxedIcr.available`
  needs all five ICR models, so check them inside the bundle (the self-test `icr` check reports "5 models").
- Mac commands and tests: `pytest -q tests/test_icr_boxed.py tests/test_icr_decision.py tests/test_icr_class.py
  tests/test_same_value.py`; `python tools/bench_icr.py --sheets 100`.
- Expected results: tests pass; ICR values identical to Windows for the same scans (cv2.dnn on CPU).
- Completion evidence:

## CHG-20261006-04 — Evaluate calculation audit (17 fixes)

- Status: Pending Mac verification
- Source commits: owner review round 5 (6 October 2026), see `git log`.
- Windows/shared change: an independent oracle (exact fractions, never imports the engine) matched the engine on 4,000
  random and 500 boundary cases, the files and the API. Fixed in `src/scoring/engine.py` (totals add unrounded section
  marks and are rounded once; percents and SEM from unrounded values; the pass mark compared at 6 decimals; no hidden
  total ≥ 0 rule without a pass percent; histogram counts with its published edges; numeric common values exclude
  unscored sheets and are sorted deterministically), `excel_results.py` (ranks in General format; decimals when any
  section mark or question maximum has them), `report_pdf.py` (tiles shrink a long value; cover highest/lowest % from the
  students' own maximum), `web/src/evaluate` (display rounding). Decision record: ADR-016 (precision).
- Mac files likely affected: none (pure Python/TypeScript).
- Mac commands and tests: `pytest -q tests/test_scoring_oracle.py tests/test_scoring_regressions.py`.
- Expected results: tests pass.
- Completion evidence:

## CHG-20261006-05 — Student details: live header preview and drag to reorder

- Status: Pending Mac verification
- Source commits: owner review round 6 (6 October 2026), see `git log`.
- Windows/shared change: `src/scoring/checked_sheets.py` (`header_preview`, `_cached_renderer`), `agent/api_eval.py`
  (`GET /api/eval/checked-header-preview`), UI `web/src/evaluate/StudentDetails.tsx` (new), `GradingTab.tsx`,
  `ResultsTab.tsx`, `EvaluatePage.tsx`, `evaluate.css`; guide 04-evaluate plus shots `evaluate-grading` and
  `evaluate-student-details`. Decision: [[Knowledge/CRATOR/05_Decisions/ADR-021 - Checked Sheets|ADR-021]] (round 6).
- Mac files likely affected: none.
- Mac commands and tests: `pytest -q tests/test_checked_sheets.py`; in the app drag a Student details row with the
  trackpad (the preview follows; Esc cancels), Option+↑/↓ moves the focused row, and on Results "Change" scrolls to the
  panel.
- Expected results: same as Windows; the preview identical to the sheet header.
- Completion evidence:

## CHG-20261006-06 — AI requests at once up to 268 (7,000 a minute), no date on checked sheets

- Status: Pending Mac verification
- Source commits: `d9c69d6` (source), `b6ac31f` (UI build), owner review round 7 (6 October 2026).
- Windows/shared change: new `src/utils/ai_rate.py` (`clamp_at_once`, `per_minute`, `wait_for_slot`) and
  `web/src/lib/aiRate.ts`; clamps 1–16 → 1–268 in `main.py`, `agent/app.py`, `agent/api.py`,
  `src/generic/handwriting.py`, `src/standalone_contact.py`, `web/src/api/agent.ts`; the per-minute limiter in
  `GeminiZoneExtractor.extract` and `GeminiContactExtractor`; an alignment pool of `ALIGN_THREADS` (24) in
  `run_handwriting_extraction` and `run_standalone_contact_extraction`; Settings help with the per-minute figure. Checked sheets: no app name and no date in
  the header (`_HeaderPainter.paint`), `DRAWING_VERSION` in the ETags of `agent/api_eval.py`. Guide 04, 10, 13 and
  shots `evaluate-checked-sheet`, `evaluate-student-details`, `settings-ai-on`. Decisions:
  [[Knowledge/CRATOR/05_Decisions/ADR-021 - Checked Sheets|ADR-021]] and
  [[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]] (round 7).
- Mac files likely affected: none (the Mac reads the key from the Keychain or the environment; the limiter is plain
  Python threads).
- Mac commands and tests: `pytest -q tests/test_ai_rate.py tests/test_checked_sheets.py tests/test_handwriting_choice.py
  tests/test_standalone_contact.py`;
  in the app, with AI set up, Settings → AI requests at once shows "8 at once is about 209 requests a minute…" and
  typing 500 gives 268.
- Expected results: same as Windows.
- Completion evidence:

## CHG-20261007-01 — A sheet's AI boxes sent as one picture

- Status: Pending Mac verification
- Source commits: `181708d` (source), `9dc005f` (UI build), 7 October 2026.
- Windows/shared change: `src/generic/handwriting.py` (`_JOINED_PROMPT`, `_joined_groups`, `_joined_picture`,
  `GeminiZoneExtractor._payload`, `build_request_plan(label=)`); guide 10-settings "What is sent"; decision
  [[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]] (7 October amendment).
- Mac files likely affected: none (OpenCV's built-in Hershey font draws the "ZONE n" bands; no font files).
- Mac commands and tests: `pytest -q tests/test_ai_picture.py tests/test_handwriting_choice.py`.
- Expected results: same as Windows.
- Completion evidence:

## CHG-20261007-02 — The bubble reading hands over how it straightened each sheet

- Status: Pending Mac verification
- Source commits: `bcef904` (source), `9dc005f` (UI build), 7 October 2026.
- Windows/shared change: `src/generic/runner.py` (`SheetProcessor(hw_stage=)`, `_stage`, `GenericRun.run` writes
  `.done`), `src/generic/handwriting.py` ("Sheets straightened by the bubble workers": `write_stage`,
  `write_stage_failure`, `mark_stage_done`, `StagedMatrices`, `run_handwriting_extraction(crops_from=)`), `main.py`
  (`--hwStage`, `--hwCropsFrom`), `agent/app.py` (a run with handwriting passes both). Decision:
  [[Knowledge/CRATOR/05_Decisions/ADR-003 - Independent OMR and Gemini Processes|ADR-003]] (7 October amendment).
- Mac files likely affected: none. The stage folder is a plain folder under the session's working folder; the
  handover files are written whole and renamed (`os.replace`, atomic on APFS too).
- Mac commands and tests: `pytest -q tests/test_handwriting_boxes.py tests/test_handwriting_offline.py`; in the app,
  a run with an offline handwriting box: the handwriting log ends "Handwriting sheets: N straightened by the bubble
  reading, 0 straightened here".
- Expected results: same as Windows.
- Completion evidence:

## CHG-20261007-03 — Reading again on Results reuses the straightening saved with the batch

- Status: Pending Mac verification
- Source commits: `38e9efa` (source), `72694d5` (UI build), 7 October 2026.
- Windows/shared change: `src/generic/runner.py` (`scan_fingerprint`; records get `scan` and a full-precision `M`),
  `src/generic/geometry.py` (`matrix_to_list(digits=None)`), `src/generic/handwriting.py` (`recorded_matrices`,
  `run_handwriting_extraction(record_path=)`), `main.py` (`--hwRecord`), `agent/api.py` (the Results reading passes
  it); guide 03-results and 13-reference. Decision:
  [[Knowledge/CRATOR/05_Decisions/ADR-014 - Run Record and Output Contract|ADR-014]] (7 October amendment).
- Mac files likely affected: none. `os.stat().st_mtime_ns` exists on macOS; a scan copied with Finder keeps its
  modification time, a re-saved one gets a new one (it is then straightened again, as intended).
- Mac commands and tests: `pytest -q tests/test_handwriting_boxes.py tests/test_handwriting_choice.py`.
- Expected results: same as Windows.
- Completion evidence:

## CHG-20261007-04 — CRATOR's own sheet engine replaces the OMRChecker-derived one

- Status: Pending Mac replication
- Source commits: `9d48479` (7 October 2026; made on branch `own-engine`, fast-forwarded into `master`).
- Windows/shared change: the engine files `src/core.py`, `src/template.py`, `src/entry.py`, `src/evaluation.py`,
  `src/constants.py`, `src/logger.py`, `src/processors/`, `src/schemas/`, `src/defaults/` and
  `src/utils/{image,parsing,validations,interaction,file}.py` are deleted and replaced by `src/engine/`
  (`settings.py`, `labels.py`, `sheet.py`, `steps.py`, `marks.py`, `imaging.py`), `src/log.py`, `src/events.py`
  (`emit_machine_event`) and `src/generic/crop_check.py`. Every caller uses `SheetTemplate` (`straighten`, `read`,
  `draw_layout`). `main.py` sends every template through the generic runner and defaults to the built-in Olympiad
  template; `--setLayout` exits 2. The upstream suite `src/tests` is deleted; its current-product tests are in
  `tests/`, and `pytest.ini` collects `tests`. The marker images (`templates/omr_marker.jpg`, `templates/main/`,
  `templates/library/olympiad-50/`, `inputs/`) are CRATOR's drawn marker. `THIRD_PARTY_NOTICES.md` drops
  OMRChecker; `samples/NOTICE.md` covers the repository-only test scans. `requirements.txt` drops deepmerge, dotmap,
  jsonschema and screeninfo; `requirements.dev.txt` drops freezegun, pytest-mock and syrupy. `csv_merge_auto.py` and
  `Delete_all_the_rest_except_result.py` (legacy pipeline helpers) are deleted. The packaged self-test
  (`check_processors`) straightens and reads a drawn sheet in both apps. Decision:
  [[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]].
- Behavioral contract: identical reading results (6,886 sheets compared on Windows, 0 differences); about twice the
  reading speed.
- Earlier items in this file name files that no longer exist (`src/core.py`, `src/defaults/config.py`,
  `src/schemas/config_schema.py`, `src/entry.py`, `src/processors/*`): their behaviour is now in `src/engine/`.
  Test commands that name `src/tests/...` now use `tests/...` (same file names).
- Mac files changed on Windows (verify on the Mac): `macos/CRATOR-macOS.spec` (`collect_submodules("src.engine")`
  instead of `src.processors`; the `screeninfo.enumerators` hidden import removed), `macos/requirements-macos.txt`
  (deepmerge, dotmap, jsonschema, screeninfo removed; rebuild the environment), `macos/tests/test_app_platform.py`
  (imports `emit_machine_event` from `src.events`).
- Mac files likely affected: `macos/verify_bundle.sh` and `macos/launcher.py` if they check for old module names
  (none found on Windows); `macos/tests/test_app_platform.py::test_set_layout_api_does_not_mutate_input_or_output`
  expects `--setLayout` in the worker command, but the agent has refused `setLayout` since the generic platform
  (`86d0c59`, 3 October 2026; HTTP 400): update that test to expect the 400.
- Mac commands and tests: `pytest -q tests/test_sheet_engine.py tests/test_current_omr_samples.py
  tests/test_matplotlib_lazy_import.py tests/test_light_marks.py tests/test_drawer_align.py tests/test_design_compile.py`;
  the whole `pytest -q tests macos/tests`; the packaged self-tests of both apps (`check_processors` loads every step
  and the Olympiad template); a real run of the two sample sheets in the app.
- Expected results: same as Windows; `tests` has no `src/tests` part any more.
- Risks and rollback: a missing `src.engine` module in the bundle shows as an import error in the self-test; roll back
  to the previous bundle.
- Completion evidence:

## CHG-20261008-01 — Read only the unsure handwriting with AI; "possibly crossed out" hint

- Status: Pending Mac verification
- Source commits: `5c547c3` (source), `b2346d8` (UI build), 8 October 2026.
- Windows/shared change: `src/generic/handwriting_local.py` (crossed-out hint, `crossed` per value),
  `src/generic/handwriting.py` (prompt: ignore struck-through writing; `_run_ai_unsure_extraction`,
  `AI_UNSURE_RESULT_FILE`), `src/generic/handwriting_plan.py` (`ai-unsure` worker engine, `ai_unsure_zones`),
  `src/generic/review.py`, `src/generic/runstore.py`, `src/generic/assemble.py` (`hw_crossed` issue),
  `agent/api.py` (`/runs/handwriting` engine `ai-unsure`, summary `unsureBoxes`/`unsureSheets`), `main.py`
  (`--hwEngine ai-unsure`), `web/src/pages/ResultsPage.tsx` (strip, key dialog, confirmation),
  `web/src/api/platform.ts`, guide 03-results and 10-settings. Decision:
  [[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]] (8 October amendment).
- Mac files likely affected: none. The key dialog saves through `PUT /gemini/settings`, which stores the
  key in the macOS Keychain on the Mac.
- Mac commands and tests: `pytest -q tests/test_ai_unsure.py tests/test_handwriting_choice.py`; in the app,
  a batch with unsure handwriting shows the strip; without a key the dialog appears (Keychain save), then
  the confirmation with the request count.
- Expected results: same as Windows.
- Completion evidence:

## CHG-20261009-01 — Read unsure boxed-character fields with AI

- Status: Pending Mac verification
- Source commits: `335374b` (source), `14210eb` (UI build), 9 October 2026.
- Windows/shared change: Results' explicit AI pass includes flagged mobile/date/ID combs and single class
  boxes (`kind: icr`). One request per sheet, only flagged uncorrected fields; strict output validation.
- Shared files changed: `src/generic/ai_boxed.py`, `src/generic/handwriting_plan.py`,
  `src/generic/handwriting.py`, `src/generic/runstore.py`, `agent/api.py`, `tests/test_ai_unsure.py`,
  Guide 03-results and 10-settings, ADR-023 (9 October amendment).
- Behavioral contract: boxed-only templates work; invalid/empty answers keep offline values and flags;
  accepted values overlay in `.crator/handwriting.jsonl` (`aiBoxed`), clear stale reader issues, reach
  Results/exports/Evaluate, survive ordinary handwriting rereads, and remain below review edits.
  Undo of a later correction restores the AI value. Counts include boxed fields.
- Mac files likely affected: none; shared Python only, no new dependencies or platform guards.
- UI/docs/release impact: rebuild `web/`; wording unchanged, Guide explains validation and boxed fields.
- Mac commands and tests: `pytest -q tests/test_ai_unsure.py tests/test_handwriting_choice.py
  tests/test_runstore.py`; `cd web && npm ci && npm run build`; in the app, check a synthetic batch with
  unsure mobile/date/class boxes, key setup through Keychain, confirmation count and cancel.
- Expected results: same as Windows; CSV/XLSX and the Mac Jackcess Access export contain the AI values.
- Completion evidence:

## CHG-20261012-01 — Ink only inside the printed ring; bubble size edits keep the centre

- Status: Pending Mac verification
- Source commits: `fbe8aa8` (source), `df37942` (UI build), `c7d87d0` and `8bc047a` (finder corrections),
  12 October 2026 (ADR-027).
- Windows/shared change: the centre-ink and Light marks looks count the reading square intersected with the clear
  paper inside the printed ring (`marks.ring_inside`, per block and page, lazily); no clear ring or a square inside
  it reads exactly as before. The drawer's Bubble width/height keep each bubble's centre (`keepCentre`).
- Shared files changed: `src/engine/marks.py`, `web/src/editor/Inspector.tsx`, `tests/test_ring_inside.py`, Guide
  06-drawer (Bubble width row), ADR-027, ADR-019 amendment.
- Behavioral contract: an empty printed bubble is never read with drawer boxes shifted up to 3 px at any level;
  designer exact boxes read identically; run-record `stats` keep 3 values; `examples.json` unchanged.
- Mac files likely affected: none; shared Python and web only, no new dependencies or platform guards.
- UI/docs/release impact: rebuild `web/`.
- Mac commands and tests: `pytest -q tests/test_ring_inside.py tests/test_light_marks.py tests/test_calibration.py`
  (73 tests on Windows); `cd web && npm ci && npm run build`; in the app, draw a template on a synthetic pink-ring
  sheet, set Light marks to Very sensitive, test on samples: no empty bubble is read; click Bubble width up and down
  ten times: the circles stay on the printed bubbles.
- Expected results: same as Windows.
- Completion evidence:

## CHG-20261009-03 — Shared licence client and activation screens

- Status: Pending Mac verification
- Source commits: uncommitted phase-2 work on `launch` (9 October 2026).
- Windows/shared change: `src/licensing/` native identifiers, signed permissions,
  clock and store; `agent/licence.py` and three scanning gates; runner exit 23;
  React activation/settings/offline code and Guide chapter 14. Decision:
  [[Knowledge/CRATOR/05_Decisions/ADR-025 - Licensing and Demo|ADR-025]].
- Mac files likely affected: packaging must include `cryptography` and the shared
  package; no new Mac dependency or source change is needed for the parsers.
- Mac commands and tests: `pytest -q tests/test_licence_primitives.py
  tests/test_licence_manager.py tests/test_licence_runner.py`; verify real `ioreg
  -rd1 -c IOPlatformExpertDevice` and `diskutil info /` output against the parsers
  (never log raw identifiers); verify UUID/serial/volume parts stable after restart.
- Check Keychain save/retrieve, cancellation/locked Keychain, different login user,
  and atomic storage under `~/Library/Application Support/CRATOR/UserData/licence`;
  check `CRATOR_USER_DATA` and runner inheritance, app/runner sharing the install id.
- Expected results: source development mode unchanged; enforced activation and
  offline file loading work, wrong-PC/expired/clock checks refuse scanning; no
  online key appears in state JSON or the runner command; self-test works.
- Risks and rollback: native Mac hardware and Keychain cannot be verified on
  Windows. The parser tests use captured-output shapes with synthetic identifiers.
- Completion evidence:


## CHG-20261009-05 - Signed releases, updates coverage and IT management

- Status: Pending real Mac verification; shared logic tested offline on Windows.
- Shared files: agent/updater.py and update_policy.py; src/licensing/releases.py,
  update_entitlement.py, keys.py, manager.py and messages.py; Updater/Settings/licence UI;
  licensing/tools/release_keys.py and sign_release.py. See amended ADR-006/007 and
  Update Test Rollback and Recovery for the release steps/schema.
- The Mac path verifies release.json.sig with the release public keys, selects
  CRATOR-<version>-mac-arm64.zip, verifies its signed size/SHA-256 and atomically publishes
  that versioned file in Downloads. The user quits CRATOR and replaces the complete app.
  No Windows managed-file swap runs on Mac. Upload CRATOR-macOS-arm64.zip as an identical
  alias for stable latest links. A release without a Mac asset offers no Mac download.
- Same minimum-version, blockedVersions, newest-ever-seen and free/paid coverage gates;
  demos/development are eligible. An uncovered manually installed paid build is read-only,
  with the licence still valid. Mac IT management uses the persisted agent setting in
  UserData/updates/settings.json; Windows registry enforcement is not used on Mac.
- Commands: pytest -q tests/test_updater.py tests/test_signed_updates.py tests/test_release_tools.py;
  cd web; npm ci; npm run build. Ship cryptography and provision both production release keys.
- Owner checks on a clean Mac: real newer signed feed/download, altered signature and hash,
  uncovered paid/demo cases, lab mode makes no release requests, no modification to the
  running bundle, complete replacement, Developer-ID/notarization and Keychain survival.
- Risks/rollback: assisted only. Keep the previous complete app to restore manually;
  a verified ZIP is retained if automatic archive opening fails. No native Mac validation
  or production signing/publishing was performed in this Windows phase.

## CHG-20261009-04 - Usage statistics, privacy and recorded agreement

- Status: Pending real Mac verification; shared tests and synthetic browser checks
  passed on Windows. Source work is uncommitted on `launch`.
- Shared files: `src/licensing/usage.py`, `telemetry.py`, `computer.py`, `metrics.py`,
  `crashes.py`, `legal.py`, manager/store/client; agent usage/API/job/update hooks;
  handwriting numeric operation totals; React privacy/legal/activation dialogs;
  canonical legal texts and synced copies, Guide chapter 15. See ADR-025.
- Mac facts: `computer._macos` reads version/build via `sw_vers`, CPU/RAM via
  `sysctl`, Apple GPU model via `ioreg -r -c AGXAccelerator -d 1`, active screen
  pixel sizes via CoreGraphics, locale language and IANA zone from `/etc/localtime`.
  VM comes from the phase-2 verdict; peak RSS uses `resource.getrusage` in bytes.
  No host name, login name, raw device id, path or student value enters a report.
  Native failures use schema-safe unknown values. Facts run once per UTC day,
  off the operation thread, only while collection is enabled.
- Frozen legal/schema reads use the immutable PyInstaller bundle root, including
  one-file runners, rather than the Mac launcher's writable UI/template cache.
- `macos/CRATOR-macOS.spec` bundles canonical `legal/` and
  `licensing/schema/telemetry.v1.json` for both frozen entry points. There is no
  new Python runtime dependency. Usage files use `flock` plus atomic replacement;
  agent and independent runner retain a shared install/state folder.
- A Mac update ZIP counts as installed only when its recorded target version is
  subsequently running. Merely downloading/opening the ZIP does not count as an
  installation. Failed preparations are counted once without exception messages.
- Commands: run `python -m pytest -q tests/test_usage.py
  tests/test_privacy_acceptance.py tests/test_licence_manager.py` and the full
  shared/Mac suite; run `node tools/sync_legal.mjs`, then the web build. Inspect a
  native `computer_facts` report against the bundled schema without logging
  identifiers. Compare five agent starts and a synthetic 300-sheet batch.
- Owner checks: Retina and external displays, Apple GPU result, language/time
  zone, disabled statistics make no usage files/requests, paid switch/demo refusal,
  institution/unticked agreement on activation and offline QR, policy placeholders,
  older/missing consent blocks only new scans, and agreement reaches renewal.
  Check both themes/sizes and cross-process merge under the real Application
  Support folder. Windows tests cannot validate native Mac APIs or app signing.
- Risks/rollback: restore the previous complete app; retain local state and
  policy versions. Apply Worker migration 0004 before shipping this client.
- Completion evidence: awaiting a real Mac.

## CHG-20261013-01 — Self-serve free demo: Start free demo in the app, demo request form removed

- Status: Pending Mac verification
- Source commits: `a9002e9` (source), `b3f6824` (UI build) on `launch`, 13 October 2026 (ADR-028).
- Windows/shared change: the first-run dialog is "Start using CRATOR": school name and agreement, then
  **Start free demo**, then "Have a licence key?" with **Activate**. The agent route `POST /api/licence/demo/start`
  calls `LicenceManager.start_demo(terms)`, which posts `/v1/demo/start` and stores the returned key and lease
  exactly like an activated key. The server gives one demo per PC and the PC's running demo again after a
  reinstall. The website's demo form and `/v1/demo-request` are gone.
- Shared files changed: `src/licensing/{manager,client,messages}.py`, `agent/licence.py`, `web/src/api/licence.ts`,
  `web/src/components/Licence.tsx`, Guide 14-licence, `legal/*.md` and `web/src/legal/*.md`, worker, website.
- Behavioral contract: the demo starts only with a school name and the agreement; a key typo shows on the key
  field and a demo refusal under the demo button; `demo_busy`, `demo_used_on_pc`, the network limit
  ("Too many demos were started from this network today…"), not connected and offline each give their own
  message; renew, tickets and seals work unchanged with an app-started key.
- Mac files likely affected: none. Shared Python and web only; the key is protected by the existing Keychain path.
- Platform guards required: none.
- UI/docs/release impact: rebuild `web/`. The Mac fingerprint must reach the same PC record after a reinstall
  (resume), which the existing hashed-part matching already provides.
- Mac commands and tests: `python -m pytest -q tests/test_licence_manager.py tests/test_licence_attacks.py
  tests/test_privacy_acceptance.py tests/test_licensing_contract.py` (230 with the primitives file on Windows);
  `cd web && npm ci && npm run build`; against a local TEST Worker: start a demo, quit, delete the local licence
  state, start again and get the same demo back; a second PC/VM image gets its own demo (VM: 1,000 scans).
- Expected results: same as Windows.
- Risks and rollback: restore the previous app; the server keeps accepting owner-made demo keys.
- Completion evidence:

## CHG-20261013-02 — Lifetime licence: activate once, then no internet

- Status: Pending Mac verification
- Source commits: `329c088` (source), `8abf009` (UI build) on `launch`, 13 October 2026 (ADR-029).
- Windows/shared change: a paid lease with no `validUntil` never goes read-only for lack of internet or a wrong
  clock (it still respects its own signed `expires`); no day-23 reminder; silent renewal only when online; offline
  licence files renew and release by presenting the file; no remote Move here (`release_first` guidance instead).
- Shared files changed: `src/licensing/{manager,client,messages}.py`, `agent/licence.py`, `web/src/api/licence.ts`,
  `web/src/components/Licence.tsx`, Guide 14-licence, worker and tests.
- Behavioral contract: with the Mac clock set 20 years back or 10 years forward a lifetime paid copy keeps
  scanning; a demo with a wrong clock still becomes read-only; release on the old Mac, then activate on another.
- Mac files likely affected: none (shared Python and web; the key stays in the Keychain path).
- Platform guards required: none.
- UI/docs/release impact: rebuild `web/`.
- Mac commands and tests: `python -m pytest -q tests/test_licence_lifetime.py tests/test_licence_manager.py
  tests/test_licence_attacks.py`; `cd web && npm ci && npm run build`; against a local TEST Worker: activate a paid
  TEST key, go offline, change the clock both ways, scan; then release and activate on a second PC/VM image.
- Expected results: same as Windows.
- Risks and rollback: restore the previous app; leases already issued stay lifetime (accepted by the owner).
- Completion evidence:


## CHG-20261013-03 — Second mark setting: Ignore it / Flag if strong / Always flag

- Status: Pending Mac verification
- Source commits: `8e7ff4e` (source), `627027b` (UI build), merged into master as `a769ba7`, 13 October 2026 (ADR-030).
- Windows/shared change: a per-template `review.secondMark` setting (`ignore`, `strong` default, `always`) used by
  `marks.py` when a question has a filled bubble and a lighter mark; shown with example images on the Process screen,
  in the template test dialog and in the drawer.
- Shared files changed: `src/engine/{marks,settings,sheet}.py`, `src/generic/{fields,runner,assemble,calibrate,library,
  review}.py`, `agent/api.py`, `src/tools/make_second_mark_examples.py`, `web/src/components/SecondMark.tsx` and
  `second-mark/` images, `ProcessPage.tsx`, `TestDialog.tsx`, `Inspector.tsx`, Guide chapters 02, 03, 05, 06, 12, 13.
- Behavioral contract: the default reads exactly as before; Ignore never adds flags to a single mark and never
  resolves two solid fills or a crossed-out fill; run-record `stats` keep 3 values.
- Mac files likely affected: none (shared Python and web; no new dependencies or platform guards).
- UI/docs/release impact: rebuild `web/`.
- Mac commands and tests: `python -m pytest -q tests/test_second_mark.py tests/test_second_mark_crossings.py
  tests/test_ring_inside.py tests/test_light_marks.py tests/test_calibration.py` (8,569 on Windows);
  `cd web && npm ci && npm run build`; in the app, open Process, switch Second mark through the three choices on a
  synthetic sheet and check the example crops and descriptions; test on samples.
- Expected results: same as Windows.
- Completion evidence:

## CHG-20261013-04 — Collapsible reading controls and everyday wording

- Status: Pending Mac verification.
- Shared change: Process, the sample test dialog and the drawer use `ReadingSettings.tsx` and
  `readingDisclosure.ts`: collapsed by default, `aria-expanded`/`aria-controls`, a summary of both choices,
  and one `localStorage` preference. Failed reads/writes keep the disclosure usable in memory.
- Example captions now say Counted, Left out or Shown to you; counts still use the reader-checked tables.
  The test dialog can test/save Second mark; Discard, Use defaults and Undo include that setting.
- Guide text and synthetic screenshots updated. No Python reading changes or Mac-specific files changed.
- Verify on Mac: `cd web && npm ci && npm test && npm run build`; open/close in Process, reopen the app,
  and check the same state in the sample test and drawer, including when storage is unavailable.
  Test/save Second mark and restore defaults on synthetic sheets.
- Windows evidence: 12 component tests, headless Edge across all three screens (including storage blocked),
  settings API Python suites and Guide content checks pass. Actual Mac verification remains pending.


## CHG-20261013-05 — The free demo asks for name, mobile and e-mail (GST and billing optional)

- Status: Pending Mac verification
- Source commits: `1391796`, `88f827b` (source), `17ac478` (UI build) on `launch`, 13 October 2026 (ADR-031).
- Windows/shared change: the "Start using CRATOR" dialog has a "Start your free demo" section: Your name, Mobile
  number and E-mail (required) and a collapsed "GST and billing details (optional)" section (GSTIN, billing name,
  billing address). Start free demo stays disabled until the required details are valid. `start_demo(terms,
  contact)` checks the contact (`src/licensing/contact.py`) and sends it to `/v1/demo/start`, which now requires it
  and stores it on the demo's key (migration 0006 adds the GSTIN and billing columns; deployed 13 October 2026).
- Behavioral contract: name 2–80 characters; e-mail with a domain; mobile 7–15 digits, optionally `+` and the
  country code; GSTIN optional, standard 15-character format, shown in capitals; billing address may have line
  breaks; the licence-key path needs none of these.
- Shared files changed: `src/licensing/{contact,manager}.py`, `agent/licence.py`, `web/src/api/licence.ts`,
  `web/src/components/Licence.tsx`, `web/src/styles/licence.css`, worker (`contact.ts`, `public.ts`, `admin.ts`,
  admin UI), `legal/*.md` (2026-10-4).
- Mac files likely affected: none. Shared Python and web only.
- Platform guards required: none.
- UI/docs/release impact: rebuild `web/`.
- Mac commands and tests: `python -m pytest -q tests/test_demo_contact.py tests/test_licence_manager.py`;
  `cd web && npm ci && npm run build`; open the first-run dialog and check the errors under each field and that
  Start free demo enables only when everything required is valid.
- Expected results: same as Windows.
- Risks and rollback: an older app cannot start a demo against the new server (`contact` required); none was
  published.
- Completion evidence:

## CHG-20261013-06 — The app's legal pages show the business details; production build split

- Status: Pending Mac verification
- Source commits: `aaa688a`, `29104af` (legal values), `6201223`, `1ef4a0a` (release build), `8a84435`
  (publish script) on `launch`, 13 October 2026.
- Windows/shared change: `tools/sync_legal.mjs` writes `web/src/legal/values.json` from `website/config.json`; the
  app fills `{{NAME}}` in its legal pages from it (Eleway, a venture of Dauren Princely Global Pvt Ltd; address,
  contacts, GSTIN, courts, support hours). A production build refuses blanks (`legal_preflight`). Production builds
  can compile unattended (`-Unsigned`) and be signed later with one passphrase prompt (`-SignPending`);
  `build/nuitka/Publish-CRATOR.ps1` signs, checks, uploads to GitHub and switches on the website download.
  Program files carry the company name Eleway; the installer's publisher is Eleway.
- Mac files likely affected: the Mac release build should also fill the legal values (run `node
  tools/sync_legal.mjs` before building) and use the publisher name Eleway.
- Platform guards required: none for the legal values; the publish script is Windows-only.
- Mac commands and tests: `python -m pytest -q tests/test_legal_values.py tests/test_nuitka_build.py`.
- Expected results: the legal pages show no `{{...}}` placeholders.
- Risks and rollback: none at runtime; values come from a checked-in JSON file.
- Completion evidence:

## CHG-20261016-01 — The 22 Mac text corrections are in the shared source

- Status: **Verified on the Mac (17 October 2026)**
- Source commits: `9aeda0a` (source), `ff3fbb8` (UI build) on `launch`, 16 October 2026.
- Windows/shared change: every `new` text of `macos/release/mac_text_patches.json` applied exactly (FINDINGS F13,
  F15, F18–F22): Mac licence requests send the macOS version and build; OMR CRATOR / macOS 14 wording; collapsed
  sidebar footer stacked and nav labels hidden visually only; dialogs and the lightbox move focus on Tab; the Mac
  key panel's environment-variable text; Evaluate writes no workbook when Excel is unticked.
- Behavioral contract: Windows behaves as before except the real fixes (F18, F19, F22; F20 now moves every Tab
  itself in all browsers). The Mac build now reports all 22 entries "already in the shared source"; the entries may
  be deleted from the JSON (its comment allows it) or kept as a check.
- Shared files changed: `agent/{api_eval,updater}.py`, `src/licensing/client.py`, `web/src/{App.tsx,
  components/{ImageLightbox,Updater}.tsx, pages/SettingsPage.tsx, styles/layout.css, ui/index.tsx}`, Guide chapters
  01 and 12; tests `tests/test_licence_os_info.py` and one in `tests/test_eval_round3.py`.
- Mac files likely affected: none (the staged copy is no longer corrected).
- Mac commands and tests: `python -m pytest -q tests/test_licence_os_info.py tests/test_eval_round3.py`; the Mac
  release build's `ui` gate.
- Expected results: the same as the published Mac 2.0.0, whose staged copy already had these texts.
- Risks and rollback: none beyond the Mac app's own; Windows: full suite 10,708 tests, 0 failures.
- Completion evidence: Mac build `ec168ca` (17 October): all 22 entries reported "already in the shared source"; 14 of
  14 gates incl. `ui` (WebKit + Chromium), samples identical on 1,023 sheets; full suite 10,698 passed (one Mac test
  updated in `3c498ec`). Production `a3ca2e2` published in v2.0.0. The JSON was emptied on 17 October because
  `179a4d8` reworked the F20 text (two entries no longer fitted).

## CHG-20261016-02 — Tab no longer stops at a closed section of a dialog

- Status: **Verified on the Mac (17 October 2026)**
- Source commits: `71f0b5d` (source), `e4fc176` (UI build) on `launch`, 16 October 2026.
- Windows/shared change: with the F20 focus handling, Chromium browsers stopped Tab in a dialog at a closed
  `<details>` (its fields report a layout box but cannot take focus): in "Start using CRATOR" after E-mail, in
  Open-source licences on every press, and the GST section and licence components could not be opened by
  keyboard. Now the content of a closed `<details>` in a dialog is `display: none` (`web/src/styles/components.css`)
  and the dialog summaries have `tabIndex={0}` (`Licence.tsx`, `OpenSourceLicences.tsx`). The F20 text is unchanged,
  so `mac_text_patches.json` still fits.
- Behavioral contract: Tab and Shift+Tab visit every control of a dialog, including section toggles; Enter on a
  toggle opens it and the next Tab enters its first field.
- Mac files likely affected: none. The published Mac 2.0.0 has the same code, so Chrome on a Mac should show the
  stop; in Safari the dialog's Tab handling skips the section toggles (both not checked on a Mac).
- Mac commands and tests: rebuild `web/`; in Safari (Tab and Option-Tab) and Chrome, Tab through "Start using
  CRATOR" and Settings → Open-source licences; open the GST section and a component from the keyboard.
- Expected results: as on Windows (headless Chromium, light and dark: 26 of 26 checks; the build before: 14 of 26).
- Risks and rollback: CSS and two attributes only; revert the two commits.
- Completion evidence: reproduced on the published Mac build in WebKit **and** Chromium (Tab stuck 34 of 40 at E-mail;
  Open-source licences on every press). Fixed build `ec168ca`: Tab never stands still in either dialog, Enter opens the
  GST section and a licence component and the next Tab enters them (new checks in the `ui` gate, which fail on the old
  build). Mac files of v2.0.0 replaced with `a3ca2e2` on 17 October.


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
