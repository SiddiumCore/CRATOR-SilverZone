---
type: runbook
status: current
platforms: [windows]
last_verified: 2026-11-02
tags: [crator, runbook/windows]
---

# Windows development and release

Source development uses the untouched `omr` environment. Release compilation uses
`crator_build`, created/verified by `build/nuitka/make_build_env.ps1`. The v2 application
version is 2.0.0. Never use the legacy PyInstaller batch script for a v2 release.

## In-house edition release (27 October 2026)

Same two steps, different destination ([[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]): `.\build\nuitka\build_release.ps1 -Production -Unsigned -Version <x.y.z>`
(writes `LICENSING = "off"`), then the owner runs `build\nuitka\Publish-CRATOR.ps1`, which now signs, checks,
smoke-tests (accepting `integrity: "disabled"`), uploads to the private `SiddiumCore/CRATOR-SilverZone` and checks the
upload with the GitHub CLI. It has no website step. To update the company PCs: make the repository public
(`gh repo edit SiddiumCore/CRATOR-SilverZone --visibility public --accept-visibility-change-consequences`), update each
PC with **Check for updates** (the sidebar, under the version number), then make it private again. A new PC runs the installer from the release page. Test-mode
builds (`-Test`) still enforce licensing for `tools/nuitka/release_gates.py`. Choose a version newer than any CRATOR
already installed on those PCs. Ask before building: it loads the PC. First in-house build: **2.2.0** (product latest
2.1.0), 29 October 2026. `-Version` sets the version only in the staged copy: bump `agent/version.py` and the
`ExpectedVersion` of `agent/smoke_release.ps1` and `agent/smoke_omr_release.ps1` in source as well.

**Microsoft Defender and the launcher (2 November 2026).** Definitions 1.463.73.0 (1 November 2026) detect the frozen
launcher as `Program:Win32/Contebrew.A!ml` (a machine-learning verdict): Defender removed the 2.3.0 build's root
`CRATOR.exe` and blocks reading `build/launcher/frozen/CRATOR.exe`, so neither a build nor `Publish-CRATOR.ps1` can
finish until it is cleared; the owner's options are in [[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]].
Before a build, a read-only verdict: `& "$env:ProgramFiles\Windows Defender\MpCmdRun.exe" -Scan -ScanType 3 -File
<file> -DisableRemediation` (exit 2 = detected) and `Get-MpThreatDetection`. Never add exclusions or restore files
without the owner.

**`crator_build` location (29 October 2026).** It now lives in `C:\Users\Siddh\.conda\envs\crator_build` (conda's first
environment folder, where the smoke scripts and `release_gates.py` look). The old one in
`C:\ProgramData\miniconda3\envs\crator_build` was made from an elevated prompt (owned by Administrators); the old
`make_build_env.ps1` looked only in the first folder, ran `conda create --name crator_build` and conda began replacing the
ProgramData copy (its `python.exe` removed) before stopping on a locked file. The script now finds the environment the way
`conda activate` does (first folder that has it) and creates only with `--prefix`. The damaged ProgramData folder
(`crator_build`, no `python.exe`) is harmless (the user folder comes first) and can be deleted from an administrator
prompt: `rmdir /s /q C:\ProgramData\miniconda3\envs\crator_build`.

## Publish a production release (product, history for this edition)

Two steps (since 13 October 2026; CRATOR 2.0.0 was published this way). First, unattended:
`.\build\nuitka\build_release.ps1 -Production -Unsigned` (it writes `pending-signature.json` in the evidence folder).
Then the owner runs `build\nuitka\Publish-CRATOR.ps1` in their own PowerShell window: one hidden passphrase prompt
for `rel-2026a`, then signing and the installer, `tools/release/publish_checks.py verify`, the packaged smoke test,
a pause before upload, the GitHub release in `SiddiumCore/CRATOR-releases`, a check that GitHub serves the new
`release.json`, and the website download switch, build, tests and deploy from `website/`. The passphrase is never
written to a file or given to Claude. Details: `build/nuitka/README.md`.

In-house edition, 9 December 2026 ([[Knowledge/CRATOR/05_Decisions/ADR-071 - AI Answers Said Plainly, No Easy Second Payment|ADR-071]]): the owner saved the passphrase in his user environment variable `CRATOR_Signing` and asked Claude to sign and publish while he sleeps: `Publish-CRATOR.ps1 -Unattended` (no prompt, no pause, a log next to the evidence; the value is never read into a test, a log or an output). Details: `build/nuitka/README.md`.

**Launcher (since 25 October 2026):** the root `CRATOR.exe` is frozen
([[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]). A production build stops when the
launcher would change. The first release after 2.0.0 (2.1.0) adds `-NewLauncher` once, because U2 and U4 changed the
launcher source and the launcher got the app icon; 2.0.0 users then install it with the installer once, and its release
notes say so (`Publish-CRATOR.ps1`). Commit the
rewritten `build/launcher/launcher.lock.json` afterwards.

## Build a TEST release

```powershell
.\build\nuitka\make_build_env.ps1
.\build\nuitka\build_release.ps1 -Test -Entitlement paid -EvidenceDirectory <evidence>
```

Allow about an hour initially; the first full attempt took 17m32s and final cached
build steps about 9m12s, plus environment verification. The build records per-step times. Nuitka uses
at most 12 jobs at below-normal priority, activated conda-forge Python 3.10.22
`hc20f281_0_cpython`, Nuitka 4.2.2 and MSVC latest. Keep R: free for the short build/cache
paths. The build README documents the activation/libffi and DLL-cache pitfalls.

The TEST build enforces licensing with fixture keys and loopback API 18791/site/feed
18790, and contains a signed NEVER PUBLISH marker. Keys enter only external staged
source. No Gemini config is read, copied or shipped. Output is the versioned ZIP and
SHA-256 in `dist/nuitka/`, plus a fresh-install package folder and separate current
pointer. ZIP roots are exactly `CRATOR.exe`, `versions/`, `update-manifest.json`;
initialize `current.json` for a new install after extraction. Updates retain the
existing pointer and stable launcher. The signature covers final payload bytes.

## Run the gates

Use only repository synthetic/demo samples and TEST credentials. Never use port 5757,
real student folders, production APIs or live Gemini credentials. Keep all results,
JUnit XML, command logs and measurements in the requested evidence directory.

```powershell
python -m pytest -q --junitxml=<evidence>/pytest-full.xml
python tools/check_readability.py
.\agent\smoke_release.ps1 -ZipPath .\dist\nuitka\CRATOR-2.0.0-win-x64.zip `
    -ExpectedVersion 2.0.0 -Port 18796 -EvidenceDirectory <evidence>/smoke
.\agent\smoke_omr_release.ps1 -ZipPath .\dist\nuitka\CRATOR-2.0.0-win-x64.zip `
    -InputPath .\inputs -LicenceKey <paid-TEST-key> -Port 18796 -EvidenceDirectory <evidence>/omr
```

Both smoke scripts invoke the shared artifact harness from `crator_build`, isolate
user data and child PATH, launch through the stable bootstrap, check exact build and
integrity, and clean only their own processes/folder. OMR requires CSV/XLSX; add
`-RequireAccess` only on an ACE-provisioned host. It retains the two-sheet, 67-column,
50-answer, status-OK and blank-contact Olympiad expectations.

Run the TEST Worker with fixture secrets in ignored `.dev.vars.test`, telemetry
and error reporting disabled, and an isolated local D1 store:

```powershell
$env:WRANGLER_SEND_METRICS = 'false'
$env:WRANGLER_SEND_ERROR_REPORTS = 'false'
$env:WRANGLER_HIDE_BANNER = 'true'
cd licensing/worker
npx wrangler d1 migrations apply crator-licence-test --env test --local --persist-to .wrangler/release_TEST
npx wrangler dev --env test --local --port 18791 --persist-to .wrangler/release_TEST
```

The acceptance harness `tools/nuitka/release_gates.py --zip <ZIP> --evidence <evidence>`
runs `--mode initial`, `samples`, `startup`, `speed`, and `updates`. Preserve its
isolated workspace between modes. It creates paid/demo TEST keys through the Worker,
checks the acceptance, ticket/seal and Evaluate marks, and compares all repository
samples with both source environments at the same output path. It ignores only the
workbook's Started and Processing speed timing cells. On repeated acceptance runs,
the local TEST admin explicitly permits a repeat for that TEST demo key; production
demo restrictions are unchanged. Run the median-of-three 300-sheet benchmark in paid
TEST mode for both commands, with the same four-worker hybrid spawn plan,
when compilation/tests have finished. For update gates, build `-Test -Version 2.0.1`,
serve its signed `release.json`, `.sig` and ZIP at `127.0.0.1:18790/releases/`, then run
`updates` against the first ZIP. The harness forces candidate failure for rollback
and restores its write-denying ACL after the read-only gate. Stop every test server.
The standalone `--mode readonly` repeats only that ACL gate in a new install folder.
Use specific write/delete deny rights (`WD,AD,WEA,WA,DE,DC`) so read/execute and
SYNCHRONIZE remain available. Current TEST acceptance is blocked by the 300-sheet
whole-command speed result: +11.153% versus the required +2% maximum.

Superseded (2026-10-23): the rerun of 9 October 2026 (HEAD `a1f14c8` plus uncommitted fixes) passed all nine
artifact gates, speed **-3.504186%** built against source
([[Knowledge/CRATOR/04_Runbooks/Test and Release Gates|Test and Release Gates]]).

## Production release

Superseded (2026-10-23): this is the phase-6 text from before 13 October 2026, kept unchanged below. The real keys
and HTTPS addresses it waits for now exist, and production releases use the two steps in "Publish a production
release" at the top of this note: an unattended `build_release.ps1 -Production -Unsigned`, then the owner's
`Publish-CRATOR.ps1` (details in `build/nuitka/README.md`). The 2.0.0 installer is not Authenticode-signed
([[Current_Progress]]).

Provision real licence/release public keys and real HTTPS API_BASE/SITE_BASE first.
The script currently refuses because those values do not exist. No real private key
is generated or handled during TEST work.

```powershell
.\build\nuitka\build_release.ps1 -Production -Entitlement paid `
    -ReleaseKeyId <real-kid> -ReleaseKeyFile <encrypted-release-key.pem> -EvidenceDirectory <evidence>
```

The signer asks for the passphrase with `getpass`; never put it on the command line.
If no file is supplied, the build asks for its path after production preflight.
Any `test-` key id is refused. Before publication, finish the installer/Authenticode,
real-key/service provisioning, clean non-admin Windows VM and all release gates.
Record artifact bytes/digest/timing and obtain the owner's release decision. This
phase does not commit, publish, deploy or create an installer.
