# CRATOR macOS parity queue

Status: **Pending — generic platform (October 2026) needs Mac replication and verification**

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

## CHG-20261003-01 — New runtime dependencies and bundle contents

- Status: Pending Mac replication
- Windows/shared change: generic engine, drawer, designer, evaluation and ICR modules.
- Shared files changed: `requirements.txt`, `CRATOR.spec`, `CRATORRunner.spec` (reference for what to bundle).
- Mac files likely affected: `macos/requirements-macos.txt`, `macos/environment.yml`, `macos/CRATOR-macOS.spec`, `macos/verify_bundle.sh`.
- Exact symbols/logic to merge:
  - Add packages: `zxing-cpp>=2.2`, `XlsxWriter>=3.1`, `reportlab>=4.2`, `openpyxl>=3.1`, `pypdfium2>=4.30`; `onnxruntime>=1.20` (offline handwriting reader, see CHG-20261003-07).
  - Spec: `collect_submodules` for `src.generic`, `src.design`, `src.scoring`, `src.drawer`; `collect_data_files('reportlab')`, `collect_data_files('pypdfium2')`, `collect_dynamic_libs('pypdfium2_raw')` (libpdfium.dylib), `collect_dynamic_libs('zxingcpp')`; datas `templates/library/**` (built-ins) and `src/generic/models/**` (ICR models) when present; hidden import `matplotlib.backends.backend_agg`.
  - Do not exclude anything now used: no new torch/scipy/skimage dependency (`src/tools/train_icr.py` is an offline tool, not bundled).
- Mac commands and tests:
  - `python -c "import zxingcpp, xlsxwriter, reportlab, openpyxl, pypdfium2; print('ok')"` inside the bundle's Python (self-test path).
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
  - The frozen worker path (`--crator-worker`) must call `multiprocessing.freeze_support()` **before** anything else so spawned pool children (`--multiprocessing-fork` argv) start as children, not as a second app.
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

## CHG-20261003-06 — PDF fonts on macOS (designer and analysis report)

- Status: Pending Mac verification
- Windows/shared change: `src/design/fonts.py` and `src/scoring/report_pdf.py` fall back to installed TrueType fonts for non-Latin text; Mac candidates include `/System/Library/Fonts/Supplemental/Arial Unicode.ttf`, `Kohinoor.ttc` (Devanagari), `PingFang.ttc`.
- Mac commands and tests: design a sheet with a Hindi title and a Chinese text element; render the PDF; grade a batch with Hindi names and open the Analysis PDF.
- Expected results: glyphs render (no boxes); conjunct shaping is limited by reportlab (known).
- Completion evidence:

## CHG-20261003-07 — Offline ICR and local handwriting reader

- Status: Pending Mac verification
- Windows/shared change (ADR-013):
  - Boxed ICR (`kind: icr`): `src/generic/icr.py` `BoxedIcr`, three ~1.4 MB CNNs (`src/generic/models/icr_{digits,letters,alnum}.onnx`) on `cv2.dnn`, inside the OMR worker threads (one reader per thread).
  - Offline handwriting (`kind: handwriting`, `engine: "local"`, `charset` text|name|digits|email|alnum): `src/generic/handwriting_local.py` `LocalTextReader`, PP-OCRv6_small_rec ONNX (21 MB, `src/generic/models/ppocr/`) on **onnxruntime**, read in the handwriting process (`main.py --handwritingOnly --hwProcesses N`) by a spawn-context `ProcessPoolExecutor` (`handwriting.LocalZoneReader`).
  - `agent/cpu_budget.py` reserves `offline_handwriting_reserve` (2–8 processes) when a run reads offline zones; `agent/app.py start_run` passes it as `--hwProcesses`; a Gemini key is only required for Gemini zones.
  - Zones may extend 25% beyond the marker frame (`fields.ZONE_MARGIN`, `geometry.padded_rect`).
- Mac files likely affected: `macos/CRATOR.spec` (or the Mac spec equivalents), `macos/launcher.py` (worker path).
- Exact symbols/logic to merge:
  - Add `onnxruntime>=1.20` to the Mac requirements (arm64 wheels exist); spec: `collect_dynamic_libs('onnxruntime')` + `collect_submodules('onnxruntime.capi')` for BOTH the agent and the runner bundles (the agent reads offline zones in template tests); datas `src/generic/models/**` (incl. `ppocr/`).
  - The handwriting worker spawns child processes: the frozen worker path must call `multiprocessing.freeze_support()` first (same as CHG-02). `killpg` on Stop must also end the reader children.
  - `CRATOR_HW_PROCESSES` overrides the reader count; `--hwProcesses 0` reads in-process (diagnostic).
- Mac commands and tests: `pytest -q tests/test_icr_boxed.py tests/test_icr_real_sheet.py tests/test_icr_handwriting_local.py tests/test_handwriting_offline.py`; process the Silverzone samples with a template whose contact boxes are offline zones; press "Stop handwriting only" mid-run and check `pgrep -fl CRATOR`.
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
- Mac commands and tests: `pytest -q tests` (580 on Windows); open the drawer on an EBSR sheet and check the dashed frame with the boxes below it; open a run in Results and click the mobile-number zone.
- Expected results: tests pass; the shortcuts behave as on Windows; the review zooms to zones below the frame.
- Completion evidence:

## CHG-20261004-02 — In-app guide, review reasons, handwriting states, evaluate and designer fixes

- Status: Pending Mac verification
- Windows/shared change:
  - **Guide:** new `#/guide` screen (`web/src/guide/*`, lazy chunk with the chapters in `content/*.md` and screenshots in `shots/*.webp`); sidebar entry; F1 opens the current screen's chapter; "?" `GuideLink`s next to page titles. In the editors and Evaluate the guide opens in a new browser tab (`window.open` / `target="_blank"`).
  - **Offline handwriting reader:** word gaps and the dots/apostrophes/hyphens of names no longer lower a value's confidence (`handwriting_local.SEPARATORS`).
  - **Results:** status reasons, "Needs review because" list, filter tooltips, a "Wrong format" chip, chip counts count sheets; run summary `handwriting` block; `POST /api/runs/handwriting {again}`; Read / Continue / Retry / Read again states; "Back to …" from Evaluate.
  - **Evaluate:** one scoring choice per question (`config.normalize_config`), per-chip set delete, `outputDir` for graded files with `POST /api/eval/open`, `POST /api/eval/key-template`, Students state in the URL.
  - **Designer:** elements stay inside the marker area, markers at least 6 mm (older designs still open and print), stepper arrows, no printed "LOGO" placeholder, real-date check.
  - **Drawer:** one column per answer for Choice blocks, Shift/Ctrl+drag moves, offline handwriting by default (`GET /api/drawer/capabilities`), auto-detect numbering continues, unique duplicate names.
  - **Process/Tools/Settings:** elapsed time survives leaving the screen (`/sessions/active` `startedAt`); stopping compression is a "stopped" notice, not an error; the Windows Gemini-key wording is platform specific (`ProcessPage`, `SettingsPage`).
- Mac files likely affected: none (shared web UI and Python). The bundle must include the new web build, including the guide chunk and `web/src/guide/shots/*` assets.
- Exact symbols/logic to check on Mac:
  - **F1:** on Mac keyboards F1 may need Fn. The guide must also open from the sidebar, and Cmd is accepted where Ctrl is (Ctrl+K / `/` focus the guide search).
  - **New tab:** `window.open(..., "_blank", "noopener")` from the editors in Safari/Chrome; the source tab keeps its unsaved work.
  - **Settings and Process wording:** on macOS the Gemini key texts still say "Add it in Settings" (Keychain), not `gemini_config.json`.
  - **Print:** the guide's print styles in Safari (`@media print`).
- Mac commands and tests: `pytest -q tests`; open the guide, search "paper type", open a screenshot (lightbox), print a chapter to PDF; in Results open a flagged sheet under "Unclear handwriting".
- Expected results: tests pass; the guide renders all chapters with screenshots; Mac-specific Gemini wording is unchanged.
- Completion evidence:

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
