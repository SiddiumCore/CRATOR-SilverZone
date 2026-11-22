---
type: runbook
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-09
tags: [crator, runbook/testing]
---

# Test and release gates

## Windows installer gates (phase 6c, Inno Setup 7.1.0)

Build the existing TEST packages with `build/installer/build_installer.ps1 -Package <folder> -Test`.
Use the per-user compiler at `%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe`, or `-Iscc` /
`CRATOR_ISCC`. Do not change input packages. The default release builder still produces only
the ZIP; `-Installer` adds setup after it. Production publisher placeholders are a hard refusal.

Run from `OMR_launch`, using the normal `omr` Python:

```powershell
python tools/nuitka/release_gates.py --mode installer `
  --installer-old dist/installer/CRATOR-Setup-2.0.0-TEST-win-x64.exe `
  --installer-new dist/installer/CRATOR-Setup-2.0.1-TEST-win-x64.exe `
  --package-old <package-2.0.0-folder> --package-new <package-2.0.1-folder> `
  --evidence dist/installer/evidence
python -m pytest -q --junitxml=dist/installer/source-suite.xml
```

All automatic installs use `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER`,
private-desktop processes and folders inside `dist/installer-gates/`. Do not run the source
suite concurrently with installer gates: both test the same disposable TEST identity.
Every failure path reaches the uninstall `finally` block. The preflight refuses pre-existing
TEST profile artifacts rather than adopting someone else's installation.

| Gate | Required evidence |
|---|---|
| Fresh 2.0.0 | Every package-file SHA-256 matches input, including the atomically authored fresh pointer; active=previous; HKCU uninstall entry; shortcut targets root CRATOR.exe. |
| Start | Private desktop, isolated CRATOR_USER_DATA/CRATOR_LOCAL_DATA, free port; health version/build exact and integrity ok; process shutdown. |
| Upgrade 2.0.1 | Active new, previous 2.0.0; hash both complete versions; new health/integrity ok. |
| Downgrade | Non-zero exit, plain logged reason, complete tree and HKCU entry unchanged. |
| Running | Non-zero exit while installed payload runs; complete tree/entry unchanged; installer never terminates the app. |
| Journal | Non-terminal update-state.json gives non-zero exit and unchanged hashes; malformed metadata also refuses. |
| Long path | A 131 UTF-16-unit /DIR is refused before copying; target never exists. |
| Uninstall | Extra app-added version removed; entire app folder, metadata, notices, shortcut and HKCU record gone; synthetic user data stays byte-identical. |
| Lab policy | Unit-check exact HKLM64 entry and IsAdminInstallMode condition; real per-user install writes no TEST lab value. This does not exercise the elevated branch. |
| Licences | Signed notice bundle present and byte-identical in fresh/upgrade; removed by whole-folder uninstall. |

Additional checks exercise the exclusive updater lock, numeric 10.0.0-versus-2.0.0
downgrade handling, duplicate JSON keys and same-build repair. A repair sets previous to
old active, following the same pointer rule. Pruning remains in the app.
The final JSON proves absence of the actual/redirected desktop shortcut, Start-menu group,
both HKCU uninstall views, default `%LOCALAPPDATA%\Programs\CRATOR TEST` folder and gate app folder.
No owner's CRATOR user-data file is inspected.

### Owner-assisted per-PC acceptance (not run automatically)

Use a disposable Windows PC or VM with an administrator account and a second standard
staff account. The owner deliberately opens an elevated PowerShell; automated tools must
never request elevation or display UAC. TEST is suitable for checking policy plumbing,
but uses `Software\CRATOR TEST`, so the real CRATOR application's lab-mode reader must
finally be proved with a production installer after publisher/key provisioning.

1. In the elevated shell install with:
   `Start-Process -WindowStyle Hidden -Wait -PassThru -FilePath '<setup.exe>' -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ALLUSERS /LOG=C:\CRATOR-install.log'`.
   Verify exit 0; log says Inno Setup 7.1.0 (64-bit), administrative mode Yes and
   Program Files destination. TEST's default destination is `C:\Program Files\CRATOR TEST`;
   production's is `C:\Program Files\CRATOR`.
2. Run `reg query "HKLM\Software\CRATOR TEST" /v DisableUpdates /reg:64` for TEST, or
   `reg query "HKLM\Software\CRATOR" /v DisableUpdates /reg:64` for production.
   Require REG_DWORD 0x1. Check the uninstall record is in HKLM's 64-bit view and
   shortcuts are available to the standard account.
3. As the standard staff account, start the installed production CRATOR. Require healthy
   integrity and Updates explaining that IT installs updates; no download/install occurs.
   Confirm the Program Files payload is not writable by staff and app work/licence/log/cache
   data remains in that staff account's Local AppData. Do not inspect any Gemini configuration.
   TEST establishes registry plumbing only, because its isolated TEST policy key is not the
   production policy key. Close the app on all accounts before continuing.
4. In the elevated shell run the newer setup with the same silent `/ALLUSERS` arguments.
   Verify the new pointer and retained previous folder, both payload hashes and subsequent
   health. While CRATOR or CRATORRunner is running under the standard account, verify setup
   refuses without killing it. Close it; attempt the older setup and require downgrade refusal.
5. Create synthetic user-data sentinels in the standard account's Roaming/Local CRATOR
   directories. In the elevated shell run:
   `Start-Process -WindowStyle Hidden -Wait -PassThru -FilePath '<app-folder>\unins000.exe' -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=C:\CRATOR-uninstall.log'`.
   Verify exit 0, whole app folder and common shortcuts/HKLM uninstall record gone, lab value
   absent in the 64-bit view, and user sentinels untouched. Confirm no reboot is requested.
6. On another disposable install, the owner may run interactive uninstall and verify the
   single data-deletion question defaults to No. Choosing No preserves data; choosing Yes
   deletes only the whole corresponding settings folders. TEST asks about its own TEST folders.

Record actual OS/accounts, installer hashes, exit codes, logs, registry view/type/value,
ACL results and data sentinel checks. Do not call the per-PC gate passed from script lint
or a per-user run. Publisher name, real key provisioning, Authenticode and clean-PC
production acceptance remain owner tasks. Local phase-6c results: `dist/installer/REPORT.md`.

## Windows v2 TEST artifact gate (phase 6b-2b)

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


The v2 release scripts and evidence supersede the legacy packaging instructions below.
Use `build/nuitka/build_release.ps1 -Test -Entitlement paid`, never change `omr` packages.
Run the full source suite with `--junitxml=<evidence>/pytest-full.xml`; derive exact
collected/pass/skip/xfail counts from XML, distinguishing xfails from ordinary skips.
Run `tools/check_readability.py`, preserve tracked CRLF, and run the shipped UI build.
Do not mirror UI assets into `docs/` during this unattended phase.

1. Audit the actual ZIP and signed payload: v2 three-root layout, no live config,
   plain ONNX, pyzbar or OpenCV FFmpeg; seven encrypted models (six before ADR-065) and `ffi-8.dll` present.
   The static gate also rejects ZIP file paths over 128 characters and directory paths
   over 116, including implicit directories; report the longest of each.
2. Run both payload executables' `--self-test` with isolated user data and clean PATH.
3. Extract, initialize `current.json`, launch the stable root EXE at a free `18xxx`
   loopback port with `CRATOR_NO_BROWSER=1`, and require exact app/version/build and
   `integrity: ok`. Check UI, hashed JS/CSS, OpenAPI/routes, shutdown and process cleanup.
4. Run the local TEST Worker on 18791. Activate paid and demo keys with the versioned
   acceptance. Run a demo batch, ticket/seal, spawned Evaluate, workbook/PDF DEMO marks,
   and require the direct demo runner without a ticket to exit 24 (invalid ticket: 25).
5. Run all repository sample families through built, `crator_build` source and `omr`
   source runners. Compare every JSONL value, CSV cell and XLSX cell; explain any
   timing-only exclusions without claiming whole-file equality. Run each engine at
   the same real output path; ignore only Run info's Started and Processing speed cells.
6. Reproduce the 300-copy UPSC benchmark with one warmup and **median of three**
   alternating built/source measurements; compiled whole-command time must not be more than
   2% slower than source. Report reading and whole-command medians separately, using the same
   `--skipExport` command and hybrid 2 processes × 2 threads. Stop compilation, source
   tests and other gate work before timing. Measure startup to health and integrity separately.
7. Flip one DLL byte, require tampered/read-only, restore it and require integrity ok.
8. Serve a second signed 2.0.1 TEST feed/ZIP locally, perform an in-app commit, and
   force a candidate health failure on a separate fresh install to prove rollback. Use
   the normal `dist/release-gates/` workspace. Set `CRATOR_USER_DATA` and `CRATOR_LOCAL_DATA`
   to distinct folders. Require no PC data in Roaming, no staging in Local `updates/`,
   no incoming copy in `versions/`, and only active/previous retained. Report both folder
   sizes and the worst observed path. Phase 6b-3 replaces the old short-path workaround
   with bounded staging/incoming names and checks before download, extraction and copy.
9. Deny current-user writes to a fresh install with an inheritable ACL; launcher
   startup must work and update attempts must direct the user to IT/installer.

`agent/smoke_release.ps1` and `agent/smoke_omr_release.ps1` are the retained v2 smoke
entry points. Access export is an explicit `-RequireAccess` gate when ACE is installed;
CSV/XLSX are mandatory. `tools/nuitka/release_gates.py` runs the broader acceptance
set in `static`, `initial`, `samples`, `startup`, `speed`, `updates` and standalone `readonly` modes.
The ACL uses specific `WD,AD,WEA,WA,DE,DC` deny rights; basic W/D also deny synchronization
needed for reading and cannot model a working read-only install. TEST artifacts must never
be published. A clean VM/non-admin account and installer/Authenticode gates remain
required for production release approval.

## Generic platform source gate (current source)

Run from the repository root with the `omr` conda environment (Python path on
the owner's machine: `C:\Users\Siddh\.conda\envs\omr\python.exe`). The suite
starts real subprocess runs; run it when the machine is otherwise quiet
(timing checks skip themselves when the CPU is saturated).

```powershell
python -m pytest -q tests                       # the whole generic suite
cd web; npx tsc --noEmit -p .; npm run build; cd ..   # type check + production build (build = tsc -b && vite build)
node tools/guide/check_content.mjs              # when Guide chapters or screenshots changed
```

- `tests/` must have 0 failures and 0 errors. Current baseline (CRATOR's own engine,
  7 October 2026): 941 collected = 938 passed + 1 skip (directory symlinks unavailable
  to the Windows account) + 2 documented xfails (`test_drawer_samples.py`:
  bracket "[A]" bubbles, sample1 markers outside the search band). It covers
  real-subprocess runs, drawer/designer/evaluation APIs, ICR model integrity and
  accuracy, offline handwriting, partial results and Stop, calibration, unicode
  paths, re-run safety and PDFium concurrency.
- The upstream OMRChecker suite `src/tests` was removed with the old engine on
  7 October 2026 ([[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]]):
  its current-product tests moved to `tests/`, and the engine's own contracts are
  in `tests/test_sheet_engine.py`.
- Engine changes: any change under `src/engine/` must keep every result
  identical unless it is a measured, recorded reading decision. Compare old and
  new on real batches sheet by sheet (pages, matrices, answers, statistics), not
  only on the test sheets.
- UI: after `npm run build`, mirror `web/dist` into `docs/` (remove stale
  hashed assets; keep the Pages-only `docs/contact_info_extraction_plan.md`),
  then prove equality, for example:

  ```powershell
  python -c "import hashlib,pathlib as p; h=lambda r:{f.relative_to(r).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in p.Path(r).rglob('*') if f.is_file()}; a,b=h('web/dist'),h('docs'); print(sorted(set(a)-set(b)), sorted(set(b)-set(a)), [k for k in a if k in b and a[k]!=b[k]])"
  ```

  Expected: `[] ['contact_info_extraction_plan.md'] []` (round 3: 84 files in
  `web/dist`, 80 of them in `assets/`).
- Speed check when the runner or reading changed; no change may reduce speed or
  accuracy. Measure on an otherwise idle machine (other heavy programs, video
  encoding or test suites running at the same time cut the rate by a third or
  more) with `python tools/bench_speed.py --input <scans> --template
  <template.json> --workers 8,18,24`: it runs the exact command the app starts
  (`main.py --generic`, CSV + Excel) into a temporary folder and prints the
  reading rate (what the finished Process panel shows, run.json
  `sheetsPerMinute`) and the whole-command rate (with start-up and export),
  best of 2 attempts. References on the i7-14700K (28 logical processors),
  4 October 2026, v1.2.0:
  - the 401-sheet Olympiad set (the two sample scans copied about 200 times
    each, half of them 1600×1133): 3,750/min with 8 workers, 4,770 with 18,
    4,800 with 20, 4,620 with 24 (the "up to 4,700 sheets a minute" in the
    film; round 3 measured 3,740 and 4,753);
  - CRATOR's own engine (7 October 2026, ADR-024), old and new alternated in
    one session, mean of 2 rounds: 400 Olympiad sheets 6,342/min with 8
    workers and 8,848 with 24 (old engine 3,831 and 4,701); the owner's 1,289
    EBSR scans with `ebsr0021273` 6,942 with 8 and 11,546 with 24 (old 4,001 and
    5,106). Whole command: 5,506 / 7,280 and 6,607 / 10,650;
  - the inspection fixes (25 October 2026, `a48ffc6` against the fixes committed as `3f7368f`, swapped in place, 3 alternating
    rounds, each the best of 2, mean of the rounds): EBSR002 with `ebsr0021273` 6,538 / 9,608 / 9,999 with 8 / 18 / 24 workers, the 400 Olympiad
    sheets 5,127 / 6,777 / 6,698, each within -0.54% to +0.63% of the committed code, answers identical
    ([[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection findings]]). Both versions were below
    the 7 October values above; the cause was not investigated;
  - the marker size hint (P1, ADR-038; 25 October 2026, same method): EBSR002 with `ebsr0021273`
    9,800 / 14,834 / 15,139 with 8 / 18 / 24 workers (+49.0% / +51.7% / +51.8% against the committed code), the 400
    Olympiad sheets 7,191 / 9,640 / 9,421 (+39.6% / +39.7% / +39.3%), answers identical
    ([[Knowledge/CRATOR/06_Challenges/Reading Validation 2026-10-25|Reading validation]]). The reference rates for the
    speed rule from now on;
  - the owner's 1,289 EBSR scans (A4 at 150 dpi, about 280 KB) with his drawer
    template: 4,456/min with 8, 5,290 with 18, 5,297 with 24 (whole command
    4,196 / 4,919 / 4,923); round 4 (5 October 2026): 4,528 / 5,389 / 5,436
    (whole command 4,265 / 5,013 / 5,052); with the two ICR combs added (mobile, 10
    boxes, Every box filled; date, 8 boxes, DD MM YYYY): 5,099 with 18 and 5,171
    with 24; round 5 (6 October 2026, two digit models and the class reader):
    5,456 with 24 without ICR zones, 5,084 with the three ICR_TEST zones (mobile,
    class, date).
  - checked sheets (Evaluate): `python tools/bench_checked.py --students 400
    --dpi 300` builds a synthetic batch in a temporary folder and grades it in the
    agent's spawned grading process with "Checked sheets (images)" on (27 drawing
    workers on the i7-14700K; the built-in Quick test, 50 questions): about 6,900
    images/min from 300-dpi scans and 9,600/min from 150-dpi scans (5 October 2026).
    Denser sheets draw slower (the built-in Standard exam, 100 questions, measured
    about 5,900 and 8,300).
  If a run in the app is clearly slower than `bench_speed.py`, sample CPU per
  core during the run: workers confined to the efficiency cores (logical CPUs
  16-27 on the i7-14700K busy, 0-15 idle) means Windows background throttling;
  the workers opt out of it since 4 October 2026 (`src/utils/power.py`).
  The live "Sheets / min" on the Process screen is a moving reading over the
  last seconds and fluctuates; compare with the finished line. Handwriting
  reading (Gemini or offline) is a separate phase and not in this rate.
- Guide: chapters of every changed screen updated; screenshots re-captured with
  synthetic data ([[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]]).
- Mac impact recorded in [[mac_updates]].

## Focused packaging gate

The focused list in [[Current_Progress]] ("Validate source before packaging")
remains the packaging gate for the command line and the Olympiad contact path.
The rules below apply to it.

- Run focused tests for every touched subsystem, including failure/cancellation paths.
- Compile/import shared modules and load `templates/main/template.json`.
- Validate lazy Matplotlib: importing the engine, the runner and `main.py` loads no `matplotlib` module (`tests/test_matplotlib_lazy_import.py`).
- Validate platform guards: Windows reports Windows capabilities and rejects the Mac-only template-folder route; Mac-specific imports do not break Windows.
- If UI changed, run the TypeScript/Vite production build and prove `web/dist` and `docs` are synchronized.
- Never change current behavior merely to satisfy obsolete JR/SR or upstream snapshot fixtures.

## Current regression behaviors

- `main.py` without `--template` reads the two baseline sheets with the built-in `olympiad-50` template (the app's default) and writes the same values the former legacy entry point wrote, barcode codes included (`tests/test_current_omr_samples.py`); `templates/main` stays for the Olympiad contact path (`--contactInfoOnly`).
- In the packaged app the same two sheets run through the generic runner with the built-in `olympiad-50` template: 67 columns (`File`, 62 template columns, `Status`, `Review Notes`, `Folder`, `File Path`), status OK, 50 answers each, Excel and (when requested) Access written, port 5757 released on shutdown (`agent/smoke_omr_release.ps1`).
- One- and multi-worker OMR values match.
- OMR-only, standalone contact, combined processing, partial Gemini failure, checkpoint resume, stop/cancellation, and finalizer paths behave as documented.
- Finder metadata is ignored narrowly; real hidden content is retained.
- JPG and Access outputs use atomic publication/replacement.
- Duplicate runs are rejected before output preparation.
- Updater is blocked during work and handles success/failure/rollback states.
- With logs collapsed, no log-tail/stream request or per-line UI state churn
  occurs and all progress cards still update. Opening/refreshing logs returns at
  most 20 labeled recent lines during and after terminal states; errors remain
  visible while collapsed and backend files remain intact.

## Packaged gate

Test the actual final archive in a new disposable location. Verify identity/version, UI/assets, package layout, config policy without exposing secrets, APIs, worker launch, representative real processing, output schema, shutdown, and release of port `5757`.

**Packaged self-test (since 5 October 2026).** Tests from source cannot see modules a frozen build misses
(libraries that import from strings or by folder scans, data files, native libraries): the Windows v1.2.0 EXE
lacked six reportlab barcode modules and a designer layout failed on a client PC ("No module named
'reportlab.graphics.barcode.code93'"). `agent/smoke_release.ps1` therefore first runs
`CRATOR.exe --self-test <report.json>` and `CRATOR_Files\CRATORRunner.exe --self-test <report.json>`
(`src/utils/self_test.py`; checks listed in its module docstring and `CHECKS`) and fails on any error. When you add a
library or a lazily imported feature, add a check there that exercises it; when a check fails, fix the PyInstaller
spec (`collect_submodules` / `collect_data_files` / `collect_dynamic_libs`), never the check.

Actual-Mac verification is mandatory before reporting the merged Mac source as
locally verified. A public Mac release additionally requires a clean-Mac
install/manual replacement test that proves Keychain persistence and a true
newer-version assisted-update cycle. Corrected 25 October 2026 to match the owner's decisions and the 2.0.0
release: Apple signing stays ad-hoc with "Open Anyway" on first open until a Developer ID exists (Developer ID,
notarization and stapling are prepared, not run:
[[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]]); a live Gemini reading on a Mac is
disclosed as not yet checked, not a release gate (Status Dashboard, Verification boundary). Both platforms ship the
same version in one release; 2.0.0 was built from different commits on each (Windows `17ac478`, Mac `a3ca2e2`).
See [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].
