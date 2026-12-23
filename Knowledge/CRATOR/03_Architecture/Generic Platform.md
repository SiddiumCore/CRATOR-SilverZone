---
type: architecture
status: current
platforms: [shared]
last_verified: 2026-10-07
tags: [crator, architecture, generic]
---

# Generic platform

CRATOR reads any OMR sheet described by a template from the library, lets a
reviewer correct results next to the scan, grades the batch, and designs and
prints new sheets. This note is the map; decisions live in the linked ADRs.

## Screens (web UI, hash routes)

| Screen | Route | Purpose |
|---|---|---|
| Process | `#/process` | Pick template + scans folder + output folder, test on sample sheets (with calibration), run, see live rate/ETA, open results. Handwriting (Gemini and/or offline zones) optional. |
| Results | `#/results`, `#/results?dir=…&filter=…&q=…&col=…&back=…&backLabel=…` | Recent runs; review grid with filter chips (Needs attention, Errors, Multiple marks, Unclear marks, Unclear handwriting, Incomplete IDs, Wrong format, Codes not read, Duplicate IDs, Required blanks, Edited; counts count sheets; an issue filter zooms to that issue), status reasons and a "Needs review because" list, sheet viewer that zooms to the clicked field (zones outside the marker frame included), keyboard correction (J/K/V/Enter), instant edits, multi-select bulk actions (verify, mark not verified, set value, export selected, copy file names, revert corrections; each with Undo), edits audited, re-export. Handwriting commands: Read handwriting / Continue reading handwriting (n left) / Retry handwriting (n) / Read handwriting again…, Stop reading, re-attach to a running reading. `back` (only `#/evaluate…` targets) + `backLabel` show "Back to <student>". |
| Evaluate | `#/evaluate?dir=…` (+ `tab`, `student`, `sq`, `sf`, `sp`) | Answer key (sets, typing, paste, Excel import merged per field, master sheet, Excel template of the on-screen key), marking (presets, sections, partial schemes, one scoring choice per question), grades & ranking, dashboard (KPIs, distribution, grades, sections, item analysis, students with drill-down to the scan), Excel/CSV/PDF outputs in the results folder or a chosen output folder. |
| Templates | `#/templates` | Library gallery (thumbnails, built-in/user, click to use for processing, import/export/duplicate/delete, test, Open my templates folder). New → "Draw on a scanned template" or "Design a new template". |
| Drawer | `#/templates/draw`, `#/templates/edit/<id>` | Upload PDF/image, align (corner markers, photo+markers, page edges, none), draw bubble blocks (snap to the printed grid), barcode/QR/ICR/handwriting/image zones, auto-detect, test, save. |
| Designer | `#/templates/design[/<id>][?preset=]` | Design a printable sheet in mm (see ADR-017). |
| Print | `#/templates/print/<id>` | Blank sheets with serials or one sheet per list row; preview page N; PDF job. |
| Tools / Settings | `#/tools`, `#/settings` | JPG compression, file-name check; theme, processing defaults, Gemini (Windows: shows the `gemini_config.json` path it reads, never the key; macOS: Keychain add/replace/remove), user templates folder with Open folder. |
| Guide | `#/guide`, `#/guide?s=<section>`, `#/guide?q=<words>` | In-app user guide: 14 chapters (`web/src/guide/content/*.md`; format: [[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]]) with 65 screenshots (`web/src/guide/shots/*.webp`), instant search, deep links, print. F1 opens the current screen's chapter; "?" `GuideLink`s sit next to page titles. In the editors and an open Evaluate batch it opens in a new tab so unsaved work stays. Lazy chunk: no cost at start-up ([[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020]]). |

UI stack: React 18 + Vite + TypeScript, custom CSS tokens (`web/src/styles/tokens.css`,
light and dark), Geist fonts, Phosphor icons. Shared UI kit in `web/src/ui`:
- `TooltipLayer`: one delayed portal tooltip driven by `data-tip`, `data-tip-key`, `data-tip-desc` and `data-tip-side`.
- `Menu`: rendered in a portal, never clipped.
- `DefaultsButton`: "Use defaults".
- `Dialog`: a control marked `data-autofocus` gets the first focus (confirm dialogs: the confirm button, or Cancel when the action is destructive); focus returns to the opener.
- `ui/workspace.tsx`: the editor workspace shared by the drawer and the designer (`ToolRail`, `LayerRow`, `PanelSplit`, `ShortcutsDialog`, `snapRect` smart guides; styles in `styles/workspace.css`).

Development switches (loopback only):
- `?agent=<port>` in the page URL points the UI at another agent port.
- `CRATOR_DEV_ORIGINS` lets an agent accept a dev page's origin. This allows parallel UI testing with Vite.
A dropped agent connection shows a reconnecting overlay (work is never unmounted);
editors with unsaved work use `lib/leaveGuard.ts`.

## Agent API (FastAPI, 127.0.0.1:5757)

Enumerated from the routers (exact payloads: the source; `agent/app.py`
mounts the four generic routers on the same app).

| Router | Prefix | Routes |
|---|---|---|
| `agent/app.py` | none | `GET /health` (appId, version); `GET/PUT/DELETE /gemini/settings` (`GET` returns `configured`, `source`, `model` and `configPath`: the Windows `gemini_config.json` path, `null` on macOS; never the key); `POST /shutdown`; `GET /updater/status`, `POST /updater/check`, `POST /updater/install`; `GET /system/paths` (default paths, platform, CPU budget); `GET /sessions/active` (running sessions incl. `startedAt`, so Process keeps its elapsed time); `POST /session`, `GET/DELETE /session/{id}`, `POST /session/{id}/run`, `GET …/status`, `POST …/stop`, `POST …/contact/stop` (Stop handwriting only), `GET …/logs/tail`, `GET …/logs/stream` (the UI reads it only as a bounded fallback for an older agent without `logs/tail`, ADR-010), `POST …/open_output`, `POST …/pick_input_dir`, `POST …/pick_output_dir`, `POST …/file_match/run`, `POST …/compress/start`, `GET …/compress/status`, `POST …/compress/stop`, `POST …/open_template`; legacy `GET/POST /templates`, `POST /templates/preview`, Mac-only `POST /templates/open_folder` (404 on Windows; no longer called by the UI). |
| `agent/api.py` | `/api` | `GET /meta`; templates: `GET /templates`, `GET /templates/{id}`, `…/thumbnail`, `…/reference`, `…/reference-full` (scan around the frame, 404 when absent), `…/asset/{name}`, `…/export`, `POST /templates/validate`, `POST /templates` (save; with `baseRevision` a template saved elsewhere since answers 409 `template_changed`, ADR-058), `POST /templates/{id}/duplicate`, `DELETE /templates/{id}`, `POST /templates/import` (`onExisting` keep / ask / replace: 409 `template_exists`, Replace keeps the id and backs up to `template-backups`), `POST /templates/{id}/assets`, `POST /templates/open-user-folder`; quick test and calibration: `POST /files/sample`, `POST /templates/calibrate/auto`, `POST /templates/{id}/calibrate`, `POST /templates/test`; runs: `GET /runs`, `POST /runs/open`, `GET /runs/peek`, `POST /runs/forget`, `GET /runs/summary` (incl. the `handwriting` block and `resultColumns`), `POST /runs/columns` (Column order: `layout`, `titles`, `hidden`, `template`), `GET /runs/template-columns` (the batch's columns as its template arranges them now, ADR-058), `GET /runs/sheets`, `GET /runs/sheet`, `GET /runs/sheet/image` (`extent=1`: outside the frame), `POST /runs/sheet/edit`, `POST /runs/sheets/bulk` (verify/unverify/set/revert/undo), `GET /runs/sheets/files` (file names of a filter), `POST /runs/export-selected`, `POST /runs/export`, `POST /runs/open-path`, `POST /runs/handwriting` (`again`), `GET /runs/handwriting/job` (re-attach); `GET /jobs/{id}`, `POST /jobs/{id}/cancel`; `POST /pick/folder`. |
| `agent/api_drawer.py` | `/api/drawer` | `GET /capabilities` (`offlineHandwriting`), `POST /document`, `GET /{draft}/page/{index}`, `GET /{draft}/reference`, `GET /{draft}/reference-full`, `POST /{draft}/align`, `POST /propose`, `POST /autodetect`, `POST /snap`, `POST /save`. |
| `agent/api_eval.py` | `/api/eval` | `GET /context`, `POST /validate`, `POST /config`, `GET /key-template` (saved key), `POST /key-template` (on-screen key), `POST /key-import` (returns `stated` per question), `POST /key-from-sheet`, `POST /run` (grading job; `outputDir`), `GET /job` (re-attach), `POST /open` (only paths recorded in `evaluation_summary.json`), `GET /result`, `GET /students`, `GET /student`. |
| `agent/api_design.py` | `/api` | `GET /design/schema`, `GET /design/presets`, `GET /design/start`, `POST /design/layout` (layout + lint), `POST /design/preview` (PNG), `POST /design/pdf` (`filename*` name), `POST /design/save`, `POST /design/asset`, `GET /design/asset/{name}`; `POST /print/data`, `GET /print/row`, `POST /print/plan`, `POST /print/preview` (`blank`: blank sheets preview as printed), `POST /print/start`, `POST /print/open`. |

Security: results folders must be in the run registry (`recent_runs.json`,
added when a run finishes or the user opens the folder) before any `/api/runs`
or `/api/eval` call touches them; print/open only opens PDFs this session made.
Heavy work runs in the thread pool or background jobs (`agent/jobs.py`).

## Engine pipeline per sheet (`src/generic/runner.py`)

1. `imread` grayscale → `SheetTemplate.straighten` (CRATOR's own engine,
   `src/engine`, ADR-024): the template's steps (CropOnMarkers / CropPage /
   FeatureBasedAlignment / filters) give the page, the scan→page matrix and the
   marker centres (`Straightened`). One template per process, shared by its
   threads. `runner.straighten_checked` then checks the frame (ADR-035, ADR-041) and
   compares the page with the template's picture as it is and turned 180 degrees: a
   sheet scanned upside down is straightened again from the scan turned, and the
   turn is folded into the matrix, so every later cut from the scan is upright
   (`src/generic/orientation.py`, ADR-063; `"turned": 1` in its record).
   A page that matches neither way is asked for the template's bubbles; a sheet of
   another form is an error (`src/generic/form_check.py`, ADR-073). These checks are
   `SheetProcessor.align`, which the look before a run also uses (`form_look.py`).
2. Bubble reading by `SheetTemplate.read` (`src/engine/marks.py`, per-field
   stats). With Second mark **Decide** (in-house edition default) rows the ordinary reader does not settle are
   answered by `src/engine/decide.py` ([[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]], [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]); their stats carry a seventh value, `decided`.
3. Zones cut from the **original** scan through the inverse transform (they
   may extend beyond the marker frame by up to `fields.ZONE_MARGIN` = 0.5, half
   the page width/height): barcodes/QR (zxing-cpp), boxed ICR,
   image crops. Handwriting zones are read by the separate handwriting process
   (`main.py --handwritingOnly`): Gemini requests and/or a pool of offline
   PP-OCRv6 reader processes (ADR-013).
4. `assemble_values` joins ID/name/date/numeric columns, validates patterns,
   produces issues and status.
5. Record appended to `sheets.jsonl`; outputs built from the run record.
6. SilverZone: after a run that ended done, the scans read move to `Processed_files` and those not read to
   `Error_files` (`src/generic/scan_moves.py`, `agent/file_moves.py`, ADR-057). `sheets.jsonl` keeps where each sheet
   was scanned (the key of every reading and edit, and what File Path shows); code that opens a scan of a processed
   batch asks `src/generic/sheet_files.py` where it is now. Listings of a scans folder skip those folders
   (`run_hooks.skip_dir_for` answers `sheet_files.skip_rule()`); the move starts from the run's last act,
   `agent/run_end.py` (ADR-056).

## Data locations

| What | Where |
|---|---|
| Built-in templates | `<resource>/templates/library/<id>/` (read-only) |
| User templates | `%APPDATA%\CRATOR\templates` · `~/Library/Application Support/CRATOR/UserData/templates` · `CRATOR_USER_DATA` |
| Drawer drafts, design assets, print data lists | `<user data>/drafts`, `/design_assets`, `/print_data` (old drafts and lists are cleaned up) |
| Run registry | `<local data>/recent_runs.json`; copy once from the old user-data file if missing |
| PC data on Windows | `%LOCALAPPDATA%\CRATOR`: `agent_work/`, `logs/`, `cache/`, `licence/`, `updates/`; `CRATOR_LOCAL_DATA`, then `CRATOR_USER_DATA`, override this root |
| Run record | `<output>/.crator/` (see ADR-014); SilverZone: `<output>/Batches/<batch>/.crator/`, its move record in `moves/` (ADR-057) |
| Moves not finished (resumed at start) | `<local data>/file_moves.json` (ADR-057) |

## Decisions

- [[Knowledge/CRATOR/05_Decisions/ADR-011 - Generic Template Model and Library|ADR-011 — template model and library]]
- [[Knowledge/CRATOR/05_Decisions/ADR-012 - Hybrid Process and Thread Runner|ADR-012 — hybrid runner]]
- [[Knowledge/CRATOR/05_Decisions/ADR-013 - Zone Codes and ICR|ADR-013 — zone codes and ICR]]
- [[Knowledge/CRATOR/05_Decisions/ADR-014 - Run Record and Output Contract|ADR-014 — run record and outputs]]
- [[Knowledge/CRATOR/05_Decisions/ADR-015 - Template Drawer Vision|ADR-015 — template drawer vision]]
- [[Knowledge/CRATOR/05_Decisions/ADR-016 - Post Run Evaluation|ADR-016 — evaluation]]
- [[Knowledge/CRATOR/05_Decisions/ADR-017 - Sheet Designer and Printing|ADR-017 — designer and printing]]
- [[Knowledge/CRATOR/05_Decisions/ADR-018 - Sample Sheet Calibration|ADR-018 — calibration]]
- [[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020 — in-app Guide]]

## Licence checks (phase 2)

`create_app()` starts one background `LicenceManager` when enforcement is on.
`agent/licence.py` serves `GET /api/licence`, `POST /api/licence/activate`,
`/deactivate`, `/refresh`, `/file`, and `GET /api/licence/offline-request`.
Existing origin checks cover writes. One helper gates `/session/{id}/run`,
`/api/runs/handwriting` and `/api/eval/run`; denial is a 403 with a stable code
and a safe message. Other reading/review/design/export routes stay available.
`main.py` independently verifies local permission before scanning (exit 23),
without network calls. Both processes find files in `<local data>/licence/` (Local AppData on Windows).
See [[Knowledge/CRATOR/05_Decisions/ADR-025 - Licensing and Demo|ADR-025]].
