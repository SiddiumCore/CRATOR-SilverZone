---
type: architecture
status: phases 6b-3 and 6b-4 verified; phase 6c per-user installer verified; production blocked
platforms: [windows]
last_verified: 2026-10-09
tags: [crator, architecture/release, nuitka, updater, licensing]
---

# Release build

> **macOS (since 15 October 2026):** the Mac app uses the same Nuitka approach from `macos/` (payload,
> native launcher, owner-signed release): [[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]].
> The Mac rows in the call-site table below describe the retired 1.1 PyInstaller build.

## Windows installer (phase 6c)

`build/installer/crator.iss` uses Inno Setup **7.1.0**, explicitly `SetupArchitecture=x64`,
Windows 10 minimum, fixed production/TEST AppIds and version/build from the package manifest.
`build/installer/build_installer.ps1` calls the offline Python builder in
`tools/installer/build_installer.py`; it finds the per-user compiler, accepts `-Iscc` /
`CRATOR_ISCC`, generates ISPP defines including `src/release_paths.MAX_INSTALL_ROOT`,
compiles hidden with `/Q`, and writes the EXE, SHA-256, compiler log and identity JSON.
`build/nuitka/build_release.ps1 -Installer` optionally invokes it after the ZIP.
Production needs a real `-Publisher` / `CRATOR_PUBLISHER`; placeholder or TEST payloads are refused.

Per-user is the default (`lowest`, `{autopf}\CRATOR`, no elevation). The `dialog commandline`
overrides offer per-PC installation in Program Files. Only administrative install mode
writes 64-bit HKLM `Software\CRATOR\DisableUpdates=1`; uninstall removes that value.
IT uses `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ALLUSERS` from an elevated shell.
This deliberately blocks in-app updates for labs, including when IT can write the folder.

TEST has its own fixed GUID, `CRATOR TEST` name/folder/group, visible welcome warning and
`Software\CRATOR TEST` lab key. A first install requires an empty folder; subsequent
installs require the same `installer-id.txt`. This also prevents a TEST `/DIR=` from
repairing or removing an existing production installation. Unowned archive installs
must move to a fresh installer-managed folder; their user data remains outside it.

Folder checks use UTF-16 length with the builder-generated limit (currently 130), both on
the interactive folder page and in `PrepareToInstall` for `/DIR=`. Setup enumerates
process image paths under `{app}`, including versioned `CRATOR.exe` and `CRATORRunner.exe`,
and refuses running copies without killing them. It takes the updater's exclusive
`update.lock`, rejects non-terminal/malformed journals and downgrades, copies the complete
version folder, flushes a temporary pointer and atomically replaces `current.json` using
`MoveFileExW(REPLACE_EXISTING | WRITE_THROUGH)`. Active is the incoming reference; previous
is old active, or incoming on first install. Same-build repair is allowed. The lock remains
held through pointer replacement, then closes; the application retains responsibility for pruning.

The Start-menu shortcut targets the stable root launcher. Desktop creation is opt-in.
There is no licence page: activation records the single Terms acceptance in the app.
The ready page gives a short summary. No app is launched at the end of setup.
Signing is a commented owner-operated phase-9 hook; Inno's About/copyright/URLs are retained.

Uninstall removes the entire dedicated app folder, including app-added versions and metadata,
and blocks while CRATOR is open. Silent uninstall keeps all user data. Interactive uninstall
asks one default-No question before deleting the whole Roaming/Local settings folders;
TEST scopes that deletion to CRATOR TEST. It never handles an individual Gemini configuration.
Both notice forms remain inside the signed payload and are removed with it.

`tools/nuitka/release_gates.py --mode installer` accepts two real TEST installers/packages.
It uses private-desktop children, isolated application data and free loopback ports, hashes
every installed package file and every refused installation tree, tests fresh/start/upgrade,
downgrade/running/journal/path refusals, repair/locking and whole-folder silent uninstall,
then proves no TEST profile artifacts remain. Registry policy acceptance checks the script's
admin-only decision and observed per-user absence. Elevated writes, ACLs and removal need
the owner-assisted steps in [[Knowledge/CRATOR/04_Runbooks/Test and Release Gates]].
Evidence and exact source-suite counts: `dist/installer/REPORT.md`, `source-suite.xml`
and `evidence/installer-gates.json`. The phase-6b material below is historical.
On 9 October 2026 all ten automatic installer gates pass; elevated policy behavior remains
owner-assisted. Source JUnit records 2,023 passed, 8 skipped and 2 xfailed (2,033 collected),
with zero failures/errors. All 19 focused installer tests pass; cleanup proves no TEST
installation/profile artifacts or gate application processes remain.

**Phase 6b-3:** updater hardening is proved with offline tests and rebuilt TEST artifact gates.
`CRATOR_LOCAL_DATA` takes precedence for PC data, falling back to
`CRATOR_USER_DATA` for isolated tests/development. Windows defaults to Local AppData; macOS/Linux
keep the same user-data directory. Only `recent_runs.json` is copied once from Roaming when missing
locally, preserving absolute paths and the old file. Licence/update data has not shipped; logs and
cache are not migrated.

The shared Windows budgets in `src/release_paths.py` are **128** characters per ZIP file path,
**116** per directory path and **130** for the install root (UTF-16 units, matching Win32).
The build and static gate audit explicit and implicit ZIP directories and list every violation.
The updater checks staging/install roots before download, all extraction targets before writing,
and all incoming-copy targets before copying. Incoming names are `in-<8 hex>`; a target release
folder must be at least that long. The native launcher refuses longer roots before creating a lock.
No extended-length paths, registry changes or long-path manifest assumptions are used.

**Installer phase 6c:** Inno Setup must keep the chosen install folder at or under
`MAX_INSTALL_ROOT` (**130**) characters, including custom and per-PC paths. Validate before copying
and retain the suggested default folder in the message.

Before download, reserve the larger of ZIP + estimated extraction and extraction + copy when they
share a volume; on different volumes reserve ZIP + extraction on staging and copy on installation.
Estimate extraction at twice the signed asset size. Recheck exact ZIP totals before extraction and
exact payload bytes before copying. Every check leaves **64 MiB** for allocation overhead, metadata
and concurrent small writes. The verified ZIP is deleted before the helper starts copying.

Five synthetic cleanup trials (one tiny file for each of the existing ZIP's 1,701 entries, two legacy
folders and one abandoned incoming folder) measured a **154.3 ms** median background sweep and a
**0.223 ms** median thread-start return. The real Windows thread priority was below normal (-1).
These historical cleanup measurements are separate from the rebuilt artifact gates below.

## Phase 6b-4: notices, fonts and compiled-code checks

Release staging copies `legal/third_party/` into `CRATOR_Files/legal/third_party/` and generates
`CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt` with component headings and full upstream texts.
The original upstream bytes, versions, licence names, homepages, hashes, source URLs and shipped paths
are recorded in `index.json`. Both forms enter the signed integrity inventory like other payload files.
The app serves these read-only on demand; the website generates its Open-source licences page from
this same committed bundle. A notice refresh is explicit and reviewed, never automatic in the builder.

Before signing, `tools/notices/build_notices.py` maps every payload file using the compilation report,
pip RECORD/top_level metadata, conda file lists, and the delivered frontend chunk/font provenance.
Unknown origins, missing committed/delivered notice folders, version/build drift, changed upstream
notice bytes or missing notice files fail the build. Future builds use Rollup module lists and hashes;
the historical 2.0.1 UI has a separate exact-hash inventory. Only production npm dependencies are
listed, plus Vite's actually delivered preload/polyfill helpers (not its development dependency tree).

All `reportlab/fonts/*` package data are excluded. Source inspection found PDF-only `renderPDF`,
vector QR/barcodes, built-in PDF fonts and PC font fallback in `src/design/fonts.py::_FONT_DIRS`;
no CRATOR `renderPM`/`drawToPIL`/raster barcode path needs ReportLab's font files. The fresh-process
source test hides that folder and checks report, student-report, design-print and graphics PDFs.
The font gate permits only Matplotlib `mpl-data/fonts`, exact Geist/Geist Mono UI paths whose bytes
match the locked npm fonts, and an empty explicit ReportLab keep-list. It rejects training fonts.

The compiled-code gate reads the real Nuitka report's **`module/@kind`** attribute. Every reported
`agent`, `src`, `main` and `__main__` module must be a `CompiledPythonModule`, `CompiledPythonPackage`,
`CompiledPythonNamespacePackage` or `PythonMainModule`; all four roots must be present and the
report must be complete. Own `.py`/`.pyc` files anywhere in the payload fail the build.
**Our own code is compiled to machine code and checked at every build; Nuitka does not promise
that no Python bytecode exists anywhere in the program.**
Source: https://nuitka.net/user-documentation/user-manual.html (read 2026-10-09).

Read-only inspection of the existing 2.0.1 ZIP/report: **123 own modules pass**; no own source/bytecode
files are present; all **1,701 files map**. That old ZIP has no new notice bundle and contains the
**25 ReportLab font files** rejected by the new gate. Its 32 ReportLab font-folder assets will be
excluded in the rebuilt TEST ZIPs. That inspection preceded the rebuilt TEST validation recorded below.
See [[Knowledge/CRATOR/04_Runbooks/Phase 6b-4 Notice Review|Phase 6b-4 Notice Review]] for evidence and tests.

Phase 6c installer requirement: install the payload including both notice forms; the uninstaller
must remove every installed payload version and its notices, leaving **no copy of the notices behind**.
Do not create a second notice copy outside the payload. Installer/uninstaller delivery needs the
phase 6c test before publication.

**Phase 6b-2b (9 October 2026):** release tooling now lives in `build/nuitka/` and
`tools/nuitka/`. The permanent `crator_build` environment locks conda-forge Python
3.10.22 `hc20f281_0_cpython`, all runtime/transitive package versions and Nuitka 4.2.2.
It has one OpenCV wheel; `omr` packages are untouched. The earlier NumPy abort is
resolved by activating the build environment and forcing DLL dependency-cache refresh:
the missing `_ctypes` dependency was `ffi-8.dll`, not a NumPy ABI incompatibility.
The p6np evidence supersedes the unresolved-abort descriptions retained below.

The canonical application version is now **2.0.0**, the first v2-layout release.
TEST builds enforce licensing, embed only TEST public keys and local API/site/feed
addresses, encrypt the six staged models, and are marked **NEVER PUBLISH**. Production
preflight currently refuses the unprovisioned real keys. Compilation uses 12 jobs,
below-normal priority, `--msvc=latest`, standalone multidist, no onefile and no UPX.
The ZIP has three roots; fresh-install `current.json` is supplied separately and
initialized by the installer/smoke harness. Both immutable transport metadata copies
precede final-byte inventory signing. The model key stays outside repository/argv/logs.

## Phase 6b-3/6b-4 TEST rebuild verified

Latest evidence: **9 October 2026, HEAD `a1f14c8` plus the uncommitted fixes below**.
Both 2.0.0 and 2.0.1 TEST releases and **all nine artifact gates including static pass**.
Evidence: `dist/nuitka/rerun-a1f14c8/REPORT.md`, `summary.json`, and per-gate JSON/logs.

| Gate | Result and measured evidence |
|---|---|
| Static | PASS for both ZIPs: file/directory maximum **128/116** characters; exact three roots, six encrypted models, TEST marker, ffi-8.dll. No live config, plain ONNX, pyzbar, OpenCV FFmpeg or ReportLab font files. |
| Self-tests | PASS: agent **14 checks / 85 modules**; runner **8 / 34 modules**; both exit 0. Checked-sheet header uses Geist. |
| Install/start/UI | PASS: exact version/build, integrity ok; UI, **2 assets** and 3 GET routes HTTP 200. Both retained PowerShell smokes pass: **2 rows / 67 columns / 50 answers per sheet**, CSV/XLSX. Five warm starts: **1.541783 s health / 2.022779 s integrity** medians. |
| Licensing/demo | PASS: paid/demo activation, stored Terms/privacy 2026-10-2 acceptance; ticket/seal; **2 evaluated sheets in 1.255344 s**; workbook/report/student-report DEMO marks; missing-ticket runner exit **24**. Repeat-demo TEST override: False. |
| Identical results | PASS: **18 sets / 33 sheets**, zero JSONL/CSV/XLSX data differences against both crator_build and omr source. |
| 300-sheet speed | PASS: whole-command medians **4.210158 s built / 4.363047 s source (-3.504186%)**; reading **3.831 / 4.005 s (-4.344569%)**. |
| Tamper/restore | PASS: **1 changed byte** in pdfium.dll produces tampered/read-only; exact-byte restoration gives integrity ok. |
| Update/rollback | PASS: signed **2.0.0 → 2.0.1 committed**, exact candidate build/nonce/integrity; forced candidate failure **rolled_back** to 2.0.0 with integrity ok. Default workspace, no short-path workaround. |
| Read-only install | PASS in updates and standalone readonly modes: **4 actual writes refused** across two installs; launcher healthy; update says “Ask your IT team to install this update.” ACLs restored; **4 subsequent writes succeed**. |

| Version and build | Command / timed steps / compilation | ZIP bytes | SHA-256 |
|---|---|---:|---|
| 2.0.0 TEST, `a1f14c8-20261009T115809Z` | 979.060203 / 972.602609 / 761.344317 s | 229,518,974 | `9607b6f5060cc2a5066cc751e7fd80c9b02995abd0ee849cbe2803db1777e802` |
| 2.0.1 TEST, `a1f14c8-20261009T121431Z` | 864.076530 / 855.584872 / 684.968998 s | 229,518,978 | `bfebcd3848724e46730e9fd4c049ed6f09d9f864aae696c366af05c963d462ed` |

Both builds pass the in-build notice, font and compiled-code gates: **62 components,
zero unmapped files, 126 own compiled modules**. The 2.0.0 signed inventory has
**1,901 files / 578,713,382 bytes**. Both
`CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt` and `CRATOR_Files/legal/third_party/index.json`
are signed and pass independent verification. No `reportlab/fonts/` entry is in either ZIP.

The running built app lists **62 components** at `GET /api/notices`. The text download is
**1,086 bytes**, and the `.docx` is **39,553 bytes**; both are HTTP 200,
byte-identical to the signed payload, with nosniff/no-store headers. The DOCX contains
`word/document.xml`; traversal returns **404**. The headless built UI lists 62 components,
filters to one, displays the actual notice text and has zero page errors/external requests.
PDFium opens the built report (**7 pages**), student report
(**2 pages**) and design-print PDF
(**1 page**); every page contains text. No viewer window is opened.

After both transactions: no PC licence/update/work/log/cache data in Roaming, no staging
folders and no `in-*`/`incoming-*` folders; version folders exactly equal the pointer's
active/previous set. The fresh rollback install has the same active and previous reference,
so it retains one folder.

| Final state | Roaming bytes | Local bytes | Retained version folders |
|---|---:|---:|---|
| Committed update | 23 | 23,993 | `2.0.0-a1f14c8-20261009T115809Z`, `2.0.1-a1f14c8-20261009T121431Z` |
| Forced rollback | 23 | 28,194 | `2.0.0-a1f14c8-20261009T115809Z` |

Sizes of each retained payload folder:

| State | Version folder | Bytes |
|---|---|---:|
| update | `2.0.0-a1f14c8-20261009T115809Z` | 579,039,230 |
| update | `2.0.1-a1f14c8-20261009T121431Z` | 579,039,230 |
| rollback | `2.0.0-a1f14c8-20261009T115809Z` | 579,039,230 |

Worst actual update/copy path: **234 characters**:
`D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch\dist\release-gates\paid-user-local\updates\s-596816c5\pkg\versions\2.0.1-a1f14c8-20261009T121431Z\CRATOR_Files\legal\third_party\cryptography-50.0.2\native\rust\base64-0.23.0\LICENSE-MIT`.

| Version | Longest ZIP file (128 characters) | Longest ZIP directory (116 characters) |
|---|---|---|
| 2.0.0 | `versions/2.0.0-a1f14c8-20261009T115809Z/CRATOR_Files/legal/third_party/cryptography-50.0.2/native/rust/base64-0.23.0/LICENSE-MIT` | `versions/2.0.0-a1f14c8-20261009T115809Z/CRATOR_Files/legal/third_party/cryptography-50.0.2/native/rust/base64-0.23.0` |
| 2.0.1 | `versions/2.0.1-a1f14c8-20261009T121431Z/CRATOR_Files/legal/third_party/cryptography-50.0.2/native/rust/base64-0.23.0/LICENSE-MIT` | `versions/2.0.1-a1f14c8-20261009T121431Z/CRATOR_Files/legal/third_party/cryptography-50.0.2/native/rust/base64-0.23.0` |

The complete negative install has a **131-character root**
and a **260-character longest copied path**.
Started with an ordinary path on the launch tests' private desktop, it refuses with the exact
long-path message and **exit 1**, with the file set unchanged. Extended paths are used only to construct
this deliberately unsupported test copy; no positive gate or product path uses them.

Launcher message: "CRATOR is installed in a folder with a very long path, so Windows cannot open all of its files. Please reinstall CRATOR and keep the folder the installer suggests."

The new gate initially rejected 19 omitted notice files; a preflight also found 57 notice
file paths over budget (up to 160 characters). The builder now copies the reviewed staged
legal bundle explicitly before signing and shortens physical notice paths only when needed.
Public component IDs, displayed filenames, versions, source URLs/origins and upstream bytes/hashes
are preserved. Staged index metadata uses optional `bundleDirectory` and per-source `bundleFile`
fields; the API resolves them with the same traversal checks. Mapping now rejects unlisted
notice files too. The committed notice bundle is unchanged; no refresh or network fetch occurs.

Removing ReportLab fonts exposed a pre-existing checked-sheet font discovery bug: it checked
only `sys.frozen`, so Nuitka missed the delivered Geist and expected Vera. It now uses the shared
`is_packaged()` / `resource_root()` helpers. Regression tests cover Nuitka and PyInstaller;
the built self-test requires and renders Geist. No font gate was relaxed or ReportLab font restored.

One source test raced a locked usage file while snapshotting data for a template-preservation
assertion. It now snapshots the template folder, retaining the same refusal and exact-byte
preservation assertions. All other gate scripts and sample/benchmark methods are unchanged.

Final source JUnit: **2,014 collected = 2,004 passed + 8 skipped + 2 xfailed; zero failures/errors; 434.086 s** (`dist/nuitka/rerun-a1f14c8/pytest-release-final.xml`).
Focused notices/build: **53 passed**; checked sheets: **21 passed**; UI `npm test`: **5 passed**.
Both offline `npm ci` / `npm run build` steps pass. Readability and `git diff --check` pass;
all edited files retain LF. No `docs/` UI mirror or website-worktree edit was made.

The build commands use `build/nuitka/build_release.ps1 -Test -Entitlement paid`, with
`-Version 2.0.1` for the second and absolute evidence directories. At most 12 jobs and
BelowNormal priority are retained. The pinned build environment is verified without modification;
`omr` is untouched. The live compiler monitor observed at most
**12** compilers, all at BelowNormal;
see `compiler-priority.json`. Completed build times above exclude the stopped relative-evidence-path
attempt, the notice-gate failure and the stopped pre-font-fix attempt; their logs remain.
Build tooling retains its required external temporary staging and R: mapping as in the last run.
The extra-check harness initially selected crator_build, which has no pytest for importing the
private-desktop test helper. It resumed with the existing omr environment; neither environment,
payload nor gate changed. Both original and resumed pipeline logs are retained.

Every launched command runs under `tests/test_launcher.py::start_hidden` on a private desktop;
app children use `CREATE_NO_WINDOW`, `CRATOR_NO_BROWSER=1`, and the browser is headless.
Performance gates run after compilation and the source suite finish. The benchmark remains
one warmup and three alternating paid TEST trials, 300 copies of the same UPSC angle sample,
`--skipExport`, hybrid 2 processes × 2 threads. Sample comparison uses the same real output path,
ignoring only Run info Started and Processing speed cells. All gates use `dist/release-gates`.

Owned Worker/feed/app services are stopped, test ports are clear, and temporary Worker TEST
variables are removed; see `closure.json`. Nothing is committed or published. Both TEST ZIPs
are **NEVER PUBLISH**. Production keys, installer/uninstaller, Authenticode and clean-machine
approval remain outside this TEST run.


Earlier HEAD `381d2c0` measurements remain in its retained REPORT.md.

Phase 6a is a design and a small dependency proof, not an implementation or a release approval.
**Phase 6b-1 status (9 October 2026):** implemented and verified from source: packaged runtime-path
seams and Windows user-data work/log/cache/settings migration; no Gemini config seeding/shipping;
strict signed payload inventories, background agent gating/read-only tamper state and independent
runner preflight; staged AES-GCM model encryption/key injection and memory-only ICR/PP-OCR loading.
All six models are tested for identical plain/encrypted inference. No Nuitka build, conda environment
change, native launcher, version-folder updater or installer was performed. Those remain phase 6b-2.
See [[Knowledge/CRATOR/05_Decisions/ADR-026 - Release Build and Tamper Check|ADR-026]] for the implemented
contract: paths are relative to the **active payload root**, with `build` rather than the body's
installation-relative `buildId`/`payloadRoot` schema; the launcher has no crypto and library templates
are plain. Health now supplies `build` and `integrity` for the next updater's candidate gate.

Source measurements on this PC: **601 files / 424,456,704 bytes (404.8 MiB)**, first verification
**570.03 ms**, five warm trials **564.28–669.66 ms**, median **590.46 ms**; independent 4 MiB runner
self-check **10.60 ms**. The first pass follows inventory creation, so it is cache-populated, not
a cold-cache claim. Cold storage/Defender/actual Nuitka payloads still need the release gate.
Seven-trial median AES-GCM decryption (cached ciphertext): alnum **0.386 ms**, class **0.236 ms**,
digits **0.374 ms**, digits_b **0.383 ms**, letters **0.378 ms**, PP-OCR **6.008 ms**. Median full
warm read/decrypt: **1.041 / 0.774 / 1.021 / 1.048 / 1.010 / 15.420 ms**, in the same order.
Reproduce with `tools/licensing/measure_phase6b.py --output <report.json>`; no model keys enter the report.
Final source gate: `python -m pytest -q --junitxml=agent_work/phase6b-final.xml` — **1,753 collected,
1,743 passed, 8 skipped, 2 xfailed; no failures/errors** (381.70 s). The 90 new focused tests pass.
Readability passes for 31 changed code files; `agent/app.py` and `src/generic/icr.py` retain CRLF.
`web/` passed `npm ci --offline` and `npm run build`; it has no `npm test` script. `docs/` was not updated.

**Phase 6b-2a status (9 October 2026):** the stable MSVC GUI launcher and v2 version-folder
updater are implemented and tested from source and with tiny native TEST executables. The launcher
has no crypto or cleanup; it waits for the installation lock, restores an uncommitted journal,
validates the pointer and launches the selected payload with the original argument tail.
It is **263 lines / 146,944 bytes**, built with `/MT /O1 /W4 /WX` and `/Brepro`, Windows GUI subsystem.
The exact v2 ZIP roots are `CRATOR.exe`, `versions/<version>-<build>/`, `update-manifest.json`;
the installer creates `current.json` (initial previous can equal active). The ZIP does not carry it.
The transport manifest uses the schema below; the inventory remains phase 6b-1's payload-relative
`build` schema. Root transport metadata is authenticated by the signed feed's ZIP digest, rather
than being put outside the payload in its integrity list.
The old trusted payload acts as update helper. A non-shared Windows installation lock is inherited
without a handoff gap; staging and incoming copies are verified before the pointer is switched.
The candidate starts suspended, joins a kill-on-helper-exit job, then resumes. Health must match
app/version/build/nonce and report `integrity: ok`. Durable phases are `prepared`, `waiting`,
`switched`, `started`, `committed`, `rolled_back`; pointer restoration precedes rollback recording.
Committed updates keep current and previous known-good versions; locked obsolete folders are retained.
An already finalized version can be retried only after verifying its signed inventory is identical.
Windows v1/source copies require a website download, and a changed bootstrap requires the installer.
Mac remains assisted. No Nuitka build, installer, production signing or deployment ran in this step.

Final 6b-2a gate: `python -m pytest -q --junitxml=agent_work/phase6b2a-final.xml`:
**1,895 collected, 1,885 passed, 8 skipped, 2 xfailed, zero failures/errors** in **400.759 s**.
Focused update/native gate: **320 passed**, including **33 real launcher tests** and real lock/job
handoff/crash tests. Readability passes for 14 changed code files; launcher C has a maximum of
125 columns. `agent/app.py` retains CRLF, new files are LF. No UI files changed.

Phase 6b-2b must replace the legacy flat-layout build/ZIP and smoke assumptions, compile or reuse
these exact stable launcher bytes, set the actual version/build in both inventory and transport
manifest, include `win32job`, `win32process`, `win32event`, and initialize the pointer in the installer.
A changed launcher hash must trigger installer delivery (since 25 October 2026 the build reuses the frozen
launcher and stops a production build that would change it unless `-NewLauncher` is given:
[[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]). The native dependency proof described below
remains a full-build gate; these launcher tests do not resolve its NumPy initialization failure.

Use **Nuitka Standard 4.2.2**, Python 3.10 x64, MSVC 2022, standalone folder mode and no UPX.
Use Nuitka's supported **multidist** facility for the agent and runner, with lowercase entry wrappers,
then deploy their executable copies beside one shared dependency tree. Put that entire tree in an
immutable version directory. A small stable native `CRATOR.exe` launcher follows an atomically replaced
`current.json`. Keep PyInstaller for development.

**Claude's decisions on review (9 October 2026):**
- **Accepted:** version folders, a stable native launcher, a journaled single-pointer switch,
  user-data paths for work/logs/cache/settings, signed integrity lists, encrypted models,
  Inno Setup (pending the owner).
- **The launcher does no cryptography.** It only reads `current.json`, recovers an uncommitted journal
  to the previous known-good pointer, validates the relative path and launches the payload. That keeps
  it small (target well under 300 lines of C). Integrity is the payload agent's job: its background
  tamper check runs at start, and the update helper verifies the signed list before switching. A
  launcher-side verifier would add a C crypto dependency without changing what a patched payload could
  do.
- **No in-app v1 → v2 bridge.** No school depends on in-app updates from the v1 layout (the v1 feed was
  a private repo that customers cannot reach), so v2 is installed with the installer. The feed's
  `minVersion` for Windows is the first v2 release.
- Built-in library templates are **not** encrypted: their format is CRATOR's own; demo-made templates
  are already locked to the PC.

**Build readiness is conditional.** MSVC compilation and collection were demonstrated, but the small
compiled dependency proof currently aborts during NumPy native initialization. Do not start a full
CRATOR release build until that proof runs successfully. The dependency options below are a concrete
starting configuration, not a claim that the complete application has already passed its gates.

## Scope and evidence

Read: the session's `launch_rules.md`; [[Knowledge/CRATOR/02_Product/Launch Plan|Launch plan]] §1 items
4/9, §3.8, §6 and §8 phase 6; the owner's read-only `future.md` §5.1/§5.10; both Windows specs,
`agent/build_with_ui.bat`, both Windows smoke scripts and `macos/CRATOR-macOS.spec`; the live updater
and [[Knowledge/CRATOR/05_Decisions/ADR-006 - Manifest Based Windows Updates|ADR-006]]; inventory
§1/§2/§15. Code references below describe the worktree inspected on 9 October; another session is
editing/testing it, so line numbers are observations, not permanent anchors.

All experiments and evidence are beneath:

```text
C:\Users\Siddh\AppData\Local\Temp\claude\d--AI-Models-OMR-CRATOR-GENERIC-MODE-OMR\
c5a55591-4a37-4fb2-b911-35d9d12f0e9a\scratchpad\codex\p6a\
```

The line break above is for readability. `N:` was temporarily mapped to that directory for the proof.
Evidence includes `nuitka-dry-run.json`, `nuitka-install.log`, `nuitka-version.txt`, `nuitka-help.txt`,
`nuitka-plugins.txt`, before/after package snapshots, `proof-command.json`, compilation XML/logs/timings,
`proof-runtime-and-inventory.json`, `single-runtime.json`, `model-timing.json`,
`source-model-loads.json` and `pytest.log`.
No application build, installer installation, production signing, publishing or commit was performed.
No existing `gemini_config.json` was opened or copied.

### Verified toolchain

| Check | Observation |
|---|---|
| Current stable compiler | **4.2.2**, PyPI upload **2026-09-22 14:25:53 UTC**; 17 calendar days old on 9 October, meeting the two-week requirement. The downloads page independently names 4.2.2. |
| Python | The requested interpreter is **3.10.19**, Anaconda, AMD64. Nuitka's manual explicitly includes Python 3.10. |
| MSVC | `vswhere -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64` found Build Tools **17.14.36414.22** at the specified 2022 directory. Nuitka `--version` and SCons both selected **cl 14.3**. Use `--msvc=14.3`, rather than relying on automatic fallback to a downloaded compiler. |
| PC | CIM reports i7-14700K, **20 physical / 28 logical cores**, 68,448,137,216 bytes RAM, approximately 64 GiB. |
| Installation permission | `python -m pip install --dry-run --report ... nuitka==4.2.2` proposed only **Nuitka-4.2.2**. The subsequent pinned install succeeded. Before/after package inventories show only Nuitka added; nothing existing replaced, upgraded or removed. No ordered-set or zstandard installation was needed. |
| Own checks | `python -m nuitka --version`, `--help` and `--plugin-list` completed. These outputs, rather than old command examples, establish the available options/plugins. |
| Extra downloaded helper | Nuitka downloaded Dependency Walker `depends22_x64.zip` to the scratchpad cache. It did not download a C compiler or change application dependencies. |
| Installer availability | No `ISCC.exe`/`makensis.exe` on PATH, standard Program Files directories absent, no Inno/NSIS uninstall registration in HKLM/HKCU. Neither installer compiler was found; neither was installed. A separately stored portable compiler has not been exhaustively searched for. |

Sources: [Nuitka downloads](https://nuitka.net/doc/download.html),
[PyPI 4.2.2 metadata](https://pypi.org/pypi/Nuitka/4.2.2/json),
[manual: Requirements](https://nuitka.net/user-documentation/user-manual.html#requirements), and the
local tool outputs above. Pin 4.2.2 for phase 6; do not silently move to a release candidate or newer hotfix.

### Small proof: what passed and what did not

The tiny program imports NumPy, OpenCV and ONNX Runtime, does a small array/image operation, and
attempts a two-process spawn pool. It also attempts loading PP-OCR from bytes when given its model
path. This is independent of CRATOR's source modules and UI.

The first successful C compilation took **138.65 s at `--jobs=8`**, compiling 216 C files with zero
cache hits. Subsequent small changes used the same cache, approximately 75–83 s. The initial attempt
at the full scratchpad pathname failed on a long module-cache filename; the drive mapping fixed that
build-path problem. Keep release build/cache paths short, and record the mapping in the build log.

The first entry wrappers were `CRATOR.py`/`CRATORRunner.py`. The compiled executable rejected its name
as `crator`. Inspection of installed Nuitka 4.2.2's `tree/ReformulationMultidist.py` explains it:
runtime dispatch uses Windows `os.path.normcase`, while the generated comparisons keep script stem
case. **Wrappers must be `crator.py` and `cratorrunner.py`**. The distributed EXE names may be uppercase.
This workaround uses normal inputs; it does not patch Nuitka.

The collected folder, before the second executable copy, contained **41 files / 158,789,304 bytes**.
It included `cv2/cv2.pyd`, NumPy's extensions/OpenBLAS DLL, `onnxruntime/capi/onnxruntime.dll`,
`onnxruntime_providers_shared.dll`, the ORT `.pyd`, Python DLLs and VC runtime DLLs. The filesystem and
XML report both confirmed **no `opencv_videoio_ffmpeg*.dll`**. Two byte-identical executable copies
were placed in the same folder; no dependency directories were merged.

**Runtime failed.** Both entry names passed the name-dispatch stage, but execution aborted before
the pool or ORT session. Importing OpenCV first produced Windows `0xC0000409`, reported in `ucrtbase.dll`.
Importing NumPy first with faulthandler localized the failure to initialization with
`numpy._core._multiarray_umath` loaded, exiting with `Fatal Python error: Aborted`. Restricting OpenBLAS
threads/CPU features did not solve it. This does not establish working packaged DLL loading or spawn.
An otherwise equivalent **single-main diagnostic** also compiled successfully (76.01 s with cache)
and aborted at the same NumPy stage. Multidist is therefore not the sole cause. Final two-name runs
and the single-main run were captured in the evidence JSON files, including exit code **3** and
faulthandler output. With the runner copy, the final proof folder is 42 files / 175,659,704 bytes.
Retain the minimal reproduction for a later environment/Nuitka diagnosis; do not add hand-copied DLLs
or downgrade the owner's working packages as an assumed fix.

An additional environment issue: metadata contains **opencv-python 4.12.0.88 and
opencv-contrib-python 4.10.0.84**, sharing `cv2`; the source runtime reports cv2 **4.12.0**. Nuitka sees
both distributions and many contrib namespaces. OpenCV's own packaging instructions say to install
one flavor. This is a release-environment risk, **not a demonstrated cause of the NumPy abort**.
Prepare an owner-approved, separately locked release environment later; leave `omr` intact.
[OpenCV package instructions](https://pypi.org/project/opencv-python/).

## Executables and dependency configuration

### Supported shared distribution

Nuitka's [Use Cases: Multidist](https://nuitka.net/user-documentation/use-cases.html#multidist) explicitly
supports repeated `--main`, a single combined binary, and copies/renames selecting entry points. It
also explains that sharing folders from independently compiled standalone builds was not supported.
Therefore prefer multidist. **Do not merge two separate dists by overwriting same-named DLLs**: different
compiled module/resource inventories and DLL identities can collide.

Generate lowercase wrappers in the isolated build source tree:

```python
# crator.py
if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    from agent.run_server import main
    main()
```

```python
# cratorrunner.py
if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    from main import main
    main()
```

The second wrapper requires a small later refactor: expose `main.main()` containing the existing
guarded entry sequence; keep source `python main.py` behavior and early `freeze_support()` unchanged.
Compiling `--main=agent/run_server.py --main=main.py` directly would select stems `run_server`/`main`,
not the required CRATOR names. `--output-filename` alone is not an entry-name remapping facility.

Compile once, copy the generated binary to payload `CRATOR.exe` and `CRATORRunner.exe`, and retain
every collected dependency at its generated relative path. Both contain both entry-point code bodies;
they select behavior by invocation name. This shares the DLLs, although the executable itself is
stored twice. Sign the payload executable once and copy the signed bytes to both names.

### Packages/options to retain

This table was checked against the **installed 4.2.2** package configuration, plugin source and help,
plus CRATOR's imports/specs/self-test. Native collection does not imply a runtime pass; only the small
subset above was built. Standard plugins `implicit-imports`, `anti-bloat`, data/DLL collection and
delvewheel handling supply most hooks. There is no separate modern `numpy`, `cv2` or `onnxruntime`
plugin in the actual plugin list.

| Dependency | Build treatment and required runtime evidence |
|---|---|
| NumPy 2.2.6 | Standard configuration and delvewheel handling collect native extensions/OpenBLAS. No `--enable-plugin=numpy`. Prove import, numeric operations and CPU baseline compatibility; presently blocked by native abort. |
| OpenCV 4.12.0 | Standard `cv2` implicit imports/loader patches; exclude the video FFmpeg DLL by destination glob. Prove image decode, warp, ArUco/markers where used and DNN inference. Resolve overlapping wheel metadata in a separate release environment. |
| ONNX Runtime 1.23.2 (to 2.3.3) | Standard configuration collects `capi/onnxruntime*` DLLs; include `onnxruntime.capi` to cover session/provider imports. Use `CPUExecutionProvider`; exclude unused tools/quantization/transformers, not the CPU session API. Prove a real bytes-based PP-OCR inference in the built app. |
| ONNX Runtime DirectML 1.23.0 (ADR-059, with the owner's go) | `onnxruntime-directml==1.23.0` replaces `onnxruntime==1.23.2` (same `onnxruntime` module; its processor output was proven bit-identical on 6,152 lines). Its `capi/DirectML.dll` (18.5 MB, Microsoft-signed, DirectML 1.15.4) does not match the `onnxruntime*` DLL rule; onnxruntime delay-loads it from its own folder. Since 2.4.0 `build/nuitka/crator.nuitka-package.config.yml` (`--user-package-configuration-file`, module `onnxruntime.capi`, prefix `DirectML`) puts it at `onnxruntime/capi/DirectML.dll`; `check_payload` refuses a payload without it (or with another copy) and the packaged self-test `graphics_card_part` checks it as Settings finds it. The app must keep running with plain `onnxruntime` (processor, no error). |
| ReportLab 5.0.1 | `--include-package=reportlab.graphics.barcode` for string-imported barcode widgets, and `--include-package-data=reportlab` for fonts/data. Its configuration covers barcode widgets/settings but is not a complete font-data promise. Exercise all widgets, font metrics, embedded TTF fonts and designer/evaluation PDFs. |
| pypdfium2 5.1.0 | Standard entries include `version.json` for `pypdfium2` and `pypdfium2_raw`, and the raw PDFium DLL. Keep their generated package locations; include package data and prove rasterization on a machine without Python. |
| zxing-cpp 3.1.1 (`zxingcpp`) | Include `zxingcpp`; normal extension-module dependency analysis collects its native dependencies. No named plugin/config entry was found for it. Prove QR and 1D decode in both executables. |
| xlsxwriter / openpyxl / pandas | Include `xlsxwriter` and `openpyxl` for dynamic export/read paths; follow pandas normally. Preserve their actual pinned versions from the environment lock. Exercise workbook creation/readback; do not exclude pandas. |
| Matplotlib 3.10.7 | Enable `matplotlib`, set **`MPLBACKEND=Agg` at build time**, include `matplotlib.backends.backend_agg`, retain `mpl-data` and font data. The plugin reads this backend and writes a matching matplotlibrc. No invented `--matplotlib-backend` option. Keep application imports lazy; inclusion in the binary must not add an eager import. |
| FastAPI / uvicorn / starlette | Include FastAPI/Starlette and uvicorn's dynamic loops/lifespan/protocol modules. Standard uvicorn configuration supplies those implicit imports. Use the existing app object, no reload or extra uvicorn worker process. Include `python-multipart`'s import modules needed by forms. Prove UI/assets, OpenAPI, multipart, SSE/WebSocket paths used by the app. |
| pywin32 312 | Include `win32com.client`, `pythoncom`, `pywintypes`, `win32timezone`, `win32cred`, `win32crypt`. The `win32com` entry adds `win32comext` to import discovery. Verify COM and credential/DPAPI imports and native DLLs. Access export still requires an installed matching Access/ACE provider; packaging pywin32 does not install it. |
| cryptography 50.0.2 | Follow Python/Rust extension imports; package-native dependency analysis handles backend libraries. Include `cryptography` explicitly for dynamic crypto paths. Prove AES-GCM, Ed25519 and DPAPI-backed storage using disposable TEST material. No private release key belongs in the application. |
| multiprocessing | 4.2.2 lists `multiprocessing` as **automatically enabled**. Preserve early freeze-support entry handling. Test the runner's spawn pool (`src/generic/runner.py`) and evaluation's spawn pool (`agent/api_eval.py`) independently. `sys.executable` is the application EXE, never a generic interpreter for `-c`/`-m`. |

Pinned upstream configuration for review:
[standard.nuitka-package.config.yml, tag 4.2.2](https://github.com/Nuitka/Nuitka/blob/4.2.2/nuitka/plugins/standard/standard.nuitka-package.config.yml).
The longer per-package conclusions above also come from the installed file and CRATOR code, not an
assumption that upstream configuration guarantees every application path.

### Exact proof command and proposed release command

The proof used this option set, with each argument passed separately, not PowerShell's
`--option=(Join-Path ...)` syntax:

```powershell
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -m nuitka `
    --mode=standalone --msvc=14.3 --jobs=8 `
    --main=N:\crator.py --main=N:\cratorrunner.py `
    --output-dir=N:\proof --report=N:\proof-report.xml `
    '--noinclude-dlls=*opencv_videoio_ffmpeg*.dll' `
    '--nofollow-import-to=pyzbar,torch,torchvision,torchaudio,transformers,scipy,sklearn,matplotlib,pytest,IPython,onnxruntime.tools,onnxruntime.quantization,onnxruntime.transformers' `
    --include-windows-runtime-dlls=yes --disable-plugin=upx --assume-yes-for-downloads
```

The release command below is **planned, not executed**. `$Source`, `$Assets`, `$Out` and `$Report` are
absolute short paths in an isolated release workspace; `$Python` is its locked Python 3.10 interpreter.
`$Assets` contains only allow-listed prepared data, already encrypted where required.
`$Version4` is a validated four-component numeric Windows version, `$Company` is the owner's declared
publisher name, and `$Version`/`$BuildId` are the validated release identity.

```powershell
$env:MPLBACKEND = 'Agg'
$nuitkaArgs = @(
    '-m', 'nuitka', '--mode=standalone', '--msvc=14.3', '--jobs=12',
    ('--main=' + (Join-Path $Source 'crator.py')),
    ('--main=' + (Join-Path $Source 'cratorrunner.py')),
    ('--output-dir=' + $Out), ('--report=' + $Report),
    '--enable-plugin=matplotlib', '--disable-plugin=upx',
    '--windows-console-mode=attach', '--include-windows-runtime-dlls=yes',
    ('--company-name=' + $Company), '--product-name=CRATOR',
    ('--file-version=' + $Version4), ('--product-version=' + $Version4),
    ('--file-description=CRATOR ' + $Version + ' ' + $BuildId),
    '--python-flag=isolated', '--python-flag=safe_path',
    '--include-module=main', '--include-module=zxingcpp',
    '--include-module=matplotlib.backends.backend_agg',
    '--include-module=pythoncom', '--include-module=pywintypes',
    '--include-module=win32timezone', '--include-module=win32cred', '--include-module=win32crypt',
    '--include-package-data=reportlab', '--include-package-data=pypdfium2',
    '--include-package-data=pypdfium2_raw',
    '--noinclude-dlls=*opencv_videoio_ffmpeg*.dll',
    '--nofollow-import-to=pyzbar,barcode_utils,cupy,cupyx,scipy,skimage,sklearn,tensorflow,torch,torchaudio,torchvision,transformers,IPython,jupyter,notebook,pytest,src.tools.train_icr,onnxruntime.tools,onnxruntime.quantization,onnxruntime.transformers',
    ('--include-data-dir=' + (Join-Path $Assets 'ui') + '=CRATOR_Files/ui'),
    ('--include-data-dir=' + (Join-Path $Assets 'templates') + '=CRATOR_Files/templates'),
    ('--include-data-dir=' + (Join-Path $Assets 'models') + '=CRATOR_Files/src/generic/models'),
    ('--include-data-dir=' + (Join-Path $Assets 'legal') + '=CRATOR_Files/legal'),
    ('--include-data-files=' + (Join-Path $Assets 'telemetry.v1.json') + '=CRATOR_Files/licensing/schema/telemetry.v1.json'),
    ('--windows-icon-from-ico=' + (Join-Path $Source 'web/public/icon.ico'))
)
foreach ($package in @(
    'agent', 'src.engine', 'src.generic', 'src.design', 'src.scoring', 'src.drawer',
    'src.utils', 'src.licensing', 'onnxruntime.capi', 'reportlab.graphics.barcode',
    'xlsxwriter', 'openpyxl', 'fastapi', 'starlette', 'uvicorn', 'win32com.client', 'cryptography'
)) {
    $nuitkaArgs += '--include-package=' + $package
}
& $Python @nuitkaArgs
if ($LASTEXITCODE -ne 0) { throw 'Nuitka failed' }
```

Set the current version/company/product Windows metadata through supported help options in the
script, with validated values. `attach` is the proposed mode: it uses an existing parent console
without deliberately creating one. **Piped runner progress without a parent console is unverified**;
inspect/test the installed `build/static_src/HelpersConsole.c` behavior in that case before accepting
this option. The proof used the default `force`, not `attach`. Existing `CREATE_NO_WINDOW` flags in
the agent cover the picker/taskkill helpers, not its main runner/contact launches. Add suitable
Windows launch options there if the artifact tests require them; test all spawn children for window
flashes and captured stdout/stderr. Consider `force` plus explicit `CREATE_NO_WINDOW` as the fallback,
and do not choose `disable` without proving the progress stream. Do not use
`--deployment`, strip docstrings, enable LTO/PGO or change CPU ISA for the first accuracy baseline.

`--noinclude-dlls` matches **destination** names; the leading `*` covers nested and root destinations.
Assert the final filesystem/report excludes FFmpeg, pyzbar, zbar/libiconv payloads and plain ONNX files.
`src/generic/zones.py:32-43` catches missing optional pyzbar; zxing-cpp remains primary. The root
`barcode_utils.py` is the old pyzbar helper, not `src/generic/barcode_utils.py` as the inventory suggests.
Exclude it too. Windows specs/build scripts still deliberately collect pyzbar, and still have
`upx=True`; do not reuse those collection instructions for this release.

## Runtime paths: required changes before a build

Nuitka documents module/function **`__compiled__`**, and deliberately does not promise `sys.frozen`.
4.2's changelog also removes leaked `sys.frozen` from multiprocessing. `_MEIPASS` is a PyInstaller
detail. Never make security decisions from it.
[Nuitka tips: Detecting compilation](https://nuitka.net/user-documentation/tips.html#detecting-nuitka-compilation-at-runtime),
[4.2 changelog](https://nuitka.net/changelog/Changelog.html).

Add one lightweight `src/runtime_paths.py` shared by the agent and runner:

- `is_packaged()`: PyInstaller's `getattr(sys, "frozen", False)` **or the helper module's own**
  `"__compiled__" in globals()`. In this product, release compilation is standalone; if accelerated
  mode is later introduced, distinguish it explicitly using build metadata. Do not look for a global
  in some unrelated caller, or set `sys.frozen` manually to influence third-party code.
- `payload_root()`: in Nuitka standalone, the directory of `sys.executable`; source uses the repository.
- `resource_root()`: Nuitka payload's `CRATOR_Files`; retain the correct PyInstaller `_MEIPASS` branch
  for its internal data and the existing Mac bundle behavior. Source uses the repository's assets.
- `install_root()`: validate versioned layout, then return the parent of `versions`; never return the
  payload directory as the installation root. Source/development and old packages have explicit branches.
- `runner_path()`: payload's sibling `CRATORRunner.exe`, never the stable root launcher.
- source-only resource/model/API/feed/test-key overrides must be ignored by enforced compiled builds.
  A writable user-data override can remain available; it cannot alter keys, binaries or immutable resources.

Data placements are deterministic: prepared UI from `web/dist` at `CRATOR_Files/ui`; built-in template
assets/config at `CRATOR_Files/templates`; encrypted model assets/dictionary/notices at
`CRATOR_Files/src/generic/models`; legal texts at `CRATOR_Files/legal`; telemetry schema at
`CRATOR_Files/licensing/schema`. ReportLab/Matplotlib/PDFium data retain Nuitka's package-relative
locations. Resolve these from the helper, not the current working directory. In particular, replace
`main.py`'s relative default/contact template directories with resource-based defaults, while preserving
user-supplied relative input/output paths and CLI semantics.

### Complete production occurrence inventory

The live repository scan used `sys.executable`, `_MEIPASS`, `getattr(..., "frozen", ...)` and
`__compiled__` across Python files. Dataclass `frozen=True`, frozensets and comments are not runtime checks.

| File and observed lines | Reliance | Exact proposed change |
|---|---|---|
| `agent/run_server.py:49-50,97-98,115` | EXE directory/CWD, resource and UI selection | Use packaged/path helper; stop using CWD for resource lookup; select writable log/work paths before logging/config initialization. |
| `agent/app.py:211-212,1536` | Resource and UI roots | Use canonical resource helper. Keep seeded settings separate from immutable resources. |
| `agent/app.py:1668` | Updater installation root from `sys.executable` | Use validated install root, two levels above the versioned payload. |
| `agent/app.py:2075,2077,2084` | Frozen runner versus `python main.py`, Mac same-executable worker | Nuitka chooses sibling payload runner; preserve explicit Mac behavior; interpreter-plus-script only in source. |
| `agent/updater.py:136,149,350` | Feed overrides/allowed test HTTP URLs; packaged updater enablement | Use `is_packaged()` for all three, so compiled releases cannot enable development feed overrides. |
| `src/build_info.py:15` | Source environment enforcement override | Use packaged helper and compile `LICENSING="enforce"`; add build/model metadata in staged source only. |
| `src/licensing/config.py:11,15` | API/site environment overrides | Reject overrides in both Nuitka and PyInstaller production modes. |
| `src/licensing/keys.py:14,26` | Source TEST release/licence key switches | Source-only guards use helper; reject test kids in release preflight and packaged startup. |
| `src/licensing/fingerprint.py:216` | Fake fingerprint override | Source-only guard uses helper. |
| `src/licensing/usage.py:99` | Different unknown-usage-field behavior in source | Use helper; preserve strict compiled behavior. |
| `src/licensing/telemetry.py:12-19` | `_MEIPASS`, EXE folder and source resource/schema root | Delegate to helper; immutable legal/schema must not come from a writable cache or release resource override. |
| `src/generic/icr.py:125-127` | PyInstaller model fallback | Shared model resource resolution; encrypted release bytes loader, plain source branch. |
| `src/generic/handwriting_local.py:81-83` | PyInstaller PP-OCR model fallback | Same helper; model availability checks must accept encrypted asset names, not require a missing plain `.onnx`. |
| `src/scoring/checked_sheets.py:952-954` | Font candidates under `_MEIPASS`, EXE/CRATOR_Files/Mac Resources | Canonical packaged resource/font lookup; retain Mac/PyInstaller compatibility. |
| `src/utils/self_test.py:116,364` | Template root and packaged-report flag | Helper-based paths/reporting; fail if a required shipped template is absent, instead of silently skipping it. Validate required compiled module inventory, since filesystem walking alone can undercount embedded modules. |
| `barcode_utils.py:28` | Mac zbar `_MEIPASS` lookup | Excluded from this Windows release; retain source/Mac behavior until that separate migration. |
| `macos/launcher.py:172-173` | Frozen bundle and EXE path | (1.1) Superseded: since 2.0 `macos/launcher.py` has compiled entry points for the Nuitka payload (ADR-032). Still no Windows version-folder inference in a Mac bundle. |
| `macos/runtime_hook.py:24,35` | `_MEIPASS`/EXE bundle for native libs/certificates | (1.1) Retired to `macos/legacy_pyinstaller/`; the 2.0 launcher builds the certificate store itself. |
| `macos/access_export/backend.py:92,96` | Bundle root and executable for Java helper | Preserve current Mac root branches; do not move the JAR/JRE to the Windows payload. |

`main.py:217-221` and `agent/run_server.py:146-151` call freeze support; they do not test `sys.frozen`,
but must remain early entry barriers. Spawn context sites include `src/generic/runner.py` and
`agent/api_eval.py:387`. Application subprocesses must inherit the active payload version, not follow
`current.json` mid-batch.

Remaining direct `sys.executable` occurrences are **source test/development subprocess launchers**:
`tools/bench_speed.py:39`, `tools/licensing/measure_phase2.py:22`,
`tools/licensing/measure_phase3.py:201,224`; and tests in `test_demo_batches`, `test_current_omr_samples`,
`test_demo_templates`, `test_demo_review`, `test_ai_unsure`, `test_handwriting_choice`,
`test_followups_round3`, `test_results_round3`, `test_licence_runner`, `test_matplotlib_lazy_import`,
`test_phase0_compatibility`, `test_phase4_review`, `test_scoring_pdf`, `test_scoring_regressions` and `test_usage`.
Their interpreter invocations stay source-only; a new release comparison harness accepts an explicit
runner EXE rather than substituting an EXE for Python's `-c`/`-m` command.

Test-only frozen/MEIPASS simulations occur in `test_build_info`, `test_licence_manager`,
`test_licence_attacks`, `test_signed_updates`, `test_update_attacks`, `test_usage` and
`macos/tests/test_launcher`. Extend those tests for the helper's compiled case and actual artifact
execution; a `sys.frozen=True` test alone does not cover Nuitka.

## Release layout and crash-safe updates

### Options considered

| Option | Benefit | Problem / decision |
|---|---|---|
| Extend current managed paths for loose root DLLs/`.pyd` files | Small initial change; old shortcut name retained | Every native file becomes another delete/copy crash window; obsolete DLL cleanup needs an exact inventory; running DLLs can be locked. Complete exception rollback does not handle sudden process termination/power loss. Reject for the release contract. |
| Put a complete runtime under `CRATOR_Files` and replace that directory | One recognizable managed tree | Directory rename/delete can fail on loaded DLLs; switching root agent and runtime remains a multi-operation transaction. Would still need a durable journal and recovery launcher. |
| Immutable version folder + stable launcher + one pointer replacement | No in-use DLL overwrite; full old version remains; shortcut never moves; rollback selects old directory | Adds a small native bootstrap and schema migration. **Recommended**, matching future.md §5.10. |

Current actual updater contract (`agent/updater.py:45-54,302-334`) is:

```text
MANAGED_PATHS = CRATOR.exe,
                CRATOR_Files/CRATORRunner.exe,
                CRATOR_Files/ui,
                CRATOR_Files/templates,
                update-manifest.json
SEEDED_PATHS  = CRATOR_Files/gemini_config.json
EXPECTED_ROOTS = {CRATOR.exe, CRATOR_Files, update-manifest.json}
```

It downloads under user data, validates ZIP limits/roots and manifest version/paths, then starts the
staged new `CRATOR.exe --apply-update`. That helper waits for the old PID, backs up each managed path,
deletes/copies it and starts the replacement. Health checks identity/version; a caught failure restores
the backed-up set (`:902-987`). It is useful exception rollback, **not a crash-safe multi-file commit**.
Legal/schema/models are currently embedded in onefile EXEs rather than independently managed files.

### Recommended installation

```text
%LOCALAPPDATA%/Programs/CRATOR/              # default; Program Files/CRATOR for per-PC
  CRATOR.exe                              # stable small native GUI bootstrap; no Python DLLs here
  current.json                            # mutable atomic pointer + previous known-good reference
  install.json                            # installer-generated scope/bootstrap metadata
  update-state.json                       # durable pending transaction / commit recovery journal
  installer/unins000.exe                   # installer-generated uninstaller and its data
  versions/
    1.2.3-build123/                        # illustrative version/build ID
      CRATOR.exe                          # Nuitka agent entry, from agent/run_server.py
      CRATORRunner.exe                    # same binary, main.py runner entry
      python310.dll, *.dll, *.pyd, ...     # actual Nuitka layout retained, including package subdirs
      cv2/, numpy.libs/, onnxruntime/, ...
      update-manifest.json                # immutable copy of this version's transport contract
      CRATOR_Files/
        ui/, templates/, legal/
        licensing/schema/telemetry.v1.json
        src/generic/models/*.onnx.enc
        src/generic/models/ppocr/*.onnx.enc, *.dict.txt
        integrity.json, integrity.json.sig
    <previous-known-good>/                # retained until rollback no longer needs it

%APPDATA%/CRATOR/                          # user_data_dir(): follows the user
  templates/, drafts/, design_assets/, print_data/, settings/gemini_config.json
%LOCALAPPDATA%/CRATOR/                     # local_data_dir(): this PC only
  agent_work/, logs/CRATOR.log, cache/matplotlib/, recent_runs.json
  licence/ (state, lease, ticket claims, usage/crash queues), updates/
```

The stable launcher and payload agent share the visible filename but have different jobs. Shortcuts
target **installation-root `CRATOR.exe`**, with a fixed install-root working directory. Direct runner
calls target the active payload sibling. The bootstrap is a small MSVC C/Win32 program with static
runtime linkage (`/MT`), no Python dependency or onefile unpacking. It validates a bounded relative
version path, rejects reparse points/path escape, preserves argument quoting, launches the payload,
and performs journal recovery before an ordinary launch. Its update/recovery behavior needs tests;
it has not been implemented or built in this phase. Recovery must verify signed inventories using
the same pinned release public keys and a reviewed static Ed25519 implementation; it cannot depend
on importing DLLs from an unverified candidate. Choose/pin that small native verifier dependency in
implementation, rather than writing a new cryptographic primitive.

New ZIP roots are exactly **`CRATOR.exe`, `versions/`, `current.json`, `update-manifest.json`**.
The ZIP has one declared version directory, a fresh-install pointer, and the bootstrap. The installer
adds install metadata/uninstaller/journal. The root transport manifest is not the live installed
manifest: the installed copy is inside the immutable version. Ordinary updates do not copy the ZIP's
fresh-install pointer over existing state or replace the stable launcher. Require its bytes/hash to
match the installed bootstrap; a bootstrap upgrade uses the installer.
An installer that changes bootstrap bytes must handle its separate atomic file replacement and
recovery, and cannot silently retain old lists that require the previous bootstrap hash. Initially
keep the bootstrap fixed across v2 releases; require an explicit bootstrap-migration design/test
before its first upgrade. Ordinary payload updates retain the single-pointer transaction below.

Proposed root `update-manifest.json` v2 (example values):

```json
{
  "schemaVersion": 2,
  "appId": "crator-omr",
  "platform": "win-x64",
  "version": "1.2.3",
  "buildId": "build123",
  "layout": "versioned-nuitka",
  "payloadRoot": "versions/1.2.3-build123",
  "managedPaths": ["versions/1.2.3-build123"],
  "seededPaths": [],
  "bootstrap": {"version": 1, "path": "CRATOR.exe", "sha256": "<64 lowercase hex>"},
  "integrityPath": "versions/1.2.3-build123/CRATOR_Files/integrity.json"
}
```

The downloader's already signed `release.json` authenticates ZIP size/hash; the v2 transport contract
is inside those ZIP bytes. Do not trust manifest-supplied arbitrary managed paths: validate every
field against the supported layout and version/build naming rules. The immutable version copy is
also covered by integrity. Avoid hash cycles: the manifest names the integrity file, but does not
contain its hash; integrity does contain the version's manifest hash.

### Transaction and recovery

1. Preserve existing signed-feed verification, greatest-seen version, paid/free coverage, lab policy,
   install-time re-fetch and activity guards from ADR-006. Acquire a cross-process installation lock.
2. Stream/verify the ZIP in Local AppData staging (`updates/s-<8 hex>/pkg`). Extract with existing limits
   plus duplicate/case-alias,
   Windows device/ADS/trailing-dot checks. Reject symlinks/reparse points and unexpected code/assets.
   Validate v2 layout and the signed integrity list **before executing new code**.
3. Copy the **complete** payload to a uniquely named incoming directory on the installation volume;
   verify it again against the signed list. The Local AppData staging volume may differ from the install
   volume, so do not call a cross-volume move the atomic step. Finalize the directory under `versions`
   only after copy/verification completes. Leave the old payload untouched.
4. Flush a bounded transaction journal containing old/new pointers, target version/build, health nonce
   and recovery phase; save a known-good previous pointer. It must not depend on best-effort UI status.
   Wait for agent, runner, evaluation and handwriting children to stop, not just an arbitrary old PID.
5. Write/flush `current.json.tmp` on the same volume, then replace `current.json` in one rename/replace
   operation. This is the visibility commit. The pointer contains both active and previous references;
   a half-written pointer must never be published.
6. Start the exact new payload agent. Require health identity **and version/build**, expected instance
   nonce, and **integrity completed successfully**. Ordinary `/health` can appear before background
   validation; it is not sufficient to commit an update. A pre-existing server on the port cannot
   satisfy the candidate check. Persist journal `committed` before releasing the lock.
7. Failure: stop the candidate process tree, atomically restore the old pointer, verify the old payload,
   restart it and persist `rolled_back`. Never reduce the greatest authenticated release version seen.
8. If the helper crashes or power is lost, the stable launcher sees an uncommitted journal after the
   lock owner exits and restores the previous validated pointer before launching. A launch while the
   helper is alive waits/reuses its candidate; it must not independently roll back a live transaction.
   Recover from prepared, pointer-switched and commit-recorded phases idempotently. A damaged pointer
   uses the durable previous reference, never "the newest folder I can find".
9. Delete the ZIP after extraction and verification. Remove staging after commit, rollback or failure,
   and remove a failed incoming copy immediately. Prune after commit or rollback, retaining active and
   previous. Under the installation lock, sweep old/new staging names in Local and legacy Roaming,
   and unreferenced `versions/in-*` and `versions/incoming-*`. A below-normal background thread tries
   the lock once at agent start and skips if busy; locked files can be retried next launch.

Flush ordering and recovery make the power-loss design defensible; a rename alone is not a guarantee
against faulty storage. Windows replacement has documented sharing/error cases and requires same-volume
files. Handle/retry them and retain the journal. `ReplaceFileW`'s `REPLACEFILE_WRITE_THROUGH` flag is
documented as unsupported; do not claim it makes a transaction durable. Use explicit file flushes and
a tested `MoveFileExW(REPLACE_EXISTING | WRITE_THROUGH)`/replacement abstraction, with disk-fault tests.
[ReplaceFileW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-replacefilew),
[MoveFileExW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw).

**Migration:** the existing v1 updater cannot accept v2 roots or manage the native runtime. Recommend
one installer upgrade into the new default location, preserving user data and changing shortcuts.
Do not offer a v2 ZIP to an old v1 helper as though it were compatible. Set the feed's `minVersion`
to the first v2-capable version and give earlier Windows copies an installer download path. The
current feed's minimum is shared with Mac: choose the version policy with the owner or add an explicit
platform-aware compatibility schema before publishing. A v1 bridge release is possible but costs an
additional deployment/rollback test and is not the first recommendation.

### Read-only-safe runtime and labs

For installed Windows releases, use `local_data_dir()` (`%LOCALAPPDATA%/CRATOR`) for work/log/cache
state, licence files, update work and recent runs, even when the program directory is writable.
This satisfies §6.3a's required fallback
and prevents state from being stranded in an old version. Source runs can keep their established
developer behavior. Select these paths before `AgentConfig.base_work_dir` is evaluated and before
the rotating log handler opens its file; changing CWD afterwards cannot repair the current class-level
`Path("./agent_work").resolve()` default. Set `MPLCONFIGDIR` to the writable cache before lazy import.

Gemini settings move to user-data settings and preserve existing values through an explicit, tested
installer/runtime migration. Generate a blank seed from build-owned defaults; **never package or read
the developer's live config as a build input**. Existing credentials retain their Credential Manager
target. User templates stay in Roaming; licence state and usage stay on this PC in Local AppData.
User results stay where the user chose; do not relocate them with the application.

Per-PC installation uses Program Files ACLs, enables **HKLM `Software\CRATOR\DisableUpdates=1` DWORD**,
and lets IT run the same installer silently for updates. Each Windows user keeps separate work/logs;
the installer running as SYSTEM must not seed a licence or settings in SYSTEM's profile. An ordinary
user with a read-only program directory never attempts elevation or relaxes ACLs. Show the existing
IT-managed update message. If a portable directory is read-only without an explicit policy, report
that installation requires the installer/IT route before download/replacement.

## Integrity list

Generate `versions/<id>/CRATOR_Files/integrity.json` with strict schema and paths relative to the
**installation root**, so the stable bootstrap and both payload EXEs are covered. Example, abbreviated:

```json
{
  "v": 1,
  "appId": "crator-omr",
  "platform": "win-x64",
  "version": "1.2.3",
  "buildId": "build123",
  "kid": "release-current",
  "payloadRoot": "versions/1.2.3-build123",
  "files": [
    {"path": "CRATOR.exe", "size": 123456, "sha256": "<64 lowercase hex>"},
    {"path": "versions/1.2.3-build123/CRATOR.exe", "size": 23456789, "sha256": "<64 lowercase hex>"},
    {"path": "versions/1.2.3-build123/CRATORRunner.exe", "size": 23456789, "sha256": "<64 lowercase hex>"},
    {"path": "versions/1.2.3-build123/CRATOR_Files/src/generic/models/ppocr/PP-OCRv6_small_rec.onnx.enc", "size": 21159415, "sha256": "<64 lowercase hex>"}
  ]
}
```

EXE sizes/hashes/version/kid here are examples, not measurements or provisioned production key ids.
Use sorted forward-slash paths, nonnegative exact byte sizes and SHA-256 of **final shipped bytes**.
Reject unknown fields, duplicate JSON keys, duplicate/case-equivalent paths, absolute/escaped paths,
reserved device names, ADS, reparse points and invalid hashes. Bound JSON size/file count using the
actual inventory; the existing signer permits non-release manifests up to 16 MiB.

Write deterministic UTF-8 JSON, then have the owner sign its **exact bytes**, including its chosen newline:

```powershell
& $Python licensing/tools/sign_release.py `
    --manifest $IntegrityPath --key $OwnerEncryptedReleaseKeyPath
```

This existing tool prompts for the encrypted Ed25519 key passphrase, requires a known release `kid`,
and writes `integrity.json.sig` containing base64url detached signature plus newline. It does **not**
canonicalize an existing manifest or sign a JSON envelope. Runtime uses
`src.licensing.releases.verify_signed_manifest` with release public keys and an explicit
`max_bytes=16 * 1024 * 1024`, then validates this distinct integrity schema. Its default limit is
only 64 KiB for the feed, so reusing the default would reject a larger valid inventory. Do not apply
`validate_release`, whose field set is for `release.json`.
Use TEST fixture keys only for offline attack tests; no production private-key handling in phase 6a.

### Included and excluded files

Include all active shipped EXEs/DLLs/`.pyd`, package data, UI assets/fonts, built-in templates/config,
model ciphertext/dictionary/notices, legal/schema files and the immutable version manifest. Hash after
optional Authenticode signing. The only signed-list self-reference exclusions are its own JSON/signature.

Do not hash user data or runtime-written files: work folders, results, logs/rotations, licence/store
files, usage queues, caches, current pointer, transaction journal and installer-created scope metadata.
Exclude the mutable/seeded Gemini settings file. The root ZIP transport descriptor is not an installed
runtime resource and is authenticated by the signed ZIP; its immutable version copy is hashed.

Installer-generated `installer/unins000.exe/.dat/.msg` are a **narrow explicit exception**, not a
wildcard executable exemption; the uninstaller is generated during installation, not part of the
Nuitka payload. Validate installer provenance and, once certificates exist, its publisher signature.
This exception must be documented because §3.8 otherwise rejects any additional executable.

Recursively enumerate executable extensions throughout the program folder; an unlisted EXE/DLL/`.pyd`
means tampered, including code inside an unexpected subdirectory. Retained old version directories
are recognized only through their verified signed
inventories and known-good references; arbitrary sibling folders are not exempt. Hash a retained
payload fully before rollback; do not rehash every old backup during every ordinary startup. Staging
is outside the program root. Never use broad `*.json` or whole-resource-folder exclusions.

### Agent and runner checks

Start a background integrity worker during application lifespan. The window/UI and health response
do not wait for all hashes. Maintain `pending / ok / tampered`; new scan/test/calibration/AI operations
that would be forbidden in `tampered` wait for completion before starting. Failure sets the existing
tampered/read-only state with "This copy of CRATOR has been changed or damaged", a download link and
no deletions. Loading screens should remain usable. Avoid starting model reads while verification is pending.

Estimate the full payload at **250–400 MiB**, pending an actual build. The proof alone was 151.43 MiB
before the second 16.09 MiB EXE copy. This PC hashed a synthetic 256 MiB stream at approximately
**2,500 MiB/s** median (five trials): about 0.10–0.16 s CPU for the estimate. At an assumed effective
400–800 MiB/s disk rate, plus file-open/Defender costs, expect roughly **0.8–3 s** for a healthy cached
SSD install. This is a planning estimate, not a measured complete-folder verification. Cold storage,
lab HDDs and antivirus can exceed 3 s; UI startup must still remain unblocked. Use 1 MiB streaming
chunks, one worker and measured elapsed bytes/files, rather than monopolizing all cores.

The runner first verifies the list signature/schema/version/build and hashes **its actual
`sys.executable`** against its listed path/size/hash before discovering sheets. Check its executable
even on direct CLI invocation, independently of an agent report. The agent checks the full immutable
resource/native inventory in the background and gates new work on completion; the runner does not
repeat that full scan on every batch. It validates authenticated encrypted models before processing.
Child pool workers validate/decrypt only their required model groups. No user-controlled "already
verified" environment flag grants trust. Include runner preflight in whole-batch timing.

Every update includes and verifies its new list before activation. A list from an old build cannot
authorize a new payload. Restore the old list naturally by selecting the old version on rollback.
Tamper checking raises the cost of casual modification; a patched verifier or same-user memory/DLL
attack remains possible. It is not a replacement for signed licence/ticket checks or Authenticode.

## Encrypted AI models and built-in templates

Encrypt the ONNX assets in a staged data tree: five ICR models plus
`ppocr/PP-OCRv6_small_rec.onnx` (six), and since ADR-065 `correction_marks.onnx` (seven; `release_build.check_payload` counts them). Source runs retain plain files and existing override behavior.
The PP-OCR dictionary is ordinary text and remains a signed shipped asset. Preserve model licences
and notices; encryption changes distribution form, not redistribution obligations.

For each release build generate one independent random **256-bit AES model key**, embed it as a
constant in staged `src/build_info.py`, and generate a fresh random **12-byte nonce per asset**.
Never reuse a nonce under the same key. Define:

```text
CRATOR model envelope v1:
  9-byte ASCII magic "CRMODEL1\0"
  12-byte nonce
  ciphertext followed by the 16-byte AES-GCM tag
AAD UTF-8:
  crator-model-v1|<BUILD_ID>|<model path relative to models, with forward slashes>
```

Thus PP-OCR's 21,159,378 bytes become 21,159,415 bytes (+37 bytes). Bind build and logical path so an
asset cannot silently be renamed or transplanted between builds. Verify input hashes from `MODELS.md`,
encrypted round-trip hashes and tag failure before assembling a release. Release builds fail if any
plain ONNX leaks into the output. Keep per-build keys out of git, logs/reports and release manifests;
the compiled application necessarily contains its own decrypt key.

Add `src/generic/model_assets.py`: resolve the canonical model root, recognize release envelope,
authenticate/decrypt once per process, and return bytes. In source mode read the original plain model.
In a compiled release do not fall back to a plain sibling file or developer model-directory override.

- ICR currently caches `np.fromfile` buffers in `src/generic/icr.py:133-142` and loads
  `cv2.dnn.readNetFromONNX(buffer)`. Replace the disk-read step with
  `np.frombuffer(load_model_bytes(...), dtype=np.uint8)`, retaining backing bytes and the existing
  process/thread-local network policy. No plaintext temporary ONNX.
- PP-OCR currently calls `InferenceSession(str(onnx_path), ...)` in
  `src/generic/handwriting_local.py:452-466`. In a release pass authenticated **bytes** with the same
  session options and CPU provider. Update `_model_paths`/availability checks for `.onnx.enc`; keep
  dictionary handling. Do not enable optimized-model output to a plaintext file.
- Keep model loading lazy. Each spawned process decrypts its own required assets once; avoid sending
  21 MB bytes through multiprocessing IPC. Cached plaintext lives only in process memory. Python
  immutable bytes cannot promise secure zeroization; stop claiming resistance to a memory dump.

The [ONNX Runtime Python API](https://onnxruntime.ai/docs/api/python/api_summary.html) supports serialized
model bytes; this was independently exercised with installed 1.23.2. A source bytes-session initialized
in **92.96 ms** in one observation; path/bytes inference on a zero tensor `[1,3,48,320]` produced
bit-identical output arrays. Source OpenCV also loaded an ICR model from a NumPy byte buffer.
[cryptography 50 AESGCM API](https://cryptography.io/en/50.0.0/hazmat/primitives/aead/).

The scratchpad AES-256-GCM benchmark used the actual PP-OCR file and an ephemeral in-memory key:

| Measurement | Result |
|---|---:|
| Input size | 21,159,378 bytes (21.16 MB / 20.18 MiB) |
| First decrypt | 5.85 ms |
| 30 decrypts, median | **6.44 ms** |
| Minimum / p95 | 6.11 / 6.98 ms |
| Cached file read + decrypt, 10 trials, median | **15.48 ms** |
| Integrity of decrypted bytes | SHA-256 equals source `5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634` |

These measure crypto/copy costs, not cold disk latency, ORT graph optimization or inference. Concurrency
with the other session/proof is recorded as a limitation; repeat serially for a release timing gate.

Built-in templates also need a build-key codec. The current `LeaseTemplateCodec` understands only
PC-lease `CRTL1` files; it cannot decrypt a library encrypted under a build key. Add a distinct library
envelope and dispatch in the shared template codec/loader. Use a separate random library-template key
in staged build info; leave lease encryption/HKDF and conversion of user templates unchanged. A
protected run snapshot must keep enough authenticated key/build identity to remain readable after an
update rotates the library key. Resolve this before release: either retain a bounded compiled library
key ring, or re-encrypt protected library snapshots under the verified PC lease key when creating
them. **Prefer the latter**, preserving the protected snapshot form for demo and paid runs as §3.7
requires. Ordinary paid-created plain templates retain plain snapshots. Do not leave old run records
dependent on a retired build key. Test offline historical run evaluation after update and after
demo-to-paid conversion, which must leave existing run snapshots protected.

## Installer choice and outline

Recommend **Inno Setup**, matching the launch plan. Its simpler scope/shortcut/uninstall support is
worth the expected commercial licence purchase when applicable. Inno's current FAQ asks for a licence
for for-profit organizations/individuals above **USD 5,000 annual revenue**, and explicitly says purchase
is **not strictly required**; this is a request, not a new mandatory legal threshold. Perpetual licences
include two years of updates. NSIS is a free alternative with zlib/libpng licensing for its core;
its compression modules have separately listed licences. Neither was found installed here. The owner
chooses/installs the tool; this phase installs neither.
[Inno commercial FAQ](https://jrsoftware.org/isorder.php), [NSIS licence](https://nsis.sourceforge.io/License).

Proposed `build/nuitka/CRATOR.iss` outline (not a complete compiled installer):

```ini
[Setup]
AppName=CRATOR
AppVersion={#ReleaseVersion}
AppId=CRATOR-OMR
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={code:InstallDirForScope}
DefaultGroupName=CRATOR
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallFilesDir={app}\installer
OutputBaseFilename=CRATOR-{#ReleaseVersion}-win-x64-setup
Compression=lzma2
SolidCompression=yes

[Files]
; Stable bootstrap: initial install/explicit bootstrap upgrade only.
; Copy complete prepared versions/<id> tree; no source, live credentials or user data.
; Create current.json only after the candidate is verified; never use blind ignoreversion on it.

[Icons]
Name: "{autoprograms}\CRATOR"; Filename: "{app}\CRATOR.exe"; WorkingDir: "{app}"

[Registry]
; In administrative mode only: HKLM\Software\CRATOR DisableUpdates DWORD 1.
; Preserve existing IT policy; ordinary per-user install must not clear it.

[Run]
; Optional postinstall launch, skipifsilent; never activate or contact a service during setup.

[Code]
; InstallDirForScope(): localappdata\Programs\CRATOR by default;
; Program Files\CRATOR when IsAdminInstallMode().
; Check busy processes, acquire install lock, verify candidate, journal/switch/rollback.
; Preserve user data; migrate settings once; set HKLM lab mode in per-PC mode.
; Uninstaller removes installed versions/shortcuts/policy it owns, leaves user records/licences.
```

`PrivilegesRequired=lowest` is the no-admin default; `dialog` permits `/CURRENTUSER` and `/ALLUSERS`.
Use fixed AppId/versioned-file installation across upgrades, and the same transaction recovery rules
for installer updates rather than overwriting a loaded payload. Per-PC silent deployment must run
from an elevated IT/SYSTEM context; `/ALLUSERS` does not bypass UAC authorization.
[Inno privileges](https://jrsoftware.org/ishelp/topic_setup_privilegesrequired.htm),
[scope overrides](https://jrsoftware.org/ishelp/topic_setup_privilegesrequiredoverridesallowed.htm).

```text
CRATOR-<version>-win-x64-setup.exe /CURRENTUSER /VERYSILENT /SUPPRESSMSGBOXES /SP- /NORESTART /LOG=<log>
CRATOR-<version>-win-x64-setup.exe /ALLUSERS /VERYSILENT /SUPPRESSMSGBOXES /SP- /NORESTART /LOG=<log>
<install>\installer\unins000.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=<log>
```

Return meaningful exit codes; never launch the browser in silent mode. NSIS equivalents use `/S`
(case-sensitive) with script-defined scope/lab options; its `/D=` path is last and unquoted by NSIS's
documented syntax. A switch such as `/ALLUSERS` is not automatically an NSIS feature.
[Inno setup switches](https://jrsoftware.org/ishelp/topic_setupcmdline.htm),
[uninstaller switches](https://jrsoftware.org/ishelp/topic_uninstcmdline.htm),
[NSIS CLI](https://nsis.sourceforge.io/Docs/Chapter3.html).

When the owner obtains Authenticode capability, sign bootstrap, payload EXEs and otherwise unsigned
redistributed PE code as permitted by their licences, verify signatures, **then** build integrity.
Sign the final installer too. Ed25519 release/integrity signatures do not remove SmartScreen warnings.
Keep the launch plan's warning instructions until signing/clean downloaded-file tests pass.
Nuitka 4.2 also has an installer option, but its generic generated layout does not implement this
scope/policy/version-switch contract; author the installer explicitly.

## Release gates

All are required for a real release. A compile exit code is not a release gate pass.

| Gate | Concrete check and acceptance |
|---|---|
| Source suite | Locked environment, `python -m pytest -q` on the source snapshot/revision used for compilation; capture exact counts. No credentials, external calls, real student folders or port 5757. Also run existing web build/tests and Worker tests appropriate to the staged source; full UI assets must be the ones actually shipped. |
| Static payload | Verify signed inventory, all expected native/data assets, version/build/licensing metadata and real public keys; no test kids, source app `.py/.pyc`, pyzbar/zbar, FFmpeg, plaintext ONNX or live config. Standard-library bytecode/third-party dynamic code may remain: Nuitka Standard is not a blanket "no bytecode anywhere" guarantee. Inspect the compilation report to confirm proprietary modules are C compiled. |
| Packaged self-tests | Both payload names `--self-test <external report>` must exit zero with all required checks, including real library-template/model loading. Add pywin32/crypto, integrity/encryption and compiled import-discovery coverage. Exercise spawn from both runner and evaluator. |
| Agent smoke | Adapt `agent/smoke_release.ps1` to unpack v2, resolve pointer/payload, run through stable launcher, isolate user data/logs, use configurable free port such as 18796, suppress browser for tests, validate health/build/readiness, hashed UI JS/CSS/OpenAPI/routes and shutdown/process-tree cleanup. Remove onefile assumptions; do not sweep other sessions' smoke folders. |
| OMR smoke | Adapt `agent/smoke_omr_release.ps1` similarly. Keep two-sheet Olympiad expectations: 2 rows, 67 columns, 50 populated answer fields, status OK and blank contact values with Gemini off. CSV/XLSX mandatory; test Access separately where ACE is installed and report the dependency explicitly. |
| Accuracy | Run source and built runner with same source revision, samples/settings/workers/CPU provider and same absolute sample paths. Cover `inputs`, all repository sample families, marker/feature alignment, barcode/QR, synthetic ICR/PP-OCR, calibration/review and evaluation. Use isolated paid rights for enforced scanning. Source TEST key environment switches must not work in production artifacts. |
| Bit identity | Compare answer/score structures, canonical CSV and deterministic checked-sheet/crop image bytes exactly. Preserve byte comparison for deterministic artifacts. PDF/XLSX/ACCDB timestamps, IDs, path fields and archive metadata can differ inherently: fix clocks/metadata and rerender at the same output path where possible; compare PDF text/raster and XLSX cells/formula/styles/properties for remaining containers, reporting exceptions explicitly. Do not call semantic equality of containers a whole-file bit-identical pass. Demo outputs may have the specified watermark differences; paid results must match. |
| 300-sheet throughput | Extend the existing `tools/licensing/measure_phase3.py` method with an explicit source/EXE command option. Reproduce its 300 copies of `samples/community/UPSC-mock/scan-angles/angle-1.jpg` and matching template in scratch space. One warmup then **7 alternating measured source/built trials**, identical worker/thread plans, paid mode, Gemini off and fresh output directories. Run without other builds/test load. Record reading and whole-command sheets/s; medians must be **no slower than source and the development PyInstaller baseline**. If noise obscures comparison, investigate/repeat; do not silently relax the no-regression gate. Also test the app's hybrid spawn plan, not only the old harness's threads-only setting. |
| Extended speed checks | Launch plan §8.2 additionally says 500 sheets; retain a 500-sheet synthetic confirmation, template-open and Evaluate timing. This does not replace the requested repeatable 300-sheet benchmark. |
| Startup | At least five alternating starts of source/PyInstaller/Nuitka: process creation to health, UI asset-ready/browser window and integrity-ready, with warmed and first-run caches distinguished. No network wait on startup. No slower source/PyInstaller median for window/UI; log integrity time separately against the owner's under-3-s target. |
| Integrity attacks | Flip bytes/delete shipped file/change size/edit list/signature/add EXE,DLL,`.pyd`; reject stale/wrong-build list and traversal/case aliases. Agent enters tampered/read-only without deletion; direct runner refuses before sheets. Test start-batch-during-pending and corrupted model tag without plaintext fallback. |
| Update and rollback | Two genuinely distinct signed test versions: update, restart exact candidate, force health/integrity failure, kill helper at each journal/copy/switch/commit stage, restart via unchanged shortcut, disk-full/access-denied/reparse/locked-file failures, wrong-port server and old-process children. Observe all-old or all-new selection, never a mixed runtime. Existing settings/licences/templates/results remain readable. |
| Non-admin clean folder | A real non-admin account/clean Windows VM with no Python/conda on PATH: clean extracted v2 run and per-user install. Also Program Files read-only payload with per-PC lab policy, Unicode/spaces, first-run Matplotlib cache, logged out/in, shortcut and uninstall. Check no writes to the payload and no need for elevation. A PATH-clean test on this already provisioned PC is not a substitute. |
| Installer/IT | Default per-user install, elevated `/ALLUSERS`, silent install/upgrade/uninstall exit/log behavior, policy enforcement, scope change/migration, user-data preservation and Start-menu shortcut after update/rollback. No UI/browser/network in silent setup. |

The source suite run **during phase 6a** was isolated in `p6a/source-snapshot`, excluding live Gemini
config and using scratchpad-only work/log/temp state. Command:

```text
python -m pytest -q -o addopts= --capture=sys -p no:cacheprovider --basetemp N:\pytest-temp
```

Result: **1,557 passed, 95 failed, 8 skipped, 2 xfailed in 361.97 s**. This included the other tester's
current extra Python test module. Many failures explicitly show the scratchpad's resolved long paths,
`FileNotFoundError` on overlength temporary files or CRATOR's "output folder path is too long" guard;
mapping to `N:` is undone by `Path.resolve()` in these tests. It is **not a green source-suite result**
and should not be represented as application regressions without individual diagnosis. The shared
worktree suite was not rerun with potentially writing tests while the other session was using it.
Obtain its actual short-worktree result before implementation/release. No tests were edited to hide this.

## Build script plan: build/nuitka/build_release.ps1

Create this script in the implementation phase. It must fail closed, record durations and keep the
reviewed source checkout unchanged. Every output/intermediate, including generated keys/build info,
UI compilation and tests, belongs to an isolated short build workspace.

1. Validate parameters: version/build ID/date/entitlement, source revision, output/workspace roots,
   jobs (default 12 for full builds), expected tool/dependency versions, release public-key ids and
   chosen installer compiler. Resolve paths, refuse destructive cleanup outside that exact workspace,
   acquire a build lock, start a UTF-8 transcript excluding secrets.
2. Record OS/CPU/RAM, `vswhere`, Nuitka version/help/plugin inventory, compiler path, Python flavor,
   package lock and actual imported native-package versions. Require 4.2.2/Python 3.10 x64/MSVC 14.3;
   reject overlapping OpenCV flavors. **Run the tiny import/DLL/spawn proof first; abort on its current
   native initialization failure.** Never repair the owner's `omr` environment automatically.
3. Copy only reviewed allow-listed source/data to the build source tree. Exclude runtime credentials,
   real student data, output/session folders, training data, local caches and development secrets.
   Detect concurrent source changes by content hashes/revision and refuse a mixed snapshot.
4. Run the full source suite and baseline correctness/performance/startup harness in that workspace.
   Use isolated free ports/user data and stop every owned child. Any failed gate stops a release.
5. Build the exact UI with lockfile-based `npm ci`/existing production build/tests in the staged `web`
   directory. Do not copy it into repository `docs` or overwrite another session's `web/dist`.
6. Generate release constants in staged `src/build_info.py` using/extending `tools/write_build_info.py`:
   enforced licensing, stable channel, immutable build ID, release date, free/paid entitlement and
   independently generated model/library-template keys. Validate real public key configuration and
   absence of test kids. Source defaults remain off/dev with no release encryption key.
7. Verify model input hashes; prepare encrypted ONNX assets, template-library envelope/assets, plain
   dictionary/notices/legal/schema/UI and a build-owned blank settings seed. Round-trip/test tags;
   assert no live config or plain protected model/template in prepared assets.
8. Generate lowercase `crator.py`/`cratorrunner.py` wrappers. Configure short Nuitka cache/build paths,
   `MPLBACKEND=Agg`, allowed package configuration and explicit exclusions. Invoke the one multidist
   command above at jobs 12. Preserve XML, complete option list and timings; do not build two dists.
9. Assemble one untouched native dependency tree into `versions/<version>-<buildId>`. Name the
   copied payload EXEs exactly; retain package-relative data. Audit excluded modules/DLLs and required
   imports/data against report/filesystem. Make all release resources immutable in deployment.
10. Compile the fixed bootstrap source with installed MSVC, static runtime, normal x64 CPU baseline
    and a GUI subsystem; package it once. Its source/version/hash is separately reviewed. Create v2
    transport manifest and an identical immutable version copy, plus a fresh-install current pointer.
11. If the owner supplies an authorized Authenticode workflow, sign/verify code now; otherwise record
    unsigned status and require warning/clean-PC tests. No production key/password is embedded in
    scripts, arguments, environment snapshots or transcripts. Changing a PE signature later changes
    its hash and requires regenerating the list/package.
12. Enumerate final immutable bytes, generate strict integrity JSON and hand its exact path to the
    owner-operated `sign_release.py --manifest` signing step. Verify the returned detached signature
    using compiled public keys and independently rehash the folder. Never create production signing
    keys in this script. Add integrity files only after creating their content inventory.
13. Execute both payload self-tests and stable-launcher/OMR smoke with external reports/state. Run
    deterministic source/artifact comparisons, 300/500-sheet rates, lazy Agg/evaluation spawn,
    startup, tag corruption/tamper tests and unsigned/signed clean-user checks. Store full evidence;
    no release if any required gate is pending or slower.
14. Build the chosen Inno installer from the explicit scope/version-switch script, optional sign it,
    then run clean-user/silent/upgrade/uninstall tests. It includes the same verified payload and
    bootstrap; it must not rebuild/rewrite payload bytes after integrity signing.
15. Produce the v2 ZIP with exact roots and immutable manifest copies; reopen it, apply extraction
    safety checks, verify signatures/hashes and record compressed/uncompressed sizes. Exercise
    updater success/crash rollback against a separate previous test installation. Do not delete that
    previous payload or user's records as cleanup.
16. Use existing release tooling to compute ZIP size/SHA-256 and create the existing signed feed
    schema with date, entitlement, minimum compatible version and notes. Owner signs release JSON;
    retain versioned ZIP and byte-identical stable alias. The installer is a separate download unless
    a reviewed feed-schema extension permits installer assets; today's asset validator expects ZIPs.
17. Emit a local release evidence report: revision, locks, compiler, exact commands, timing/size,
    signing status, gate results and migration instructions. Leave artifacts for review. **No upload,
    commit, tag or publication** from the build script without a separately authorized release step.
18. Clean ephemeral plaintext/key-bearing staged source only inside verified workspace paths after
    the owner accepts the artifacts; preserve signed outputs and nonsensitive reports. Restore only
    temporary drive mappings/environment values owned by the script, using `finally` on failure.

### Files to change in the implementation phase

| Files | Planned work |
|---|---|
| New `build/nuitka/build_release.ps1`, `build/nuitka/CRATOR.iss`, `build/nuitka/launcher.c`, `build/nuitka/launcher_json.c/.h`, `build/nuitka/launcher_crypto.c/.h`, `build/nuitka/check_release.py` | Build orchestration, native stable launcher/recovery, bounded JSON and a reviewed pinned static verifier dependency/licence, explicit installer and artifact gates. Generate wrappers in staged source. Add a pinned package-config YAML only if a reproducible missing dependency needs it. |
| New `src/runtime_paths.py`, `src/generic/model_assets.py`, `src/licensing/integrity.py`, `licensing/tools/build_integrity.py` | Shared packaging/path boundary, memory decrypt loader, verification state and manifest builder. |
| `agent/updater.py`, `agent/app.py`, `agent/run_server.py`, `agent/config.py` | v2 layout/transaction and install-root selection, background readiness, sibling runner, writable work/log/settings/cache paths, test port/no-browser entry options. |
| `main.py`, `src/generic/icr.py`, `src/generic/handwriting_local.py` | Callable runner entry, resource-based defaults, independent runner integrity, encrypted availability/byte loads. |
| `src/build_info.py`, `tools/write_build_info.py` | Release/encryption metadata definitions and staged generation; source-safe defaults. |
| `src/licensing/config.py`, `src/licensing/keys.py`, `src/licensing/fingerprint.py`, `src/licensing/usage.py`, `src/licensing/telemetry.py` | Replace frozen-only trust/override guards and canonical immutable schema/legal resolution. |
| `src/licensing/template_codec.py`, `src/engine/template_documents.py`, relevant template snapshot/codec handoff in `src/generic/runner.py` | Build-key library decode plus snapshot continuity across key rotation, retaining lease codec behavior. |
| `src/scoring/checked_sheets.py`, `src/utils/self_test.py` | Canonical font/template paths, correct packaged report, mandatory asset/module/crypto/spawn coverage. |
| `agent/smoke_release.ps1`, `agent/smoke_omr_release.ps1`, `tools/bench_speed.py` and/or new release comparison harness | New roots/launcher/free port/isolation, explicit EXE command and exact gate evidence. |
| `tests/test_updater.py`, `tests/test_signed_updates.py`, `tests/test_update_attacks.py`, `tests/test_build_info.py`, `tests/test_licence_attacks.py`, `tests/test_licence_manager.py`, `tests/test_icr_handwriting_local.py`, `tests/test_handwriting_offline.py`, `tests/test_template_documents.py`, `tests/test_demo_templates.py`, `tests/test_self_test.py`; new `tests/test_nuitka_runtime_paths.py`, `tests/test_integrity.py`, `tests/test_model_assets.py`, `tests/test_versioned_updater.py` | Deterministic offline failure/power-interruption seams and actual built-artifact checks, including native bootstrap/installer recovery. Do not use production keys or write user policy while testing. |
| `Knowledge/CRATOR/05_Decisions/ADR-006 - Manifest Based Windows Updates.md`, `Knowledge/CRATOR/03_Architecture/Updater Architecture.md`, `Knowledge/CRATOR/04_Runbooks/Update Test Rollback and Recovery.md`, `Knowledge/CRATOR/02_Product/Launch Plan.md` if owner accepts deviations | Amend v2 managed contract, crash recovery, installer-first migration, integrity location beneath versioned payload and generated-uninstaller exception. |

Keep Mac's PyInstaller `.app` build/assisted updates unchanged in phase 6. Shared helper changes require
Mac regression tests, but neither the Mac spec nor `macos/runtime_hook.py` becomes a Windows build hook.
Keep development Windows specs/build script; their cleanup/onefile/pyzbar behavior is not the release
script. This phase changes **only this note**; every code/script change above is future work.

## Timing, risks and owner decisions

At **jobs 12**, budget **25–60 minutes for a first full build**, roughly **10–30 minutes** for a rebuild
with useful C cache reuse, excluding gates/installer/signing. This is a low-confidence extrapolation
from the 216-file cold proof (2.31 minutes at jobs 8), application size and additional FastAPI,
ReportLab/Matplotlib/pandas code. Graph optimization/linking/IO are partly serial; multiplying speed
by 12/8 or 28/8 is not valid. Reserve a half-day for the first build plus clean-PC/update/performance
gates. Record phase timings and replace these estimates after the first authorized full build.

Owner/reviewer decisions and unresolved gates:

1. **Resolve the NumPy native abort before a full build.** The single-main reproduction also fails.
   Multidist is documented/syntax-tested, but this environment is not yet a working release toolchain.
   Keep the minimal proof and pinned
   reports; consider a clean, separately locked Python 3.10 environment without modifying `omr`.
   Overlapping OpenCV distributions also need a single-flavor release lock and accuracy comparison.
2. Accept the native stable launcher, schema v2 and installer-first migration, or fund a tested bridge
   release. Coordinate shared `minVersion` with the separate Mac release policy. A changed updater
   layout requires an ADR-006 amendment, not a silent change to its accepted contract. Pin/review the
   native recovery verifier and preserve bootstrap compatibility until its separate migration is tested.
3. Inno Setup is recommended; NSIS remains the free alternative. Owner installs/chooses the compiler
   and commercial purchase timing. No installer script has been built yet.
4. Provision real licence/release **public** keys/API/site settings in the owner-led phase. Signing
   remains owner-operated. Real production enforced-reading gates need authorized paid/offline rights;
   TEST fixtures cannot be accepted through environment switches by a production artifact.
5. Decide Authenticode timing/publisher identity and installer warning material. An unsigned native
   folder can still trigger security software; compilation is not a warning-removal guarantee.
6. Approve the narrow generated-uninstaller integrity exception and revised version-relative list
   location. Test integrity time on this PC and slower school machines; hashing-time estimates cannot
   establish the under-3-s target or startup/throughput gate.
7. Resolve library-key rotation for historical snapshots before shipping encrypted built-ins. Model
   keys compiled into a binary prevent casual copying, not extraction from memory or reverse engineering.
8. Obtain a clean full source-suite result on the actual short source worktree from the parallel tester;
   the scratchpad run's path-induced failures leave that gate open. Actual full-build correctness,
   speed, startup, multiprocessing, headless console/progress behavior, non-admin deployment and
   crash recovery are all still unmeasured.
