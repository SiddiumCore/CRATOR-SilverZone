---
type: reference
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, reference/source]
---

# Source map

| Area | Canonical files |
| --- | --- |
| Version/identity | `agent/version.py` |
| Agent/API/orchestration | `agent/app.py`, `agent/run_server.py`, `agent/session_store.py` |
| Updater | `agent/updater.py` |
| CPU budget | `agent/cpu_budget.py` |
| OMR entry/core | `src/entry.py`, `src/core.py` |
| Marker crop | `src/processors/CropOnMarkers.py` |
| Barcode | `barcode_utils.py` |
| Contact extraction | `src/contact_info.py`, `src/standalone_contact.py`, `src/contact_merge.py` |
| Access/JPG/file match | `src/tools/access_export.py`, `src/tools/jpg_compressor.py`, `src/tools/file_match.py` |
| Platform metadata | `src/utils/macos_metadata.py`, `src/utils/interaction.py` |
| Image/plotting | `src/utils/image.py`, lazy plotting paths in `src/core.py` |
| Template/marker | `templates/main/template.json`, `templates/main/omr_marker.jpg` |
| React/API | `web/src/App.tsx`, `web/src/pages/Run.tsx`, `web/src/api/agent.ts`, `web/src/styles.css` |
| Built local/Pages UI | `web/dist/`, `docs/` |
| Windows packaging | `CRATOR.spec`, `CRATORRunner.spec`, `agent/build_with_ui.bat`, cleanup/smoke scripts |
| Mac launcher/platform | `macos/launcher.py`, `macos/platform.py`, `macos/runtime_hook.py` |
| Mac Access | `macos/access_export/` |
| Mac packaging | `macos/CRATOR-macOS.spec`, `macos/build_app.sh`, `macos/verify_bundle.sh` |
| Handoffs | [[Current_Progress]], [[mac_updates]], [[macos/Mac_Progress|Mac Progress]], [[Full_History_progress_Do_Not_delete]] |

Before editing a shared signature, search every caller and platform test. Do not copy a single file whose new parameters depend on an unmerged caller/callee.

