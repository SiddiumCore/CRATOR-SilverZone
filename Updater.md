# ZODO In-App Updater

## Purpose

ZODO 2.30.0 introduces a safe in-app updater for the packaged Windows application. The header now always shows the installed version and a `Check for updates` button. When the latest stable GitHub Release is newer, that button becomes `Update to vX.Y.Z`. The operator confirms once; ZODO then downloads, verifies, installs, restarts, and health-checks itself.

The updater was designed so that an interrupted, corrupt, wrongly versioned, or unhealthy release cannot silently replace a working installation. If the new application does not restart with the expected version, the updater restores the previous application files and starts the old version again.

This document describes both this implementation and a reusable pattern for adding the same system to another Python/PyInstaller application.

## Important first-time transition

Versions before 2.30.0 do not contain updater code. Therefore, every existing v2.29.2-or-earlier installation needs one final manual ZIP replacement with the updater-enabled v2.30.0 package. After that one transition, future releases can be installed from inside ZODO.

At the time this was implemented, the public repository's latest release was `V1.0`, which correctly compares as older than ZODO 2.30.0. Publish an updater-enabled stable release tagged `v2.30.0` (or a later three-part version) before expecting existing installations to show an update.

The release contract intentionally includes the current real `config.json` beside `ZODO.exe`, as explicitly requested by the owner, who rotates the Gemini key manually. It is a seeded installation file, not an updater-managed file: fresh ZIP extraction receives it, but an in-app update never overwrites the operator's existing `config.json`.

## Files added or changed

- `app/updater.py`
  - release discovery and semantic version comparison;
  - verified streaming download;
  - secure ZIP validation and extraction;
  - package-manifest validation;
  - staged helper launch;
  - managed-file replacement, restart health check, and rollback.
- `app/ui/api.py`
  - `GET /api/updater/status`;
  - `POST /api/updater/check`;
  - `POST /api/updater/install`;
  - active-processing guards and controlled shutdown after the helper starts.
- `app/ui/templates/index.html`
  - version label;
  - check/update button;
  - automatic check when the UI opens;
  - update confirmation and reconnect behavior.
- `main.py`
  - records the actual selected server host/port for a same-port restart;
  - provides the internal `apply-update` helper command;
  - prevents the helper from mutating its already-validated staging folder.
- `app/config.py` and `config.example.json`
  - update feed, asset name, timeout, and automatic-check options.
- `scripts/build_windows.ps1`
  - creates `update-manifest.json` before every ZIP is produced.
- `tests/test_updater.py`
  - download, digest, safe extraction, install, preservation, rollback, API, and UI tests.
- `tests/test_windows_release_hardening.py`
  - ensures the manifest is created before archiving.

## User-visible behavior

1. The ZODO header shows `Version 2.30.0` and `Check for updates`.
2. When the UI opens and `auto_check_updates` is enabled, ZODO performs one read-only check against the configured repository's latest stable release.
3. If there is no newer version, the button remains `Check for updates`.
4. If a newer version exists, it changes to `Update to vX.Y.Z`.
5. The update button is disabled while a processing job is active. The server also rejects check/install requests during active processing, so UI state cannot bypass this safety rule.
6. After confirmation, ZODO downloads and validates the package before the running application is closed.
7. The staged new executable starts as the update helper, waits for the old process to exit, applies the update, and launches the installed executable again on the same host and port.
8. The browser polls the local health endpoint and reloads when the expected version is running.
9. If the expected version does not become healthy, the old program is restored and restarted.

## Trust and security model

The updater fails closed. A package is installable only when all of these checks pass:

- The release is GitHub's latest stable published release. Drafts and prereleases are rejected.
- The tag is a semantic version such as `v2.31.0` or `2.31.0`.
- The tag is newer than the locally installed version.
- The release contains exactly one asset named `StudentEntryAutomation-Windows.zip`.
- Release/API/download URLs use HTTPS and approved GitHub hosts.
- GitHub reports a `sha256:` digest for the asset.
- The streamed download size exactly matches GitHub's declared asset size.
- The locally computed SHA-256 exactly matches GitHub's digest.
- The archive passes entry-count, compressed-ratio, and total-expanded-size limits.
- Absolute paths, drive paths, `..` traversal, malformed paths, and symbolic links are rejected.
- The package roots are exactly:

  - `ZODO.exe`
  - `_internal`
  - `config.example.json`
  - `update-manifest.json`
  - `config.json`

- `update-manifest.json` has the expected product, schema, asset name, version, managed paths, seeded paths, and updater protocol.
- The manifest version exactly matches the GitHub tag selected for installation.
- After replacement, `/api/desktop/status` must report the expected ZODO application ID and version.

GitHub documents the Releases API and release-asset fields, including `browser_download_url`, size, and digest, in its [official Releases REST API documentation](https://docs.github.com/en/rest/releases/releases).

### Code signing is still strongly recommended

The digest protects the download from corruption or substitution between the GitHub API and the local install. It does not give an unsigned executable Windows publisher reputation. Production releases should also use the existing `-SigningCertificateThumbprint` and `-RequireSignature` build options. Microsoft's guidance explains [Windows code-signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) and [SmartScreen reputation](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation).

Never weaken Defender, add automatic antivirus exclusions, or disable SmartScreen as part of an updater.

## Managed files versus preserved data

Only these four paths are replaced:

```text
ZODO.exe
_internal/
config.example.json
update-manifest.json
```

`config.json` is the one seeded release path. It is present in the ZIP so a fresh installation is immediately configured, but it is deliberately excluded from `managed_paths`, so subsequent in-app updates preserve the locally edited/rotated key.

Everything else is operator-owned and is preserved, including:

```text
config.json
runs/
output/
uploads/
logs/
temp/
all other non-managed files and folders
```

This separation is enforced by the manifest and by the hard-coded updater protocol. A release must contain the one declared seeded `config.json`, but cannot add runtime data or another unexpected root and still pass validation.

## Release manifest

Every updater-compatible release contains this generated structure:

```json
{
  "schema_version": 1,
  "product": "ZODO",
  "version": "2.30.0",
  "asset_name": "StudentEntryAutomation-Windows.zip",
  "managed_paths": [
    "ZODO.exe",
    "_internal",
    "config.example.json",
    "update-manifest.json"
  ],
  "seeded_paths": [
    "config.json"
  ],
  "minimum_updater_protocol": 1
}
```

Do not write this file manually. `scripts/build_windows.ps1` obtains the version from `app.__version__` and calls `build_release_manifest()` so the application, Windows metadata, manifest, and tests use the same value.

## Building and publishing an update

### 1. Choose one version

Update all application version locations. The existing release-hardening test requires these to agree:

- `app/__init__.py`
- `app/ui/api.py`
- `scripts/zodo_version_info.txt`

Use three numeric parts, for example `2.31.0`. The GitHub tag may have a leading lowercase or uppercase `v`, but the normalized numeric version must match exactly.

### 2. Run the complete test suite

```powershell
conda activate studententry
python -m pytest -q
```

Do not publish if updater, release-hardening, ERP, or application regressions fail.

### 3. Build the Windows release

For a signed team release:

```powershell
conda activate studententry
.\scripts\build_windows.ps1 -SkipInstall `
  -SigningCertificateThumbprint "YOUR_CERTIFICATE_THUMBPRINT" `
  -RequireSignature
```

For local unsigned testing only:

```powershell
conda activate studententry
.\scripts\build_windows.ps1 -SkipInstall
```

The script produces:

```text
dist/StudentEntryAutomation/ZODO.exe
dist/StudentEntryAutomation/_internal/
dist/StudentEntryAutomation/config.example.json
dist/StudentEntryAutomation/config.json
dist/StudentEntryAutomation/update-manifest.json
release/StudentEntryAutomation-Windows.zip
```

The distributable ZIP intentionally contains the authorized real `config.json` and current Gemini key. It must not contain user runs, outputs, logs, uploads, temp data, or any additional credentials/runtime files.

### 4. Test the packaged build before publishing

At minimum:

1. Extract a fresh copy of the ZIP into an empty directory.
2. Confirm its five exact root items.
3. Confirm the root `config.json` matches the authorized source config without displaying/logging the key.
4. Start `ZODO.exe` and confirm `/api/desktop/status` reports the new version with `config_loaded=true`.
5. Test update installation in a disposable copy of the previous packaged version.
6. Force one disposable health-check failure and confirm rollback returns the old version.

Never test replacement against the only production copy.

### 5. Publish the GitHub Release

In `SiddiumCore/Student_Entry`:

1. Create a new stable release, not a draft or prerelease.
2. Use a tag matching the manifest, for example `v2.31.0`.
3. Upload exactly one asset named `StudentEntryAutomation-Windows.zip`.
4. Publish the release.
5. Do not edit or replace the uploaded ZIP without publishing and retesting a correctly versioned release.
6. Run a read-only update check from the previous packaged version and confirm it offers the expected version.

The updater uses `/repos/SiddiumCore/Student_Entry/releases/latest`, so only the latest stable published release is considered.

## Configuration

The defaults require no operator action:

```json
{
  "auto_check_updates": true,
  "update_repository": "SiddiumCore/Student_Entry",
  "update_asset_name": "StudentEntryAutomation-Windows.zip",
  "update_check_timeout_seconds": 15
}
```

- `auto_check_updates`: perform a read-only check whenever the UI opens.
- `update_repository`: public GitHub `owner/repository`.
- `update_asset_name`: one plain exact file name; paths are invalid.
- `update_check_timeout_seconds`: 3 to 60 seconds.

No GitHub token is stored. This is deliberate. The repository/release feed must remain public unless a future authenticated update service is added. Never embed a GitHub personal access token in `config.example.json`, the source, or the executable.

## Internal lifecycle

```text
UI opens
  -> GET updater status
  -> POST check
  -> GitHub latest stable release metadata
  -> compare semantic versions

Operator clicks Update
  -> reject if a job is active
  -> download ZIP into .zodo_updates/staging/<version>/
  -> verify size + GitHub SHA-256
  -> safely extract and verify manifest/layout
  -> start staged new ZODO.exe apply-update helper
  -> old server returns response and exits

Staged new helper
  -> wait for old PID to exit
  -> copy validated managed files to a target-local pending folder
  -> move installed managed files into a backup
  -> atomically move pending managed files into the install root
  -> start installed ZODO.exe on the same host/port
  -> require expected /api/desktop/status version
     -> success: write updated status and retain backup
     -> failure: terminate new process, restore backup, restart old ZODO
```

The staged helper is the new executable itself. This avoids distributing an unrelated second executable and ensures the code applying a release is the code shipped with that release.

## State, backups, and recovery

Updater working data lives beside ZODO in:

```text
.zodo_updates/
  status.json
  staging/<version>/
  pending/<operation>/
  backups/<operation>/
```

`status.json` records states such as `ready`, `installing`, `updated`, `failed`, or `rolled_back`. A successful update retains its backup so an administrator can inspect or manually recover it if necessary.

If ZODO reports that it rolled back:

1. Do not repeatedly press Update.
2. Open `.zodo_updates/status.json` and read `error`.
3. Check `logs/app.log` for startup failures.
4. Confirm the target machine can run the new EXE and that the configured port is not reserved by another application.
5. Correct the release, increment the version, rebuild, retest, and publish a new stable release.

Do not manually merge `_internal` folders from different versions. Restore all managed paths as one versioned set.

## API contract

### `GET /api/updater/status`

Returns local/persisted status without contacting GitHub. It includes the current version, packaged/source state, processing state, and last updater outcome.

### `POST /api/updater/check`

Performs one read-only GitHub check. It returns the latest version, tag, release page, asset size, digest availability, and whether an update is newer. It returns HTTP 409 during processing and HTTP 502 for a release/network response that cannot be trusted.

### `POST /api/updater/install`

Requires an idle packaged application. It downloads and validates the latest release, starts the staged helper, returns a restart message, and closes the old process after the HTTP response has time to reach the browser. Source/development mode deliberately returns HTTP 409 instead of attempting self-replacement.

## Applying the design to another Python/PyInstaller application

1. Give the application one canonical semantic version and test that every duplicated version resource agrees.
2. Define a small explicit managed-path set. Keep configuration and user data outside it.
3. Generate a package manifest at build time from code, not by hand.
4. Produce a folder-style PyInstaller distribution. Self-updating a one-file bundle has different extraction/locking behavior and needs a separate design.
5. Publish a stable release with one exact asset name.
6. Fetch release metadata through HTTPS and require the hosting service's SHA-256 digest.
7. Stream the download while enforcing a maximum size and computing SHA-256.
8. Reject unsafe archive paths, links, excessive entry counts, excessive expansion, unexpected roots, and tag/manifest mismatches.
9. Stage the package on the same filesystem as the installation so final renames are atomic.
10. Launch the new staged executable as the helper; never ask the running old executable to overwrite itself.
11. Wait for the old PID to exit before replacing files.
12. Back up every managed path as one set, then install every new managed path as one set.
13. Restart with the same necessary runtime arguments.
14. Health-check both application identity and exact expected version.
15. Roll back the whole managed set if launch or health verification fails.
16. Test preservation, traversal, digest mismatch, version mismatch, failed health check, rollback, and active-job rejection.
17. Sign production binaries and retain normal operating-system security controls.

Names such as repository, asset, executable, application ID, health URL, managed paths, and manifest product must be changed together when adapting this code.

## Problems found and corrected during implementation

### The running EXE cannot safely replace itself

Windows locks the running executable and loaded runtime files. The initial requirement cannot be implemented reliably by copying over the live folder from the old process. The correction was to launch the already-validated *new* staged `ZODO.exe` with the hidden `apply-update` command, then let the old server exit before replacement.

### The helper initially risked changing the validated package

Normal ZODO startup creates `logs/app.log`. If the staged helper performed normal startup first, it would add a `logs` root after ZIP validation and make the package different from what was verified. `main.py` now detects `apply-update` before normal runtime setup and uses console-only logging without creating a staging log folder.

### Application data could have been overwritten by a broad folder copy

A recursive replacement of the install folder would risk deleting `config.json`, runs, outputs, and logs. The final implementation uses an exact four-path managed set plus one seed-only `config.json`, enforced by both code and manifest. Tests prove an installed operator config remains byte-for-byte present during updates.

### A healthy process is not enough; it must be the intended version

Simply starting an EXE could produce a false success if an old process still owned the port. The health check requires the expected application ID and exact expected version on the same host/port. Otherwise installation is treated as failed and rolled back.

### A ZIP filename alone is not a trust boundary

The implementation requires GitHub's asset size and SHA-256 digest, then validates the extracted root layout and manifest. A correctly named but modified or wrong-version ZIP is rejected.

### ZIP extraction needs explicit traversal protection

Standard extraction without inspection can allow absolute paths, drive paths, `..`, or links. The updater validates every member and extracts each file only after proving its resolved destination remains under the staging directory.

### The existing public release version was older than the source

The live feed currently reports `V1.0`, while the updater-enabled source is `2.30.0`. The semantic comparator correctly reports no update. Publishing a stable `v2.30.0`-or-newer release is required to exercise installation from an older packaged version.

### The seeded configuration policy was made explicit

The first audit treated any real `config.json` as forbidden. The owner then explicitly confirmed that ZODO's current key should be included and is rotated manually every day. The release protocol was therefore changed from an accidental extra file to an explicit, validated `seeded_paths` contract. The updater accepts exactly that one seed file but never copies it over an existing installation during an update.

### A real packaged update exposed a transient Windows file-lock race

The mocked helper tests passed, but the first disposable end-to-end run with the actual packaged `ZODO.exe` received Windows access denied while renaming the freshly used `_internal` directory. Antivirus scanning and recently exited processes can briefly retain handles even after the old PID has disappeared. The updater now applies bounded retry with backoff to every managed-path rename used by installation and rollback, limited to transient Windows access/sharing violations. Permanent errors still fail and trigger the normal rollback path. A repeated real-EXE simulation then installed successfully, preserved the deliberately changed local `config.json`, created a backup, restarted ZODO 2.30.0, and recorded `updated`.

### Deep installation paths can exceed the legacy Windows path limit

The v2.30.1 release audit deliberately repeated the real packaged update from a deeply nested development path. On a machine where `LongPathsEnabled=0`, Windows rejected a nested pending-file path with `WinError 206`. The updater failed closed, restored the complete v2.30.0 managed set, and recorded `rolled_back`; it did not leave a mixed installation. Repeating the identical v2.30.0-to-v2.30.1 package update under a normal short installation path succeeded, preserved `config.json` byte-for-byte, created the v2.30.0 backup, restarted v2.30.1, and recorded `updated`.

Operators should therefore extract/install ZODO at a normal short location such as `C:\ZODO` or `C:\Users\<name>\ZODO`, not inside many nested project/archive folders. This matters because the updater intentionally stages and backs up files under the installation directory to keep final renames on the same filesystem. A path-limit failure remains recoverable, but shortening the installation path is required before retrying the update on Windows systems without long-path support.

### Older installations cannot invent updater support

The updater cannot be delivered in-app to versions that do not contain it. One manual deployment of v2.30.0 is required. This migration boundary should be included in operator release notes.

### Unsigned applications remain subject to Windows reputation controls

The updater does not and should not bypass Windows Defender or SmartScreen. SHA-256 release verification and Authenticode solve different problems. Trusted production distribution still requires code signing and reputation building.

## Verification completed for this implementation

- Updater-focused and release-hardening tests: passed.
- Exact payment/backend schema and Little Star routing tests: passed.
- Complete source regression suite: `369 passed, 19 skipped` (final pass: 186.06 seconds).
- Live read-only GitHub check: succeeded, parsed `V1.0` as `1.0.0`, and correctly reported it older than local `2.30.0`.
- No paid Gemini call was made during updater or full regression testing.
- Final packaged helper simulation: passed with state `updated`, correct 2.30.0 restart, local-config preservation, and backup creation.
- Fresh final-ZIP smoke run: passed with version 2.30.0, real configuration loaded, updater present, and `Extract Any Data` rendered.
- Final EXE: `15,271,122` bytes, SHA-256 `A2FBAFEE545D53BCDAFC3AFBC88345F75BC71EA1B601CE5D91F9CB148AA8CDAA`.
- Final ZIP: `125,681,761` bytes, SHA-256 `FA14A4A3D68BCCF0BF0754EFCEAD964C10953B3BE3AA88F2A481AC03BB107B5A`.
- Final ZIP roots: `_internal`, `config.example.json`, `config.json`, `update-manifest.json`, and `ZODO.exe`.
- Authenticode status: `NotSigned`; code signing remains the recommended production reputation improvement.

## v2.30.1 release verification

- Application, API, Windows file/product metadata, and updater manifest all report `2.30.1`.
- Complete source regression suite: `371 passed, 19 skipped` in `190.24s`; only existing Pydantic/FastAPI deprecation warnings remain.
- The updater-compatible ZIP has `1,192` file entries, exactly the five approved roots, one EXE, and no runtime data roots.
- A fresh extraction passed payload validation and `ZODO.exe --help`.
- A fresh packaged server reported the correct application ID and version, `config_loaded=true`, packaged updater mode, idle processing state, and rendered `Extract Any Data`; the smoke process then stopped and released its port.
- A disposable real update from v2.30.0 to v2.30.1 succeeded at a normal short install path, preserved the installed configuration byte-for-byte, retained a v2.30.0 backup, and passed the exact-version health check.
- Final EXE: `15,271,872` bytes, SHA-256 `9C8B2BC84963B24930E4003395FD2FE70658122A7ACE2AF10F8484BA7BD2C7B2`.
- Final ZIP: `125,682,647` bytes, SHA-256 `5BC6E751106DB6F41B88705D7CA04A2D27069286E105154AABBF399DF02F11BB`.
- Authenticode status remains `NotSigned`; the user has explicitly accepted handling Windows reputation locally.

## v2.30.2 release verification

- This release adds a blocking updater progress dialog with live downloaded
  bytes/percentage and explicit verifying, installing/restarting, success,
  failure, and rollback messages. Updater status uses its own short-lived lock,
  so progress polling remains responsive during the long download operation.
- Application, API, Windows file/product metadata, and updater manifest all
  report `2.30.2`.
- Release-critical checks passed `51 passed, 10 skipped`; the exact final source
  passed `377 passed, 19 skipped, 115 warnings` in `219.03s`. The warnings are
  existing Pydantic/FastAPI deprecations.
- Build environment: PyInstaller 6.17.0 and Python 3.12.12 from the
  `studententry` conda environment. On this workstation, `conda run -n
  studententry powershell ...` selected the base Python inside the nested
  PowerShell process. The successful invocation prepended the environment root,
  `Scripts`, and `Library/bin` to `PATH`, removed the inherited `CONDA_PREFIX`,
  set `PYTHONPATH=.`, and launched `scripts/build_windows.ps1 -SkipInstall`
  through `powershell -NoProfile`.
- The updater-compatible ZIP has `1,182` files, exactly the five approved roots,
  one root `ZODO.exe`, no stale executable name, and no project inputs, outputs,
  logs, runs, tests, source documentation, `.env`, or build/runtime roots.
- Strict payload validation passed for `2.30.2`. The authorized config seed is
  present exactly once and matches the root source config byte-for-byte; its
  secret was not printed. All `22` packaged application assets exactly match
  their source hashes.
- A fresh extraction passed `ZODO.exe --help`. A fresh packaged-server smoke
  test returned the expected app ID and version, `config_loaded=true`, packaged
  updater mode, and idle processing state. It rendered the updater progress
  overlay and `Extract Any Data`, then stopped and released its port.
- Final EXE: `15,280,407` bytes, SHA-256
  `7DAC875AFD8B42AD3E147AECF8792586E4892E5742A7EA45443AC04B084A487A`.
- Final ZIP: `125,692,672` bytes, SHA-256
  `E892545BFC8F94318718845736F891E57BE6842940232AC93DC985DBF3D72280`.
- Authenticode status remains `NotSigned`; trusted production distribution still
  benefits from code signing, while this unsigned state was explicitly accepted
  for the current release.

## v2.30.3 release verification

- Application, API, Windows FileVersion/ProductVersion, and update manifest all
  report `2.30.3`.
- The exact versioned source passed `377 passed, 19 skipped, 115 warnings` in
  `222.32s`; warnings are the existing FastAPI/Pydantic deprecations. The focused
  all-template OMR safety run passed `35 passed, 8 skipped`.
- A mandatory safe pre-build cleanup removed only verified workspace-local
  `build`, `temp`, pytest cache, and Python cache directories. The audited v2.30.2
  package remained intact as fallback until the v2.30.3 ZIP passed validation.
- Build environment: PyInstaller 6.17.0 and Python 3.12.12 from the
  `studententry` conda environment, using the explicit environment-root/`Scripts`/
  `Library/bin` PATH invocation documented in `progress.md`.
- Strict payload validation passed. The ZIP contains `1,182` files, exactly the
  five approved roots, one root `ZODO.exe`, no stale executable, and no runtime,
  operator, test, source-documentation, `.env`, input, output, or build roots.
- The authorized `config.json` seed is present exactly once and matches the root
  source config byte-for-byte. Its secret was not printed. All `22` packaged
  application assets match source hashes.
- Fresh extraction passed `ZODO.exe --help`. The packaged server returned HTTP
  200, app ID `student-entry-automation`, version `2.30.3`,
  `config_loaded=true`, idle processing, and packaged updater state. The UI
  rendered the update progress overlay and `Extract Any Data`; Ctrl+C stopped
  the server cleanly and released its port.
- Final EXE: `15,282,851` bytes, SHA-256
  `F8B29BA8FAB39765896364DA302EE59325A370A73362A73A7A0C3F541E8F7CC0`.
- Final ZIP: `125,696,407` bytes, SHA-256
  `A91DA5F2F3F8841BCF36CD7DA9467D20280BF0CE32C632F124C5FE63E864A898`.
- Authenticode status remains `NotSigned`, as previously accepted by the owner.
