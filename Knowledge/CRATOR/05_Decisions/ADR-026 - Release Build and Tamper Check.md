---
type: decision
status: accepted
platforms: [shared, windows, macos]
last_verified: 2026-10-09
tags: [crator, decision/adr, release, nuitka, integrity]
---

# ADR-026 — Release build and tamper check

- Status: accepted; phases 6b-3/6b-4 and phase 6c per-user installer gates verified; per-PC and production provisioning remain pending.
- Date: 2026-10-09.
- Related: [[Knowledge/CRATOR/03_Architecture/Release Build|Release Build]],
  [[Knowledge/CRATOR/05_Decisions/ADR-006 - Manifest Based Windows Updates|ADR-006]],
  [[Knowledge/CRATOR/05_Decisions/ADR-025 - Licensing and Demo|ADR-025]].

## Phase 6c: Windows installer

Use Inno Setup **7.1.0**, explicitly `SetupArchitecture=x64`, per-user by default, with
`dialog commandline` overrides for per-PC deployment. Administrative installation writes
HKLM64 `Software\CRATOR\DisableUpdates=1` and removes it on uninstall; IT installs lab updates.
The permanent production AppId is `{BE8FCB47-765B-460C-8D4E-F44D8B2ED02E}`;
TEST uses `{F2BE751D-E90F-4E06-8F9B-9B031630D19B}`, CRATOR TEST folders/shortcuts and an isolated policy key.
Production cannot build with the business-name placeholder or a TEST package.

The installer shares the updater's exclusive lock and journal gate, refuses running copies,
long roots and downgrades, installs a complete version and durably replaces the pointer.
The limit is generated from `src/release_paths.py`. Uninstall removes the whole app and notices;
silent mode preserves data, while interactive deletion needs one default-No answer.
Terms acceptance stays in the app; Inno notices/About remain intact; signing stays phase 9.
The builder is optional after the release ZIP. Real TEST acceptance and source JUnit evidence
are in `dist/installer/REPORT.md`. Per-PC registry/ACL behavior requires the owner-assisted
runbook and has not been tested with elevation. Earlier pending-installer statements below
describe prior phases.
Phase-6c acceptance: all ten automatic gates pass, including the limited lab decision check;
source suite 2,023 passed / 8 skipped / 2 xfailed; installer tests 19 passed. No TEST profile
artifacts remain. Elevated writes/removal, publisher identity and signing are still owner tasks.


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
excluded in the rebuilt TEST ZIPs. That source-phase inspection preceded the rebuilt TEST validation below.
See [[Knowledge/CRATOR/04_Runbooks/Phase 6b-4 Notice Review|Phase 6b-4 Notice Review]] for evidence and tests.

Phase 6c installer requirement: install the payload including both notice forms; the uninstaller
must remove every installed payload version and its notices, leaving **no copy of the notices behind**.
Do not create a second notice copy outside the payload. Installer/uninstaller delivery needs the
phase 6c test before publication.

## Context

Installed payloads must work in read-only program folders, detect missing or changed release bytes,
and distribute the six ONNX models without plain files. The launcher's small native surface must
stay independent of Python and cryptographic libraries. Source development must keep working.

## Decision

Use Nuitka Standard 4.2.2, Python 3.10 x64, MSVC 2022 and standalone multidist for the Windows agent
and runner. Preserve one shared native dependency tree. Compilation/build-environment proof,
the full TEST build and actual artifact gates are phase 6b-2b. The installer remains pending.
Phase 6b-2a adds the native launcher and versioned updater; see ADR-006's v2 amendment.

Phase 6b-2b uses a permanent, fully pinned `crator_build`: conda-forge Python 3.10.22
`hc20f281_0_cpython`, one OpenCV 4.12.0.88, Nuitka 4.2.2 and runtime versions matching
the untouched `omr` environment. Activation plus `--force-dll-dependency-cache-update`
collects `_ctypes`'s `ffi-8.dll`, resolving the prior proof abort. Build scripts use
`--msvc=latest`, at most 12 jobs, below-normal compilation priority and short paths.
Model-key injection is in-process into external staging, avoiding secrets in argv/logs.
Build the launcher and both transport manifests before inventory signing. The ZIP
retains its three-root update contract; fresh-install pointers are emitted separately.

TEST channel bakes public fixture keys and loopback licence/site/feed endpoints and
ships a signed NEVER PUBLISH marker. Production requires real HTTPS service addresses
and public keys, refuses TEST ids and uses the encrypted-key `getpass` signer. It must
currently stop before building because no production keys are provisioned. Version
2.0.0 is the first v2 release. Read-only installation update attempts now explain that
IT must install the update; the launcher still starts without writing to the payload.
Actual artifact testing found Nuitka's 8.3 `sys.executable` directory alias: normalize
it before inventory lookup and retain original-path link rejection before hashing.
Compiled self-tests use a build-injected module inventory instead of filesystem
package discovery, require the shipped Olympiad template, and exercise AES-GCM,
Ed25519, pywin32 imports and an in-memory DPAPI round trip.
The updater's installation probe also resolves the executable's short path before
checking the active version. The documented console fallback is required: compile
with console mode `force`, then use `CREATE_NO_WINDOW` for launcher, candidate,
rollback and batch children, with valid redirected handles and `DEVNULL` batch input.
Full inventory verification uses four bounded workers, each below-normal priority,
checking every ancestor, size and hash on every invocation. It still scans for extra
code and rejects links; no timestamp cache or prior-success cache grants trust.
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


Phase 6b-2a places each complete immutable payload in `versions/<version>-<build>/`.
The stable install-root `CRATOR.exe` follows an atomic `current.json` and recovers an uncommitted
journal to the previous known-good pointer. **The launcher has no cryptography.** The updater
must verify a candidate before switching; the payload agent verifies itself in the background.
There is no v1-to-v2 in-app bridge: install v2 with the installer and set the feed minimum accordingly.

`src/runtime_paths.py` detects PyInstaller and its own Nuitka `__compiled__` marker, with an explicit
`RuntimePaths` seam for tests. Payload-relative means the running executable's folder, irrespective
of an install-root launcher, a version directory or the current working directory.

The signed inventory is `CRATOR_Files/integrity.json` plus a detached `.sig`. Its exact schema is
`{v:1, kid, version, build, files:[{path,size,sha256}]}`. Paths are sorted, forward-slash relative to
the **active payload root**, following the phase 6b-1 brief. This supersedes the design body's
installation-relative schema; the stable launcher, installer and retained versions are outside this
inventory. The release Ed25519 keys authenticate its exact UTF-8 bytes; licence keys cannot sign it.
Inventories are bounded to 16 MiB / 100,000 files. Unsafe/aliased paths and reparse points are refused.
Work, results, logs, caches, settings, licences, usage, update state, install metadata and the
inventory's own two files are excluded. Immutable templates, data and JSON remain included.
Every listed size/hash must match; any unlisted EXE, DLL or PYD under the payload refuses new work.
Additional non-code files are allowed. Verification never removes or repairs files.

Only packaged, licensing-enforced agents start the below-normal-priority background verifier.
Health/UI remain responsive. New work waits up to 60 seconds, then gives a retry message.
Failure overrides licence status with `readonly / tampered`. The runner independently checks its
actual executable against the signed list, including version/build, before parsing input arguments;
it does not repeat the agent's full-payload hashing. Encrypted models are validated before processing.
Integrity refusal exits **29**; model refusal at runner preflight exits **30**.
Spawn dispatch precedes parent preflight; no environment flag grants trust.

The build encryptor requires an explicit staging root, rejects repository source models and linked
files, and removes only staged plain copies. One random 32-byte AES key belongs to a build, with
a distinct random 12-byte nonce per model. Envelope: `CRMODEL1\0`, nonce, AES-256-GCM ciphertext/tag.
AAD: `crator-model-v1|<BUILD_ID>|<relative model name>`. The build captures the encryptor's key
in process memory and updates the external staged `src/build_info.py` directly. It never passes
the key through a command-line argument; the checked-in `MODEL_KEY` stays `None`.
Never record that key in logs, manifests or reports.
Both model loaders accept authenticated in-memory bytes; decryption is cached once per process
under a lock, while OpenCV networks keep their existing per-reader/thread ownership.
The parent validates assets before the batch; bubble and handwriting workers validate/decrypt only
their ICR and PP-OCR model groups respectively, avoiding unused PP-OCR bytes in bubble workers.
Encrypted assets are checked before batch processing; a corrupt tag or missing key gives one short
error. No plaintext temporary model is written. Plain source models keep their existing behavior.

**Built-in library templates are not encrypted.** Existing PC-bound demo-template protection remains
the responsibility of ADR-025 and does not gain a separate build/template key.

Frozen Windows uses `local_data_dir()` (`%LOCALAPPDATA%/CRATOR`) for `agent_work/`, `logs/CRATOR.log` and
`cache/matplotlib/`. Select paths before config/handlers and before lazy Matplotlib import.
Gemini settings live in `settings/gemini_config.json`: copy an old installed file once without
deleting it, or generate a blank default in code. Ship no Gemini config. Installed precedence is
environment, settings file, Credential Manager (corrected 16 October 2026 from the code,
`agent/app.py` `get_gemini_api_key`: the settings file comes before Credential Manager so a rotated key
file is never shadowed by an old stored value), the same order as Windows source with its repository
file; the brief's claimed existing credential-first order did not match the inspected implementation. Never use the developer's live file as build/test input.
Mac's existing Application Support/UserData, resource-cache, Logs, Matplotlib-cache and Keychain
paths remain in place; check them on real Mac hardware before the Mac release.

## Validation and consequences

Offline TEST release keys and temporary payloads cover signature/path/file attacks, independent
runner refusal, asynchronous health and batch waiting, frozen seams and model authentication.
All six encrypted repository models produce identical inference arrays to their plain models on
the repository glyph and rendered-field fixtures. `tools/licensing/measure_phase6b.py` records
verification/decryption times without keys. First-pass timings after tree creation are cache-populated;
they must not be presented as cold-storage measurements.

Phase 6b-2a verifies signed staged/incoming inventories, strict versioned transport metadata and
bootstrap compatibility; it requires exact health version/build/nonce plus `integrity: ok` and tests
transaction rollback, crash recovery, lock ownership and pruning with TEST payloads. The launcher
is 263 lines, static-CRT GUI C, with no cryptography or file deletion. The payload-relative signed
inventory excludes root bootstrap/transport metadata; the signed feed authenticates the ZIP.

Phase 6b-2b must supply final-byte signing order, staging-only key injection, no-plain-model/no-config
gates and actual packaged/non-admin smoke tests. Source tests establish behavior, not successful Nuitka native loading or deployment.
When installing v2 into a new location, migrate settings from the old installed folder before it is
replaced or removed. The runtime's copy-once migration sees only its active resource root; it does
not search arbitrary old installations or the developer's repository.
