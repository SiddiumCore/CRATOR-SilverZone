---
type: reference
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-03
tags: [crator, reference/source]
---

# Source map

| Area | Canonical files |
| --- | --- |
| Version/identity | `agent/version.py` |
| Agent/API/orchestration | `agent/app.py` (run lifecycle, sessions, updater, `/system/paths`), `agent/run_server.py`, `agent/session_store.py`, `agent/jobs.py` |
| Generic API routers | `agent/api.py` (templates, calibration, runs, handwriting, jobs), `agent/api_drawer.py`, `agent/api_eval.py` (+ `agent/eval_worker.py`), `agent/api_design.py` (designer + print) |
| Updater | `agent/updater.py` |
| CPU budget | `agent/cpu_budget.py` |
| Generic engine | `src/generic/runner.py` (hybrid runner), `fields.py` (template model), `library.py`, `assemble.py` (values/issues), `runstore.py` (run record), `export.py`, `review.py` (test on samples, overlays), `calibrate.py`, `geometry.py`, `thumbnails.py` |
| Zones / ICR / handwriting | `src/generic/zones.py` (barcode/QR), `src/generic/icr.py` (boxed ICR), `src/generic/handwriting.py` (handwriting process: Gemini + offline pool), `src/generic/handwriting_local.py` (PP-OCR reader), `src/generic/models/` (+ `MODELS.md`), `src/tools/train_icr.py` (offline training tool) |
| Template drawer | `src/drawer/` (documents, align, markers, bubbles, codes) |
| Sheet designer | `src/design/` (model, layout, render, compile, presets, `build_presets`) |
| Evaluation | `src/scoring/` (config, engine, pipeline, excel_results, PDF report) |
| OMR core (unchanged reading) | `src/core.py`, `src/template.py`, `src/processors/CropOnMarkers.py` |
| Legacy runner | `src/entry.py`, `barcode_utils.py`, `src/contact_info.py`, `src/standalone_contact.py`, `src/contact_merge.py` |
| Access/JPG/file match | `src/tools/access_export.py`, `src/tools/jpg_compressor.py`, `src/tools/file_match.py` |
| Platform/IO helpers | `src/utils/cv_unicode.py` (unicode-safe imread/imwrite), `src/utils/pdfium_lock.py`, `src/utils/macos_metadata.py`, `src/utils/interaction.py` |
| Templates | `templates/library/<id>/` (built-ins), `templates/main/` (legacy) |
| React UI | `web/src/App.tsx` (shell), `web/src/pages/*`, `web/src/editor/*` (drawer), `web/src/designer/*`, `web/src/evaluate/*`, `web/src/components/*`, `web/src/ui/` (kit), `web/src/api/*`, `web/src/lib/*`, `web/src/styles/*` |
| Built local/Pages UI | `web/dist/`, `docs/` |
| Windows packaging | `CRATOR.spec`, `CRATORRunner.spec`, `agent/build_with_ui.bat`, cleanup/smoke scripts |
| Mac launcher/platform | `macos/launcher.py`, `macos/platform.py`, `macos/runtime_hook.py` |
| Mac Access | `macos/access_export/` |
| Mac packaging | `macos/CRATOR-macOS.spec`, `macos/build_app.sh`, `macos/verify_bundle.sh` |
| Handoffs | [[Current_Progress]], [[mac_updates]], [[macos/Mac_Progress|Mac Progress]], [[Full_History_progress_Do_Not_delete]] |

Before editing a shared signature, search every caller and platform test. Do not copy a single file whose new parameters depend on an unmerged caller/callee.
