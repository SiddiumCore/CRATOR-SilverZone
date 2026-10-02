# CRATOR current handoff

Last updated: 17 September 2026  
Canonical release-candidate version: `1.1.2`  
Source state: Windows and macOS `v1.1.2` candidates verified; publication pending  
Application identity: `crator-omr` / `CRATOR`

Read this file first when continuing the project. It contains the current design, required behavior, release contract, and owner decisions. `Full_History_progress_Do_Not_delete.md` is the preserved detailed archive; consult it only when investigating an old decision. Do not append repetitive session logs here—edit the relevant current section instead.

## Current release state

- The owner accepted the 17 September shared implementation and authorized
  `v1.1.2`. Both platform candidates are now built and verified. No GitHub
  release or Pages publication has been performed yet.
- Verified Windows candidate: `dist/CRATOR.zip`
- Size: `212,365,195` bytes
- SHA-256: `78C0204969EBD21B4389819B10E0A39FB93AE125EF49906D1234FD831F68D739`
- ZIP roots are exactly `CRATOR.exe`, `CRATOR_Files/`, and
  `update-manifest.json`.
- Verified Mac stable candidate:
  `macos/dist/CRATOR-macOS-arm64.zip` on the Mac workspace.
- Mac size: `153,249,402` bytes
- Mac SHA-256:
  `F886AEDDCF845A5D4D1E121A6BB9233B98EFA41969FADEA7976FCC4F5CE9E8DE`
- The versioned `CRATOR-macOS-1.1.2-arm64.zip` is byte-identical to the stable
  Mac ZIP. Both integrity checks and clean extraction passed.
- The Mac bundle is Apple-silicon only and requires macOS 26.0. Strict local
  codesign verification passes, but the signature is ad-hoc, Gatekeeper rejects
  it, and it is not notarized or stapled. These are disclosed distribution
  limitations, not unreported passes.
- `web/dist/` and `docs/` are byte-identical. Their active assets are
  `index-4z1FiQMs.js` and `index-TQ4iD48S.css`. The complete `docs/` build still
  needs committing/uploading with the release; local verification does not
  publish GitHub Pages. The Mac build independently reported its `web/dist`,
  `docs`, and bundled UI as byte-identical with no stale hashed assets.

## What CRATOR is

CRATOR is a local Windows and macOS OMR application with a React browser UI and
a Python/FastAPI agent on `127.0.0.1:5757`. The Windows distributable has two
executables:

- `CRATOR.exe`: starts the local agent, serves the UI, opens the browser, manages jobs, and handles updates.
- `CRATOR_Files/CRATORRunner.exe`: performs OMR, Gemini contact extraction, and supporting worker operations without requiring a Python installation.

The Mac distributable is `CRATOR.app`. Packaged workers re-enter the same signed
executable with `--crator-worker`; writable resources live in Application
Support, credentials in Keychain, and Access output uses bundled Java/Jackcess.

The UI can run these user-selectable tools:

- OMR processing to CSV and Microsoft Access.
- Gemini contact extraction, together with OMR or as a standalone workflow for previously processed images/CSV data.
- JPG compression.
- Input-file matching/inspection.

## Current user-facing behavior

### Workflow UI

- Step 1 selects programs. Gemini contact extraction is selected by default; turning it off leaves its four output columns blank.
- Step 2 selects input/output folders. OMR images may also serve as JPG input when requested.
- Step 1 and Step 2 start expanded and may be collapsed. When collapsed, clicking anywhere on the step header expands them; collapsing is done with the header toggle.
- The green border is only a suggested-next-action indicator. It begins at Step 1, moves with selections, reaches processing when required folders are ready, and returns to Step 1 after completion. It never blocks manual navigation.
- The old visible “Step 3” label and its collapse control were removed.
- OMR cards/output controls appear only when OMR is selected. JPG cards and “Open JPG output” appear only when JPG compression is selected. Gemini progress appears only when extraction is selected.
- Gemini request concurrency is in Advanced settings and is visible when Gemini extraction is selected.
- Windows shows no Gemini-key editor; it continues to use `gemini_config.json`.
  macOS alone shows Keychain create/replace/remove controls and the Mac-only
  **Open Templates Folder** action.
- The UI shows the detected logical-processor count, reserved workload allowance, and allowed OMR worker range.
- The header shows the installed version and the updater action.
- When the agent is offline, the web page shows separate Windows and macOS
  download buttons. The current Mac download is explicitly Apple silicon,
  macOS 26+.
- Progress cards and top-level error notices are the normal live view. Logs are
  not streamed, replayed, or buffered in the browser while collapsed. **Show
  recent logs** requests one labeled tail of at most 20 OMR/Gemini/JPG lines;
  **Refresh recent logs** replaces that snapshot. Diagnostic files remain on
  disk for progress parsing and troubleshooting.

### OMR rules

- The live production template is `templates/main/template.json`; the production marker is `templates/main/omr_marker.jpg`.
- The current marker scale is `sheetToMarkerWidthRatio: 18`. This is deliberate calibration for the physical marker size on the current form. It was not the cause of the old `Input_2.jpeg` fallback.
- The former `Input_2.jpeg` “Default template” result came from crop acceptance rejecting a valid marker crop because of page brightness/content. The acceptance logic was corrected. Do not restore that brightness-based rejection.
- `setLayout` is a diagnostic/layout operation only. Normal marker-based processing must work without asking the user to use it.
- Light/two-stroke marks use the bounded thin-stroke fallback only within the printed bubble-center region for the bubble currently being evaluated. It must not interpret arbitrary light lines elsewhere on the sheet or transfer a line to a different answer.
- Both bundled sample sheets in `inputs/` must resolve to template `Main` and populate all 50 `F001`–`F050` answer fields.
- The main output schema currently has 65 columns. The four final columns are, in order: `Parent_Name`, `Mobile_No`, `Email`, and `Whatsapp_Username`.
- CSV identifiers remain textual, and Access export must preserve the same values/schema rather than coercing identifiers into unwanted numeric forms.
- The normal OMR result is valid even when Gemini is disabled or partially fails.

### Gemini contact extraction

- Only the lower contact-information band is aligned/cropped and sent to Gemini, reducing image usage and request cost.
- The configured model is `gemini-3.1-flash-lite`.
- Gemini extracts `Parent_Name`, `Mobile_No`, `Email`, and `Whatsapp_Username` as structured data.
- Extraction works in two modes:
  - combined with a new OMR run;
  - standalone against existing sheets/results, independent of OMR processing.
- In combined mode, the agent starts OMR and Gemini as separate, equal-priority runner processes. OMR never waits for Gemini requests. Each process reports its own progress, and a finalizer merges results once both have ended.
- Gemini failures are per sheet. Successful sheets are retained; failed/skipped sheets get blank contact columns; final CSV and Access output must still be created.
- Gemini progress must remain visible even when its speed differs from OMR. The UI reports waiting/cropping/requests/finalizing as well as completed, remaining, and failed/skipped counts.
- Standalone extraction uses checkpoint/resume behavior so completed Gemini work is not unnecessarily repeated after interruption.
- Request concurrency is independent of OMR CPU worker count and is clamped to the supported range `1`–`16`.
- On Windows, runtime credentials come from root `gemini_config.json` in
  source/development and `CRATOR_Files/gemini_config.json` in the package. The
  Windows UI does not expose or edit the key, and the config file takes
  precedence over any legacy Credential Manager entry.
- On macOS, environment credentials have highest priority, followed by the
  login Keychain; the packaged JSON seed is deliberately blank. Keychain
  controls appear only in the Mac UI.
- Owner decision for Windows only: every freshly distributed Windows ZIP must
  contain the real current `gemini_config.json`, including its key. The owner
  rotates it daily and explicitly does not want this choice second-guessed.
  The Mac bundle is the explicit exception: it must contain only the exact
  blank seed and use environment/Keychain credentials. Never print the key in
  logs, chat, hashes-with-values, or audit output.

### CPU/work scheduling

- `agent/cpu_budget.py` calculates the logical-processor budget at runtime.
- JPG compression reserves its known four-worker workload when enabled.
- The budget also leaves headroom for Gemini crop/alignment and the local agent/system, then gives the remaining safe range to OMR. The goal is useful OMR parallelism without starving the other selected work.
- These are scheduling/headroom calculations, not Windows “blocked cores” or CPU affinity. Do not lower Gemini process priority.
- The server clamps submitted thread counts, so the UI cannot bypass the computed safe limit.

## Updater contract

The updater is implemented in `agent/updater.py` and exposed through
`agent/app.py`. Windows checks the latest stable release from `SiddiumCore/OMR`
and accepts only the exact asset name `CRATOR.zip`.

Required checks include:

- stable, non-draft, non-prerelease GitHub Release;
- strict three-part semantic tag newer than the installed version;
- approved HTTPS GitHub API/download hosts;
- exact asset name and exactly one matching asset;
- declared size, streamed size, and GitHub SHA-256 digest agreement;
- archive entry-count, expansion-size, compression-ratio, path traversal, absolute/drive path, malformed path, and symlink checks;
- package-root and `update-manifest.json` identity/version/managed-file validation;
- staged replacement, exact-version health check, and rollback/restart of the old installation on failure.

Update checks and installation are blocked while CRATOR work is active. The UI updater dialog is intentionally blocking while an update is running and now reports:

- download byte count and percentage;
- verification/preparation;
- installation and restart;
- success, failure, or rollback.

`/updater/status` stays responsive during downloads because updater operation locking and short status locking are separate. Terminal success/rollback state is persisted atomically under the per-user update directory so the reconnected UI can show the outcome after restart. Failure to write UI status is best-effort and must never prevent rollback.

Managed files in the current Windows manifest are:

- `CRATOR.exe`
- `CRATOR_Files/CRATORRunner.exe`
- `CRATOR_Files/ui`
- `CRATOR_Files/templates`
- `update-manifest.json`

`CRATOR_Files/gemini_config.json` is a seeded, unmanaged file. Fresh extraction receives the config included in the ZIP, but an in-app update preserves the installed user's existing config/key.

Versions before the updater-enabled release need one manual ZIP replacement.
Users on updater-enabled `v1.1.0` or `v1.1.1` can install `v1.1.2` from the UI
after `v1.1.2` is published correctly.

macOS uses a separate assisted update contract because a signed `.app` bundle,
its required symlinks, Gatekeeper, and installation permissions are not
compatible with the Windows file-replacement helper. It selects the exact asset
`CRATOR-macOS-arm64.zip`, verifies GitHub's declared size and SHA-256 during
download, atomically saves a versioned copy to `~/Downloads`, and opens it. The
user then quits CRATOR, extracts it, and replaces `CRATOR.app`. The known-good
running app is never modified. The packaged Mac verified current-version checks,
busy-work rejection, asset selection, failure state, and unchanged-app behavior;
unit/integration tests cover verified download, open-result reporting, and
terminal-state persistence. A true newer-version download/open/manual-replacement
cycle was not run because no newer release or private test channel was published.
Fully automatic Mac replacement should use Sparkle 2 after Developer ID
signing/notarization is established.

Every future latest stable shared-version GitHub Release must contain both
fixed-name assets: `CRATOR.zip` and `CRATOR-macOS-arm64.zip`. If either platform
is not ready, do not publish that shared tag as latest.

## Important source map

- `agent/version.py` — canonical app ID/name/version. Bump here before every newer release.
- `agent/run_server.py` — packaged agent entry point, local server/browser startup.
- `agent/app.py` — FastAPI routes, path validation, job orchestration, child processes, progress, shutdown, and UI serving.
- `agent/updater.py` — release discovery, validation, installation helper, health check, rollback, and manifest builder.
- `agent/cpu_budget.py` — processor detection, reservations, and OMR thread clamping.
- `agent/session_store.py` — per-session working state.
- `src/entry.py` — primary OMR runner and progress emission.
- `src/core.py` — bubble measurement/detection, including the bounded thin-stroke fallback.
- `src/processors/CropOnMarkers.py` — marker alignment/crop behavior.
- `src/contact_info.py` — contact crop and Gemini extraction.
- `src/standalone_contact.py` — standalone contact workflow/checkpointing.
- `src/contact_merge.py` — contact-to-OMR result merging.
- `src/tools/access_export.py` — Access output.
- `src/tools/jpg_compressor.py` and `src/tools/file_match.py` — optional tools.
- `templates/main/` — the single current production template and marker.
- `web/src/App.tsx`, `web/src/api/agent.ts`, `web/src/styles.css` — current UI, API types/client, and styling.
- `docs/` — GitHub Pages remote UI. It must be synchronized from the same `web/dist/` build whenever the UI changes.
- `CRATOR.spec` and `CRATORRunner.spec` — PyInstaller builds.
- `agent/build_with_ui.bat` — canonical release build.
- `agent/safe_cleanup.ps1` — mandatory bounded generated-file cleanup.
- `agent/smoke_release.ps1` — packaged agent/UI/updater/config smoke test.
- `agent/smoke_omr_release.ps1` — packaged two-sheet CSV/Access OMR smoke test.
- `Updater.md` — detailed reusable updater design inherited from ZODO; CRATOR-specific current truth is this file and CRATOR source.
- `macos/` — Mac launcher/platform adapter, PyInstaller spec, Java Access
  helper, build/verifier scripts, Mac tests, packaging docs, and verified Mac
  progress evidence.
- `mac_updates.md` — temporary detailed queue for changes not yet replicated
  and verified on a real Mac. It currently has no pending parity items because
  the actual-Mac `v1.1.2` gate passed.
- `Knowledge/CRATOR/CRATOR.md` — Obsidian home for durable architecture,
  decisions, challenges/solutions, owner rules, and reusable runbooks.
- `.gitignore` — keeps caches, generated packages, Mac build products/Finder
  metadata, local Obsidian state, outputs, and the loose owner key out of source
  commits; release ZIPs are attached through GitHub Releases instead.

## Security and compatibility invariants

- Bind only to loopback by default. Browser API calls are origin-checked; keep the permitted local/GitHub Pages origins and existing CORS protections.
- Validate chosen input/output paths and never allow an output folder to equal or sit inside its input folder.
- Folder selection must use the current local-agent picker/path APIs; do not reintroduce Tkinter dialogs.
- Never recursively delete a computed path without resolving it and proving it is inside the intended workspace or owned temporary prefix.
- Preserve user inputs, outputs, templates, configs, docs, samples, dependencies, release ZIPs, and historical notes during cleanup.
- The Windows package is unsigned, so SmartScreen may warn.
- Keep `CRATOR_Files` beside `CRATOR.exe`; moving only the EXE breaks the application.
- Windows Access creation uses the existing Access/ACE route. macOS uses the
  bundled Java 17/Jackcess helper. Both publish atomically; a failed export must
  be reported honestly and must not corrupt the CSV or a prior valid database.

## Required release practice

### 1. Choose a version

- Check the public latest stable GitHub Release first.
- Set a strictly newer `X.Y.Z` in `agent/version.py`.
- Do not reuse a published tag/version for different bytes.

### 2. Safe cleanup — mandatory before every EXE/ZIP build

Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\agent\safe_cleanup.ps1
```

This script resolves and bounds every deletion to the workspace, refuses to run while CRATOR owns port 5757, and removes only reproducible build/cache/log artifacts plus unneeded Finder/AppleDouble transfer metadata. It deliberately preserves the previous `dist/CRATOR.zip` until the new build reaches the packaging step, all Windows and Mac release artifacts (including `.app` bundles), inputs, outputs, templates, configs, docs, samples, history, runtimes, and dependency trees. Never let cleanup recurse into a verified `macos/dist/CRATOR.app`.

After intentionally running the broad upstream sample suite, add
`-RemoveKnownTestOutputs` to remove only its three deterministic output paths
(`outputs/answer-key`, `outputs/community`, and `outputs/src/tests`). This switch
is off by default so ordinary cleanup never guesses about user output.

`agent/build_with_ui.bat` calls this cleanup automatically as step `0/5`. Keep that call in all future release builds. After validation, run the cleanup once more to remove PyInstaller/cache residue while preserving the finished ZIP.

### 3. Validate source before packaging

Use the `omr` conda environment:

```powershell
conda run --no-capture-output -n omr python -m pytest -q tests/test_cpu_budget.py tests/test_contact_merge.py tests/test_updater.py tests/test_access_export.py tests/test_recent_logs.py tests/test_run_server.py src/tests/test_current_omr_samples.py src/tests/test_contact_info.py src/tests/test_standalone_contact.py src/tests/test_jpg_compressor.py src/tests/test_macos_metadata_scanning.py src/tests/test_matplotlib_lazy_import.py src/tests/test_set_layout.py
conda run -n omr python -m compileall -q agent src
conda run -n omr python -c "from pathlib import Path; from src.template import Template; from src.utils.parsing import open_config_with_defaults; config=open_config_with_defaults(Path('templates/config.json')); Template(Path('templates/main/template.json'), config); print('template ok')"
```

For a Windows release, also verify without revealing the key that root
`gemini_config.json` is configured and `gemini_config.example.json` remains
blank. For a Mac build, verify instead that the dedicated Mac seed is exactly
`{"gemini_api_key": ""}` and that no Windows/source credential enters the app
or either ZIP.

Historical note: the broad legacy suite contains old upstream sample/template expectations and has not been the release gate. Do not “fix” current single-template behavior merely to satisfy obsolete JR/SR/default-template assumptions. The focused current-product tests above are the gate unless the legacy fixtures are deliberately modernized.

### 4. Build one canonical ZIP

From the project root:

```powershell
.\agent\build_with_ui.bat
```

The script builds the React UI, both PyInstaller EXEs, templates/config layout, `update-manifest.json`, and `dist/CRATOR.zip`, then removes loose distribution files so only the ZIP remains in `dist/`.

### 5. Audit and smoke-test the actual ZIP

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\agent\smoke_release.ps1 -ZipPath .\dist\CRATOR.zip -ExpectedVersion 1.1.2
powershell -NoProfile -ExecutionPolicy Bypass -File .\agent\smoke_omr_release.ps1 -ZipPath .\dist\CRATOR.zip -InputPath .\inputs
```

Before publishing, audit that:

- the ZIP contains only the three allowed roots;
- the manifest app ID/version and managed/seeded lists are exact;
- no `inputs`, `outputs`, `agent_work`, caches, or build folders are present;
- the packaged real Gemini config matches the current root config without displaying the key;
- the packaged template ratio is 18;
- UI and required updater/shutdown endpoints respond;
- both sample images produce two 65-column CSV rows using `Main`, with 50 populated answer fields each and blank contact fields when Gemini is off;
- the Access file is non-empty and shutdown releases port 5757.

### 6. Keep documentation current

- Replace obsolete facts in this file; do not pile a second canonical handoff above the old one.
- Copy the production UI build to `docs/` whenever the UI changes, preserving any deliberate documentation-only files.
- Record the release version, ZIP size, SHA-256, validation results, and any important new invariant here.
- Keep `Full_History_progress_Do_Not_delete.md` as the untrimmed archive.

## GitHub publication contract for the next release

Repository: `https://github.com/SiddiumCore/OMR`

1. Choose a tag strictly newer than the public latest stable release, update
   `agent/version.py`, and use the same version in both packages.
2. Run the mandatory bounded cleanup and full Windows gate, then build and smoke
   `dist/CRATOR.zip`. On a real Mac, complete every item in `mac_updates.md`, run
   the full Mac gate, and build/verify the app and both Mac archive names. Keep
   the recorded evidence until the owner accepts the Mac work; only then reset
   the completed queue.
3. Commit/push the canonical shared source, `macos/`, current handoff/vault
   documentation, and the complete synchronized `docs/` folder. Never upload
   only `docs/index.html`; hashed assets and icons are one unit.
4. Open **Releases -> Draft a new release**, create exact tag `vX.Y.Z` from that
   commit, and use title `CRATOR vX.Y.Z`.
5. Upload exact fixed-name assets `CRATOR.zip` and
   `CRATOR-macOS-arm64.zip`. Keep the versioned Mac ZIP as local evidence; the
   fixed name is required by the website and updater.
6. Recheck each uploaded byte size and SHA-256 against the local validation
   record. Confirm the Windows manifest version and Mac bundle version match the
   tag. Do not publish if either platform asset is missing.
7. Publish as stable/latest only after both clean-download smoke tests pass.
   Do not mark it prerelease unless intentionally using a separate test channel.
8. Ensure GitHub Pages serves the committed `/docs`, hard-refresh privately,
   test both download links, connect each platform to the local UI, and exercise
   the Windows automatic and Mac assisted update paths from the prior version.

Every future EXE/ZIP/version handoff must include the matching GitHub tag, exact
asset names, hashes/sizes, Pages/docs instructions, platform-specific updater
test, and any first-time/manual-update warning.

## v1.1.1 validation record

- Safe pre-build cleanup passed and was also invoked automatically by the canonical build.
- Python 3.10.19, PyInstaller 6.17.0, Node 24.11.0, and npm 11.6.1 were used.
- All 24 focused current-product tests passed.
- Python compilation and production-template loading passed.
- The production UI build passed and `docs/` matches it.
- Both EXEs built successfully in the `omr` conda environment.
- ZIP audit passed: 16 files, exact roots, no forbidden generated/user-work entries, correct manifest/version, real packaged Gemini config, marker ratio 18.
- Packaged agent smoke passed: health, identity/version, UI asset, Gemini settings, updater status, required routes, controlled shutdown, and temporary-directory cleanup.
- Packaged OMR smoke passed on `Input_1.jpeg` and `Input_2.jpeg`: two rows, 65 columns, `Main` for both, 50 populated answer fields per sheet, blank Gemini-off contacts, and a non-empty Access file.

## v1.1.2 Windows candidate validation record (17 September 2026)

- The owner accepted the shared implementation and authorized `v1.1.2`.
  `agent/version.py` is the sole version source and now declares `1.1.2`.
- Mandatory bounded cleanup passed before the build and ran again inside the
  canonical build. Inputs, outputs, configs, dependencies, Mac artifacts, and
  user data were preserved.
- The focused current-product gate passed **68 tests with one expected Windows
  symlink-privilege skip**. Python compilation and production-template loading
  also passed.
- The React/TypeScript production build passed. `web/dist/` and `docs/` are
  byte-identical and contain only active assets `index-4z1FiQMs.js` and
  `index-TQ4iD48S.css` plus the matching index and icons.
- Both Windows EXEs built successfully with Python 3.10.19 and PyInstaller
  6.17.0 through `agent/build_with_ui.bat`.
- Candidate: `dist/CRATOR.zip`, **212,365,195 bytes**, SHA-256
  `78C0204969EBD21B4389819B10E0A39FB93AE125EF49906D1234FD831F68D739`.
- Archive audit passed: 16 entries, CRC clean, exact three-root layout and
  expected payload, manifest `crator-omr`/`1.1.2`, configured Windows seed,
  source-identical UI/templates, marker ratio 18, and no unsafe, unexpected,
  cache, Finder, or macOS entries.
- The packaged-agent smoke passed: health `ok`, identity `crator-omr`, version
  `1.1.2`, current hashed JS/CSS served with HTTP 200, updater packaged state,
  configured Gemini model `gemini-3.1-flash-lite`, required routes, controlled
  shutdown, and port release.
- The packaged OMR smoke passed on both bundled inputs: two rows, 65 columns,
  template `Main`, 50 answer fields per sheet, blank contacts when Gemini is
  off, and a non-empty 446,464-byte Access database.
- The Windows source config is configured and included without printing the
  key; the dedicated Mac seed remains semantically exactly
  `{"gemini_api_key": ""}`.
- This is a verified local Windows candidate, not yet a public release. The
  matching Mac candidate is also verified; dual-platform GitHub publication is
  pending.

## v1.1.2 Mac candidate validation record (17 September 2026)

- The actual Apple-silicon gate passed **131 tests with one deliberate
  deselection and one warning**. Compilation, dependency checking, the final
  bundle verifier, and packaged smoke passed.
- OMR produced two 65-column rows; one-worker and four-worker results matched.
  Two Access databases reopened through bundled Java/Jackcess, and two JPG
  outputs were verified.
- Normal operation created zero Matplotlib cache files. The additional manual
  level-6 harness was not counted as a pass because its expected warning text
  was not captured; existing lazy-loading and diagnostic-worker regression
  gates passed.
- Stable candidate: `CRATOR-macOS-arm64.zip`, **153,249,402 bytes**, SHA-256
  `F886AEDDCF845A5D4D1E121A6BB9233B98EFA41969FADEA7976FCC4F5CE9E8DE`.
  `CRATOR-macOS-1.1.2-arm64.zip` has identical bytes. Both integrity checks and
  clean extraction passed.
- Bundle ID is `org.crator.omr`; short/build versions are `1.1.2`; all 341
  Mach-O files are arm64-only; minimum macOS is 26.0.
- Strict codesign verification passed. The signature remains ad-hoc with no
  TeamIdentifier; Gatekeeper rejected it and no notarization/stapling ticket is
  present.
- The blank Mac Gemini seed and absence of the Windows/development credential
  were confirmed without exposing any key. Mac `web/dist`, `docs`, and bundled
  UI were byte-identical with no stale hashed assets.
- The Mac artifact is release-ready under the accepted unsigned distribution
  policy. Successful live Gemini with a valid key, Developer-ID signing,
  notarization/stapling, signed-replacement Keychain continuity, and the real
  `v1.1.1` to `v1.1.2` assisted-update cycle remain follow-up checks.

## Post-v1.1.1 source validation (17 September 2026)

### Canonical-source merge

- The pre-merge 24-test Windows gate passed, establishing a clean baseline.
- The newer shared Mac portability/robustness layer was merged without copying
  incoming configs, artifacts, caches, outputs, or stale generated UI.
- The expanded 50-test Windows-compatible gate passed 49 tests; the only skip
  was the symlink-equivalence test because that Windows account lacked directory-
  symlink privilege. Seven Mac-launcher logic tests also passed on Windows.
- Python compilation, the React TypeScript/Vite production build, Windows API
  platform/config/updater checks, and the Windows-only 404 for the Mac template
  folder route passed. `web/dist` and `docs` were regenerated together.

### Actual-Mac merged-source gate

- On Apple silicon, the focused current-product gate passed 131 tests with one
  deliberate deselection and one warning in 6.09 seconds. The broad historical
  run finished in 12.39 seconds with 131 passes and the same warning; its 15
  failures were exactly the 14 obsolete `test_all_samples` snapshots plus the
  already documented legacy edge-dimensions case. No new regression was hidden
  by that legacy boundary.
- The packaged smoke processed nested `Input_1.jpeg` and `Input_2.jpeg` at one
  and four workers with identical two-row, 65-column `Main` output, reopened
  both Access databases through bundled Java/Jackcess, ignored Finder metadata,
  exercised JPG compression and cancellation, rejected duplicate starts,
  retained writable templates across relaunch, and released port 5757.
- OMR and Gemini ran as separate equal-priority process groups; OMR completed
  while the credential-rejected Gemini request was still active. Standalone
  checkpoint resume and partial failure still produced final CSV and Access
  output. The configured credential available for the live provider check was
  rejected with `API_KEY_INVALID`, so a successful live-provider extraction is
  not claimed.
- Native Keychain create/read/replace/delete passed without exposing the secret,
  and Mac credential discovery is strictly environment then login Keychain;
  it never falls back to the Windows root JSON. In a cross-build test, the
  disposable item and filesystem data persisted, but the new ad-hoc-signed app
  waited for macOS authorization because its signing identity changed. The item
  was cleaned up with the preserved app. A stable Developer-ID-signed build must
  prove seamless production Keychain access through manual replacement.
- Ordinary packaged startup and OMR created zero Matplotlib font lists.
  Level-6 diagnostics built the cache once and reused it unchanged; macOS
  diagnostic display levels force one OMR worker because OpenCV windows are not
  thread-safe there. The final interactive diagnostic was deliberately stopped
  with Control-C at its OpenCV wait after zero processing errors.
- The browser showed the connected `v1.1.1` Mac UI plus the Mac-only
  template-folder and Keychain controls. Static source/bundle inspection
  confirmed both platform download labels/URLs; the offline-card visual was not
  reopened after the active tab changed. Collapsed logs made no tail/stream
  request; Show and Refresh each made exactly one capped request, with no live
  follow afterward. Both public stable URLs returned HTTP 200; the Mac URL still
  correctly serves the previously published artifact.
- The local app contains 803 regular files, 519 symlinks, and 187 directories.
  All 341 Mach-O files are `arm64` and require no more than the declared macOS
  26.0 minimum. Strict local code-signature verification passed, but the app is
  ad-hoc signed, rejected by `spctl`, and has no stapled notarization ticket.
- The local `CRATOR.app` contains 303,608,872 regular-file bytes (298,304 KiB on
  disk), payload-tree SHA-256
  `DF334C1E24D938C5AF524704CB2843DE2F9A4303C4A2D2D8410D504F31041B4A`,
  and main-executable SHA-256
  `52A739009E88E9B9A38AE0CE9CE4EED1772E6881E15E482BC942534953F593C7`.
  Both local ZIP names are 153,249,175 bytes and share SHA-256
  `C562F149ABC35C6080B447972FB96CD125B42C491E3A2F763B6139219CE86ADD`.
- The local Mac functional gates passed at `v1.1.1`. The rejected live Gemini
  key, ad-hoc signature/Gatekeeper status, missing notarization ticket, and
  untested cross-signature Keychain replacement remain explicit distribution
  limitations; do not claim those checks passed. The true newer-version
  assisted-update cycle is a post-publication check. No artifact from that Mac
  gate was uploaded as `v1.1.2`.

### Windows review of the Mac handoff

- The reported shared Python/UI changes are present and correctly guarded for
  Windows. The expanded portable gate passed 68 tests with one expected Windows
  symlink-permission skip; Python compilation, the corrected template-load
  smoke, Windows API/platform behavior, TypeScript, and a reproducible Vite
  build passed.
- The broad historical Windows run retained the documented 14 obsolete
  snapshots and legacy bubble-dimension failure, plus one Windows-only path-
  separator string assertion. These are outside the current-product release
  gate; the focused gate remains green.
- The transferred Mac `node_modules` lacked Rollup's Windows optional binary.
  `npm ci` restored dependencies from the portable lockfile, after which Windows
  reproduced the exact recorded `index-4z1FiQMs.js` and
  `index-TQ4iD48S.css`; `web/dist` and `docs` remain byte-identical.
- The cleanup audit found that the old recursive cache scan could enter
  `macos/dist/CRATOR.app`. `agent/safe_cleanup.ps1` now protects all Windows/Mac
  artifacts, app bundles, runtimes, dependency/virtual-environment/Git trees,
  and removes source-side caches plus Finder/AppleDouble transfer debris. A
  before/after Windows check proved both release ZIP hashes and the protected
  app tree stayed unchanged under the corrected cleanup.
- The first pre-fix cleanup had already removed cache members from the loose Mac
  app copied into this Windows workspace, so that loose `.app` is no longer the
  canonical verified candidate. The two Mac ZIPs remain byte-identical and the
  stable-name ZIP still has SHA-256
  `C562F149ABC35C6080B447972FB96CD125B42C491E3A2F763B6139219CE86ADD`.
  Use/rebuild the app on the real Mac; do not publish the loose Windows copy.
- The owner subsequently authorized `v1.1.2`; Windows and Mac were rebuilt and
  passed their candidate gates recorded above. Public publication now awaits
  upload of both fixed-name assets and the synchronized Pages build.

## Owner working preferences that must be retained

- Implement requested project work and validate it; do not rebuild EXE/ZIP unless explicitly asked.
- Before every requested build, perform the safe cleanup and preserve user data/results.
- After every new EXE/ZIP/version, provide exact GitHub Release and Pages upload steps.
- Include the owner's real current Gemini config/key in each fresh **Windows**
  ZIP, while keeping it updater-unmanaged. Mac packages must use the exact blank
  seed and Keychain/environment policy. Do not expose the secret or repeatedly
  warn/babysit the owner about the Windows packaging decision.
- Do not remove uncertain files during cleanup. List questionable items for the owner instead.
- Prefer fixes that preserve existing CSV, Access, marker, and basic OMR behavior; verify high-risk changes against the two current sample sheets.
- Every shared Windows change must be assessed for macOS parity. Record anything
  not tested on a real Mac in `mac_updates.md`; do not claim it in the verified
  Mac record until the owner confirms the Mac gate.
- Keep the repository root as the Obsidian vault. Maintain durable architecture,
  decisions, challenges/solutions, and runbooks under `Knowledge/CRATOR`, while
  keeping this file as the short first-read current handoff.

## Condensed decision history

- The product was consolidated from multiple visible template programs into one current `Main` OMR workflow; obsolete JR/SR switching must not return accidentally.
- Marker crop acceptance and bounded light-mark detection were corrected using the current two-sheet samples.
- Contact extraction was added from the ZODO/Student Entry concept, with four appended columns, cropped-image Gemini requests, configurable concurrency, and standalone mode.
- OMR and Gemini were separated into concurrent processes so network latency cannot slow OMR, with partial-failure finalization and independent progress.
- CPU budgeting was made runtime-aware and JPG/Gemini/system headroom was incorporated without lowering Gemini priority.
- Conditional tool cards/output buttons and the simplified Step 1/2 guidance/collapse UI were completed.
- A secure manifest-based GitHub updater with rollback was added in `v1.1.0`; visible download/install/rollback progress is included in `v1.1.1`.
- Safe, workspace-bounded cleanup is now a mandatory release step.
- Raw diagnostics were moved behind a bounded, on-demand 20-line snapshot; the
  browser no longer streams or rerenders hidden logs while progress cards run.
- The Mac port shares application logic but uses Application Support, Keychain,
  same-executable workers/process groups, and bundled Java/Jackcess. Its current
  public-safe update boundary is an assisted verified download; unattended app
  replacement is deferred until Developer ID/notarization and Sparkle are ready.
- Obsidian-linked Markdown under `Knowledge/CRATOR` is the durable engineering
  knowledge base; `Current_Progress.md`, `mac_updates.md`, `Mac_Progress.md`, and
  the full history retain distinct current/parity/evidence/archive roles.
