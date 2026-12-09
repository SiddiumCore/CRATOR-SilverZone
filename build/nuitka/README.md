# Windows v2 release builds

Run from `OMR_launch` (branch `launch`) with conda, Node/npm and MSVC 2022 installed:

```powershell
.\build\nuitka\make_build_env.ps1
.\build\nuitka\build_release.ps1 -Test -Entitlement paid -EvidenceDirectory <evidence-folder>
```

`crator_build` lives in conda's normal environment folder. Python is conda-forge
**3.10.22 `hc20f281_0_cpython`**, AMD64. `conda-win-64.txt` locks native dependencies;
`requirements-build.txt` pins all runtime/transitive packages and Nuitka 4.2.2.
The script checks every direct runtime pin against the untouched `omr` environment,
requires exactly `opencv-python==4.12.0.88`, and refuses to silently repair an existing
environment that differs from the lock. `pyzbar` remains installed to match requirements,
but it and its native libraries are excluded from the compiled release.

Allow about an hour for a first full build on this PC; the timed evidence gives the
actual duration. The first full attempt took 17m32s (15m36s compiling); final cached
2.0.0 steps took 9m12s (7m22s compiling), plus about 8–10s environment verification.
Compilation starts at **below-normal priority with 12 jobs**, using
`--msvc=latest`. This is a standalone multidist build, without onefile or UPX.
The source wrappers are lowercase `crator.py` and `cratorrunner.py`; Nuitka dispatch
on Windows requires this even though the distributed names are uppercase.

The script runs `npm ci` and `npm run build`, stages allow-listed tracked application
sources and resources, sets the build identity, encrypts six model copies, compiles
both entries into one shared dependency tree, places the frozen launcher, and signs
the final payload inventory. The launcher hash and immutable version manifest are
written **before** inventory generation, avoiding hash cycles. It writes the ZIP,
SHA-256 sidecar, a signed TEST feed, and an extracted fresh-install folder in
`dist/nuitka/`. Each step records its timing and separate command log.

**Frozen launcher** (since 25 October 2026, ADR-037): every installed copy refuses an
in-app update whose root `CRATOR.exe` differs from its own, so the launcher must stay
byte-identical. `build/launcher/launcher.lock.json` pins its SHA-256 and its source; the
build reuses `build/launcher/frozen/CRATOR.exe` (git-ignored) and stops a production build
when the launcher would change. If the frozen copy is missing and a rebuild gives other
bytes, copy `CRATOR.exe` from the root of the last published Windows ZIP into
`build/launcher/frozen/`. To ship a changed launcher on purpose add `-NewLauncher`
(installed copies then need the installer once) and commit the rewritten lock. **The next
release after 2.0.0 needs `-NewLauncher` once** (U2 and U4 changed the launcher source).

The ZIP roots are exactly `CRATOR.exe`, `versions/`, `update-manifest.json`.
`package-<version>/current.json` and `current-<version>.json` are fresh-install pointers;
they are written after ZIP creation. An installer or the smoke harness initializes
this pointer after extraction. Update archives must never overwrite an installed pointer.

`-Test` bakes TEST public keys, channel `test`, local licence API `127.0.0.1:18791`,
site/feed server `127.0.0.1:18790`, and uses only repository TEST release fixtures.
The signed payload marker and signed feed notes say **TEST BUILD: NEVER PUBLISH**.
Frozen TEST builds ignore environment endpoint/key overrides, just as production does;
the loopback feed address is a staged constant available only in channel `test`.

`-Production` requires real public keys and HTTPS service addresses in checked-in
configuration, refuses `test-` ids, and currently stops because keys are not provisioned.
After provisioning, supply `-ReleaseKeyId <kid>` and optionally `-ReleaseKeyFile <encrypted-pem>`;
otherwise it asks for the encrypted release-key path. The signer prompts with `getpass`
for the passphrase. No production signing or publishing is part of TEST acceptance.

Model keys stay in memory and staged source outside the checkout. They never enter
command-line arguments, logs, manifests or reports. The staged metadata file is removed
even on failure. The compiled code necessarily contains the model decryption key.
Never archive the staging source/C build tree as a release. No Gemini config is staged.

**The graphics-card part (2.4.0, ADR-059).** The lock pins `onnxruntime-directml==1.23.0` (the last release with a
Python 3.10 wheel; PyPI SHA-256 `184fb5255b544edc2a14e95051f91864ab4dd868425472b54c3f26d2c3b1f456`) in place of
`onnxruntime==1.23.2`; both are the `onnxruntime` module and must never be installed together. An existing
`crator_build` is brought to the lock with `.\build\nuitka\make_build_env.ps1 -Update`: it removes what the lock does
not name **first** (removing `onnxruntime` after `onnxruntime-directml` was installed would delete the shared files),
then installs exactly the pins without dependencies, then verifies; it never creates, replaces or changes conda's part.
Without `-Update` the script (and so every build) only verifies, and `verify_build_env.py` refuses any distribution
outside the lock and a second OpenCV or ONNX Runtime. `capi/DirectML.dll` is delay-loaded by onnxruntime from its own
folder, and Nuitka's own configuration takes only `capi/onnxruntime*.dll`: `crator.nuitka-package.config.yml`
(passed with `--user-package-configuration-file`; its checksum is Nuitka's `getYamlDataHash`, and a wrong one makes
Nuitka validate the file with a package it would download) adds it. `check_payload` refuses a payload without that DLL
beside `onnxruntime_pybind11_state.pyd`, or with any `DirectML.dll` other than the build environment's, and the
packaged self-tests (`graphics_card_part`) refuse it too. DirectML's own licence and notices come from Microsoft's
`Microsoft.AI.DirectML` 1.15.4 NuGet package (`tools/notices/sources.json`, `member`); `build_notices.py --refresh
--fetch` downloads that package (about 200 MB) to check them.

Known pitfalls:

- **Only one `crator_build`, in the first folder conda searches.** `make_build_env.ps1` uses the environment
  `conda activate crator_build` would use (the first of conda's environment folders that has it) and creates a missing
  one with `--prefix`. Before 29 October 2026 it looked only in the first folder and ran `conda create --name` when
  the environment was elsewhere (ProgramData), which began replacing that environment.

- **Activate `crator_build` before compiling.** Directly invoking its Python while base
  is active omits `Library/bin` from Nuitka's DLL search. `_ctypes` then lacks `ffi-8.dll`
  and compiled NumPy aborts. This was the earlier failure; NumPy was not downgraded.
- Keep `--force-dll-dependency-cache-update`: old scans can remember missing DLLs.
  The final payload audit also requires `ffi-8.dll`.
- Preserve the local Dependency Walker 2.2 cache in
  `CRATOR-nuitka/cache/downloads/depends/x86_64/`: `depends22_x64.zip`, `depends.exe`,
  `depends.dll`. Seed a new work directory from the successful local proof's cache.
  The builder pins archive SHA-256
  `35db68a613874a2e8c1422eb0ea7861f825fc71717d46dabf1f249ce9634b4f1`
  and checks extracted helper bytes against it. It refuses missing/different helpers
  before compilation and disables unattended helper downloads.
- The external work directory must be named `CRATOR-nuitka`. Default: the user's short
  normal temp directory. Compilation/cache paths use temporary **R:**, which must be
  free. Long physical temp/prefix paths can defeat SUBST during pip/conda extraction.
- Do not install overlapping OpenCV wheels or change `omr` packages.
- Use `--windows-console-mode=force` with `CREATE_NO_WINDOW` at each launch.
  The GUI bootstrap cannot provide a console for Nuitka's attach mode; that mode
  produced invalid Windows handles when the built agent started a batch. The launcher,
  updater and batch child processes suppress windows while retaining valid redirected
  output and a `DEVNULL` input handle.
- Source/model/API environment overrides cannot grant trust in frozen applications.
  `CRATOR_USER_DATA`, `CRATOR_AGENT_PORT` and `CRATOR_NO_BROWSER=1` isolate smoke runs.
- Nuitka gives `sys.executable` an 8.3 directory alias on Windows. Runner integrity
  checks normalize it to the payload's long path and still reject links before hashing.
  Compiled package discovery also needs the injected module inventory; filesystem
  scans alone see only package shells. The shipped-template check is mandatory.
- Keep production Authenticode signing before inventory signing when it is added.
  Ed25519 TEST signatures do not supply Authenticode or an installer.

Run the archive gates with `agent/smoke_release.ps1` and `agent/smoke_omr_release.ps1`
(free loopback port and evidence directory required). `tools/nuitka/release_gates.py`
provides `initial`, `samples`, `startup`, `speed`, `updates`, and separate `readonly` modes against the
local TEST Worker. Run throughput after compilation and the source suite have stopped.
For update tests, serve the second build's signed `release.json`, `.sig`, and ZIP at
`http://127.0.0.1:18790/releases/`. Source-suite evidence uses JUnit XML.

The installation probe must resolve Nuitka's short executable path as well as the
runner inventory lookup. Full payload verification hashes every file each time,
using four bounded workers with below-normal priority; it does not trust timestamps
or cache an earlier successful verification. Report both the reading timer and the
whole invocation in throughput evidence so preflight cost remains visible.

Historical phase-6b-2b acceptance: seven artifact gates pass. The 300-sheet whole-command median
is 4.832463s built versus 4.347573s source (+11.153%), failing the +2% limit. Reading
is faster (3.780s versus 3.990s). TEST artifacts remain unsuitable for publication;
the speed gate and real-key/installer/Authenticode/clean-VM gates remain unresolved.

## Phase 6c Windows installer (9 October 2026)

Use **Inno Setup 7.1.0**. It is the current release chosen for this phase and accepts
Inno 6 scripts. `SetupArchitecture=x64` is explicit: Inno 7 otherwise creates a
32-bit installer. The compiler is found at `%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe`,
or supplied with `-Iscc` / `CRATOR_ISCC`. It is run with `/Q` and `CREATE_NO_WINDOW`.
Inno's copyright notices, web addresses and About box remain intact.

```powershell
.\build\installer\build_installer.ps1 -Package <package-2.0.0-folder> -Test
.\build\nuitka\build_release.ps1 -Test -Entitlement paid -Installer
```

`-Installer` is optional and defaults off; existing ZIP gates are unchanged. It runs
after ZIP creation using that build's package. Production publisher is supplied with
`-Publisher` on the installer builder, or `CRATOR_PUBLISHER` for the release wrapper.
Production refuses an empty or placeholder `{{BUSINESS_NAME}}` publisher and refuses
TEST packages. TEST requires the payload's `TEST_BUILD_NEVER_PUBLISH.txt` marker.
The builder also requires the complete v2 folder, notice bundle and shared path budgets.
`-DefinesOnly` supports offline preflight without compiling. No input package is modified.

Outputs are in `dist/installer/`: `CRATOR-Setup-<version>-TEST-win-x64.exe` (TEST) or
`CRATOR-Setup-<version>-win-x64.exe`, an `.exe.sha256` sidecar, the exact ISPP defines,
compiler log and artifact JSON. Version/build come from `update-manifest.json`; the
130 UTF-16-unit install-root limit comes directly from `src/release_paths.py`.
Production and TEST have different fixed GUIDs in `build/installer/crator.iss`.
TEST displays **TEST BUILD – NEVER PUBLISH**, uses `CRATOR TEST` for its app name,
default folder and shortcut group, and never writes the real CRATOR lab policy.

The default per-user installation needs no admin rights and uses
`%LOCALAPPDATA%\Programs\CRATOR`. Interactive installation offers all users;
IT can deploy from an already elevated administrative shell with:

```powershell
CRATOR-Setup-<version>-win-x64.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ALLUSERS /LOG=<log-path>
```

Both `dialog` and `commandline` privilege overrides are enabled. Only administrative
mode writes HKLM's 64-bit `Software\CRATOR\DisableUpdates=1`, removed on uninstall.
TEST administrative mode uses `Software\CRATOR TEST`; do not use TEST for a real lab.
Automated gates use `/CURRENTUSER`, a private desktop and no elevation.

Before copying, setup refuses long roots, running CRATOR/CRATORRunner processes,
non-terminal or malformed journals, unsafe links, other installer identities and
downgrades. The install directory must be empty on first installation; installer
ownership is recorded in `installer-id.txt`. Hold `update.lock` without sharing,
copy a complete version, flush the pointer temporary file, then replace `current.json`
using `MoveFileExW(REPLACE_EXISTING | WRITE_THROUGH)`. Previous is the old active
reference; on first install it equals active. Same-version/build repair is allowed.
Pruning remains the app's job. Setup never kills CRATOR.

Silent uninstall removes the complete installation, including versions added by
the app, and keeps user data. Interactive uninstall asks whether to delete the whole
Roaming/Local CRATOR folders, default No. TEST deletion is restricted to CRATOR TEST
folders. No individual settings file is inspected or modified. Terms remain accepted
once in the app; setup has no licence page or automatic application launch.

Run the actual installer gate mode with the two installer/package inputs:

```powershell
python tools/nuitka/release_gates.py --mode installer `
  --installer-old dist/installer/CRATOR-Setup-2.0.0-TEST-win-x64.exe `
  --installer-new dist/installer/CRATOR-Setup-2.0.1-TEST-win-x64.exe `
  --package-old <package-2.0.0-folder> --package-new <package-2.0.1-folder> `
  --evidence dist/installer/evidence
```

Gate installs stay below this checkout's `dist/installer-gates/`. A `finally` block
uninstalls even on failure, then checks the install directory, default TEST folder,
Start-menu group, desktop shortcut and both HKCU uninstall views are absent.
See the release runbook for the required owner-assisted per-PC check. Local lab
acceptance proves the script's admin-only condition and actual per-user policy
absence; it does not prove elevated registry writes, ACLs or policy removal.
The final phase-6c report is `dist/installer/REPORT.md`; earlier acceptance numbers
above are historical. Production provisioning, signing and clean-PC gates remain open.
All ten requested automatic installer gates pass, with the lab gate limited as above.
Final source JUnit: 2,033 collected = 2,023 passed + 8 skipped + 2 xfailed; zero failures/errors.
Installer-focused JUnit: 19 passed. No TEST shortcut, uninstall entry, install folder or
gate application process remains after acceptance.

## Production release in two steps (13 October 2026)

The long compile runs unattended; the owner signs and publishes in one short sitting afterwards.

```powershell
# 1. Claude (or anyone): compile and stop before signing. No key needed; writes pending-signature.json.
.uild
uitkauild_release.ps1 -Production -Unsigned -Version <x.y.z> -ReleaseKeyId rel-2026a
# 2. The owner: sign, check and upload.
powershell -ExecutionPolicy Bypass -File .uild
uitka\Publish-CRATOR.ps1
```

In-house (SilverZone) edition since 27 October 2026 (ADR-039). `Publish-CRATOR.ps1` takes the newest
`dist
uitka\**\pending-signature.json` (by its time; a superseded build's file is renamed
`pending-signature.superseded.json`), asks for the release-key passphrase **once** (Python `getpass`, hidden; the key
file is `Documents\CRATOR-secretselease-keysel-2026a.pem`), then runs `build_release.ps1 -SignPending ...
-Installer` with publisher **Eleway**: the passphrase is checked against the key (three tries), the inventory is
signed, the whole payload verified, the ZIP and the signed `release.json` written with the build's own release date,
and the Inno installer built. It then checks the signed feed with the production keys and both hashes
(`tools/release/publish_checks.py verify`), runs `tools/nuitka/smoke_release.py` on the signed ZIP (self-tests, pages,
integrity `ok`, the large-runs batch), shows the installer's size and SHA-256 and waits for Enter before anything is
uploaded. It then creates release `v<version>` in the private `SiddiumCore/CRATOR-SilverZone` (installer + `.sha256`,
the versioned ZIP, the `CRATOR.zip` copy, `release.json`, `release.json.sig`; marked latest) and checks through the
GitHub CLI that GitHub serves the new `release.json`. There is no website step. `gh release create` has no
`--target`: the tag lands on GitHub's `launch`, so push the build commit first. Installed PCs update with **Check for
updates** (the sidebar, under the version number) while the repository is public. Any failure stops before the next
step and says so.

**Unattended (since 9 December 2026, ADR-071).** `Publish-CRATOR.ps1 -Unattended` signs, checks and uploads with no question and no pause (none before the upload, none after a stop or at the end): the release-key passphrase comes from the user environment variable `CRATOR_Signing` (the owner saved it; the script reads this process's copy, then the user's, and stops at once when it is not set), it is removed from the script's own environment at once and given only to the signing step (`build_release.ps1 -SignPending`), then removed again. Everything the window shows, and the output of each program, is written to `publish-unattended-<time>.log` next to the build's evidence (the passphrase is never written; should a program ever print it, it is replaced by `[passphrase removed]`). It exits 0 when published, 1 when stopped. Every check runs as without the switch. `release_build.py --sign` itself uses `CRATOR_Signing` when it is set (the process's environment, then the user's in the registry) and stops at once, nothing signed, when it does not open the key; without it, it asks as before. So with the variable saved, a publish without the switch signs without asking too (remove the variable to be asked).

A production build refuses to start while the app's legal texts have unfilled placeholders (`legal_preflight`):
fill `website/config.json`, run `node tools/sync_legal.mjs`, commit.
