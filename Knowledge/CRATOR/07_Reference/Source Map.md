---
type: reference
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-23
tags: [crator, reference/source]
---

# Source map

| Area | Canonical files |
| --- | --- |
| Version/identity | `agent/version.py` |
| Runtime packaging paths | `src/runtime_paths.py` (PyInstaller/Nuitka detection; payload/resource roots; frozen Windows work/log/cache/settings; copy-once settings migration); `agent/config.py`, `agent/run_server.py` |
| Release integrity | `licensing/tools/build_integrity.py` (payload-relative final-byte inventory), existing `sign_release.py --manifest`; `src/licensing/integrity.py` (release signature, strict schema, hashes, extra code, background gate); `main.py` (independent runner preflight, exits 29/30); `tests/test_integrity.py` |
| Encrypted models | `licensing/tools/encrypt_models.py` (staging-only AES-GCM), `tools/write_build_info.py --model-key --output` and source `MODEL_KEY = None`; `src/generic/model_assets.py` (memory cache, authenticated bytes, preflight), ICR/PP-OCR loaders; `tests/test_model_assets.py` |
| Phase-6b validation | `tests/test_runtime_paths.py`, `tests/conftest.py` (deny live settings access), `tools/licensing/measure_phase6b.py` (synthetic 400 MiB verification and six-model decryption), `tools/check_readability.py` (changed-code readability) |
| Agent/API/orchestration | `agent/app.py` (run lifecycle, sessions, updater, Gemini settings, `/system/paths`, `terminate_child`/`terminate_tree`), `agent/run_server.py`, `agent/session_store.py`, `agent/jobs.py` (background jobs, process-tree cancel), `agent/registry.py` (run registry) |
| Generic API routers | `agent/api.py` (templates, calibration, runs, bulk edits, export selected, handwriting, jobs, folder picker), `agent/api_drawer.py`, `agent/api_eval.py` (+ `agent/eval_worker.py`), `agent/api_design.py` (designer + print) |
| Licence client and gates | `src/licensing/` (config, public keys, envelope, key format, fingerprint, store, clock, client, manager, messages), `agent/licence.py` (`/api/licence`, scan and batch gates), `main.py` (runner exits 23–28); `web/src/components/Licence.tsx`, `api/licence.ts`, `lib/licenceKey.ts`, Guide `14-licence.md` |
| Demo batches / protection / marks | `src/licensing/demo.py` (digest, ticket claim, sealed-batch verification), `manager.py` (reservation, pending seals, balance, conversion), `runtime.py` (verified process state and worker gates), `template_codec.py` (AES-GCM/HKDF), `template_conversion.py` (backup, verify, unlock), `marks.py` (corner placement, image and XLSX marks); `src/engine/template_documents.py` (shared form-preserving codec IO), `src/generic/runner.py` (ticket/journal), `handwriting.py` (recorded-image hashes), `src/scoring/checked_sheets.py` and `report_pdf.py` (marks) |
| Usage statistics / privacy | `src/licensing/usage.py` (schema names, per-day process merge, queue, exact wire bytes), `telemetry.py` (Python schema validator), `computer.py` (Windows/Mac facts), `metrics.py` (agent-only sink), `crashes.py` (exception hooks); `agent/usage.py` (`/api/usage`, preview, heartbeat, Guide and browser crash), `usage_events.py` (numeric operation summaries), counters in API/job/update boundaries; `web/src/components/Privacy.tsx`, `api/usage.ts`, Guide `15-privacy.md` |
| Legal texts / acceptance | Canonical `legal/*.md`; `tools/sync_legal.mjs`, `web/src/legal/`, `components/LegalPage.tsx`; `src/licensing/legal.py`, HMAC state and renewal in `manager.py`; `licensing/worker/src/acceptance.ts`, `public.ts`, migration `0004_acceptances.sql`, admin detail/export |
| Updater | `agent/updater.py` |
| CPU budget | `agent/cpu_budget.py` |
| Generic engine | `src/generic/runner.py` (hybrid runner), `fields.py` (template model), `library.py`, `assemble.py` (values/issues), `runstore.py` (run record), `export.py`, `review.py` (test on samples, overlays), `calibrate.py`, `geometry.py`, `thumbnails.py` |
| Zones / ICR / handwriting | `src/generic/zones.py` (barcode/QR), `src/generic/icr.py` (boxed ICR), `src/generic/handwriting.py` (handwriting process: Gemini + offline pool), `src/generic/handwriting_local.py` (PP-OCR reader), `src/generic/models/` (+ `MODELS.md`), `src/tools/train_icr.py` (offline training tool) |
| Template drawer | `src/drawer/` (documents, align, markers, bubbles incl. the marking-example rule, codes, `_grid`, `_detect`, `_imaging`) |
| Sheet designer | `src/design/` (model, layout, render, compile, presets, `build_presets`, `print_jobs`, `fonts` (non-Latin fallback), `symbols`) |
| Evaluation | `src/scoring/` (config, engine, keys (import, `stated`), pipeline (output folder, temp clean-up), excel_results, `report_pdf`) |
| Sheet engine (CRATOR's own, ADR-024) | `src/engine/` (`settings.py`, `labels.py`, `sheet.py` `SheetTemplate`, `steps.py` straightening steps, `marks.py` bubble reading, `imaging.py`), `src/log.py`, `src/events.py`, `src/generic/crop_check.py` |
| Olympiad contact path | `barcode_utils.py`, `src/contact_info.py`, `src/standalone_contact.py`, `src/contact_merge.py` |
| Access/JPG/file match | `src/tools/access_export.py`, `src/tools/jpg_compressor.py`, `src/tools/file_match.py` |
| Platform/IO helpers | `src/utils/cv_unicode.py` (unicode-safe imread/imwrite), `src/utils/pdfium_lock.py`, `src/utils/macos_metadata.py` |
| Templates | `templates/library/<id>/` (built-ins), `templates/main/` (legacy) |
| React UI | `web/src/App.tsx` (shell, sidebar, lazy Guide route, F1), `web/src/pages/*`, `web/src/editor/*` (drawer), `web/src/designer/*`, `web/src/evaluate/*`, `web/src/components/*` (incl. `ResultsBulk.tsx`, `ZoomableImage.tsx`, `ImageLightbox.tsx`, `defaults.ts`), `web/src/ui/` (kit: `index.tsx`, `TooltipLayer.tsx`, `workspace.tsx`), `web/src/api/*`, `web/src/lib/*` (incl. `saveQueue.ts`, `fieldOptions.ts`, `leaveGuard.ts`), `web/src/styles/*` |
| In-app Guide | `web/src/guide/GuidePage.tsx` (page, search box, print), `GuideLink.tsx` (main-bundle helpers: `guideHref`, `guideChapterFor`, `guideOpensInNewTab`, "?" link), `content.ts` (bundles chapters and screenshots), `parse.ts` (Markdown subset), `markdown.tsx` (renderer and in-app policy links), `search.ts`, `checks.ts` (dev-only content check), `content/NN-<id>.md` (16 chapters), `shots/*.webp` (71 screenshots); styles `web/src/styles/guide.css`. Authoring: [[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]] |
| Guide tooling | `tools/guide/` (synthetic demo generator, screenshot capture scripts, WebP conversion, offline content check) |
| Licensing validation | `tools/licensing/browser_phase2_TEST.cjs`, `browser_phase3_TEST.cjs`, `measure_phase3.py`; `tests/test_demo_batches.py`, `test_demo_templates.py`, `test_demo_marks.py`, `test_licence_worker_e2e.py` (isolated real Worker with TEST keys) |
| Phase-4 validation | `tests/test_usage.py`, `test_privacy_acceptance.py`, `telemetry_helpers.py`, `fixtures/licensing/telemetry_full_TEST.json`; `licensing/worker/test/phase4.test.ts`; `tools/licensing/browser_phase4_TEST.cjs` (36 screenshots, four theme/size combinations) |
| Test fixtures | `tests/fixtures/ebsr/` (blurred EBSR sheets for the drawer vision tests) |
| Built local/Pages UI | `web/dist/`, `docs/` |
| Windows packaging (2.0, Nuitka) | `build/nuitka/` (`make_build_env.ps1`, `build_release.ps1`, `Publish-CRATOR.ps1`, `README.md`), `tools/nuitka/` (`release_build.py` incl. `check_payload`, `release_gates.py`), `build/installer/crator.iss` (Inno Setup), `build/launcher/` (the root `CRATOR.exe` launcher: `crator_launcher.c`, `build_launcher.ps1`, the app icon `crator.ico` with `crator_launcher.rc` (since 2.1.0; same bytes as `web/public/icon.ico`), `launcher.lock.json` pinning the frozen binary, git-ignored `frozen/`; ADR-037). App icon files: `web/public/icon.ico` (Windows emblem, 10 sizes: app exes, browser tab), `web/public/icon.png` (macOS rounded tile, 1024: Mac `.icns`, apple-touch icon), `website/assets/favicon.ico` (website tab), `tools/release/` (publish checks), `agent/safe_cleanup.ps1`, `agent/smoke_release.ps1`, `agent/smoke_omr_release.ps1`. Retired 1.x PyInstaller files, kept but never used for a release: `CRATOR.spec`, `CRATORRunner.spec`, `agent/build_with_ui.bat` |
| Shop (Cashfree, GST invoices; closed) | `licensing/worker/src/shop.ts`, `shop-admin.ts`, `shop-validation.ts`, `invoices.ts`, `invoice-fonts.ts`; migration `0007_shop_orders.sql`; `website/src/buy-page.mjs`, `buy.mjs`, `shop-countries.mjs`; [[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices\|ADR-036]] |
| Mac launcher/platform | `macos/launcher.py`, `macos/platform.py`, the native launcher `macos/release/launcher/` (ADR-032) |
| Mac Access | `macos/access_export/` |
| Mac packaging (2.0, Nuitka) | `macos/release/` (`make_build_env.sh`, `build.sh`, `build_release_mac.py`, `sign_release.sh`, `feed.py`, `gates/`); `macos/PACKAGING.md` |
| Handoffs | [[Current_Progress]], [[mac_updates]], [[macos/Mac_Progress|Mac Progress]], [[Full_History_progress_Do_Not_delete]] |

Before editing a shared signature, search every caller and platform test. Do not copy a single file whose new parameters depend on an unmerged caller/callee.
