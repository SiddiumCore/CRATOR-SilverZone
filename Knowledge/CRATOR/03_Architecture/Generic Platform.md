---
type: architecture
status: current
platforms: [shared]
last_verified: 2026-10-04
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
| Results | `#/results`, `#/results?dir=…&q=…&col=…` | Recent runs; review grid with filters (needs attention, multi, unclear, duplicates…), sheet viewer that zooms to the clicked field, keyboard correction (J/K/V/Enter), edits audited, re-export. Deep links open a sheet zoomed to a column. |
| Evaluate | `#/evaluate?dir=…` | Answer key (sets, typing, paste, Excel import, master sheet), marking (presets, sections, partial schemes, adjustments), grades & ranking, dashboard (KPIs, distribution, grades, sections, item analysis, students with drill-down to the scan), Excel/CSV/PDF outputs. |
| Templates | `#/templates` | Library gallery (thumbnails, built-in/user, import/export/duplicate/delete, test). New → Draw on a scan or Design a sheet. |
| Drawer | `#/templates/draw`, `#/templates/edit/<id>` | Upload PDF/image, align (corner markers, photo+markers, page edges, none), draw bubble blocks (snap to the printed grid), barcode/QR/ICR/handwriting/image zones, auto-detect, test, save. |
| Designer | `#/templates/design[/<id>][?preset=]` | Design a printable sheet in mm (see ADR-017). |
| Print | `#/templates/print/<id>` | Blank sheets with serials or one sheet per list row; preview page N; PDF job. |
| Tools / Settings | `#/tools`, `#/settings` | JPG compression, file-name check; theme, defaults, Gemini key, templates folder. |
| Guide | `#/guide`, `#/guide?s=<section>`, `#/guide?q=<words>` | In-app user guide: 14 chapters (`web/src/guide/content/*.md`, format in `web/src/guide/parse.ts`) with screenshots (`web/src/guide/shots/*.webp`), instant search, deep links, print. F1 opens the current screen's chapter; "?" `GuideLink`s sit next to page titles. In the editors and an open Evaluate batch it opens in a new tab so unsaved work stays. Lazy chunk: no cost at start-up. |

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

| Router | Prefix | Highlights |
|---|---|---|
| `agent/app.py` | `/session/*`, `/health`, `/updater/*` | Run lifecycle (spawns `CRATORRunner`), JPG tools, updater, CPU budget (`/system/paths`). |
| `agent/api.py` | `/api` | Templates CRUD/validate/import/export/thumbnail, quick test (`/templates/test`), calibration, runs (open/list/summary/sheets/sheet/image/edit/export/open-path/handwriting), jobs, folder picker. |
| `agent/api_drawer.py` | `/api/drawer` | Draft upload, page images, align, propose, autodetect, snap, save. |
| `agent/api_eval.py` | `/api/eval` | Context, validate/save config, key template/import/master sheet, grading job, result, students, student. |
| `agent/api_design.py` | `/api/design`, `/api/print` | Schema, presets, start, layout+lint, preview PNG/PDF, save, assets; print data, plan, preview, start, open. |

Security: results folders must be in the run registry (`recent_runs.json`,
added when a run finishes or the user opens the folder) before any `/api/runs`
or `/api/eval` call touches them; print/open only opens PDFs this session made.
Heavy work runs in the thread pool or background jobs (`agent/jobs.py`).

## Engine pipeline per sheet (`src/generic/runner.py`)

1. `imread` grayscale → template preprocessors (CropOnMarkers / CropPage /
   FeatureBasedAlignment) with the transform tracked (`context["matrix"]`).
2. Bubble reading with the unchanged OMRChecker core (`read_omr_response`,
   `draw=False`, per-field stats).
3. Zones cut from the **original** scan through the inverse transform (they
   may extend 25% beyond the marker frame): barcodes/QR (zxing-cpp), boxed ICR,
   image crops. Handwriting zones are read by the separate handwriting process
   (`main.py --handwritingOnly`): Gemini requests and/or a pool of offline
   PP-OCRv6 reader processes (ADR-013).
4. `assemble_values` joins ID/name/date/numeric columns, validates patterns,
   produces issues and status.
5. Record appended to `sheets.jsonl`; outputs built from the run record.

## Data locations

| What | Where |
|---|---|
| Built-in templates | `<resource>/templates/library/<id>/` (read-only) |
| User templates | `%APPDATA%\CRATOR\templates` · `~/Library/Application Support/CRATOR/UserData/templates` · `CRATOR_USER_DATA` |
| Drawer drafts, design assets, print data lists | `<user data>/drafts`, `/design_assets`, `/print_data` (old drafts and lists are cleaned up) |
| Run registry | `<user data>/recent_runs.json` |
| Run record | `<output>/.crator/` (see ADR-014) |

## Decisions

- [[Knowledge/CRATOR/05_Decisions/ADR-011 - Generic Template Model and Library|ADR-011 — template model and library]]
- [[Knowledge/CRATOR/05_Decisions/ADR-012 - Hybrid Process and Thread Runner|ADR-012 — hybrid runner]]
- [[Knowledge/CRATOR/05_Decisions/ADR-013 - Zone Codes and ICR|ADR-013 — zone codes and ICR]]
- [[Knowledge/CRATOR/05_Decisions/ADR-014 - Run Record and Output Contract|ADR-014 — run record and outputs]]
- [[Knowledge/CRATOR/05_Decisions/ADR-015 - Template Drawer Vision|ADR-015 — template drawer vision]]
- [[Knowledge/CRATOR/05_Decisions/ADR-016 - Post Run Evaluation|ADR-016 — evaluation]]
- [[Knowledge/CRATOR/05_Decisions/ADR-017 - Sheet Designer and Printing|ADR-017 — designer and printing]]
- [[Knowledge/CRATOR/05_Decisions/ADR-018 - Sample Sheet Calibration|ADR-018 — calibration]]
