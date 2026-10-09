---
type: runbook
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-09
tags: [crator, runbook/testing]
---

# Test and release gates

## Windows v2 TEST artifact gate (phase 6b-2b)

Latest evidence (9 October 2026, HEAD `381d2c0`): **all eight TEST artifact gates pass**.
The rebuilt 300-sheet whole-command medians are **4.187579 s built / 4.373073 s source
(−4.241740%, required ≤+2%)**; reading medians are **3.809 / 4.020 s (−5.248756%)**.
Five warm starts: median **1.529448 s health / 1.903413 s completed integrity**. Source JUnit:
**1,915 collected = 1,905 passed + 8 skipped + 2 xfailed**, zero failures/errors, 423.507 s;
58 focused tests pass. The old +11.153% speed failure was redundant full-payload runner hashing.
The runner retains its independent executable signature/version/build/path/size/hash checks and
model authentication; the agent/updater retain full inventories. No additional runtime fix was made.

Evidence: `dist/nuitka/rerun-381d2c0/REPORT.md`; previous evidence remains in
`scratchpad/codex/p6b2b/`. Build commands took **557.739 s (2.0.0)** and **564.475 s (2.0.1)**.
The 2.0.0 ZIP is **228,572,291 bytes**, SHA-256
`39a9dfecfe42ea9c216a281481dec97c838afd0e715260b38df10ef7a425be2c`.
The 2.0.1 ZIP is **228,572,240 bytes**, SHA-256
`0ebd263f4c4ec26c085608d8cd36ac8f1d45e956dc3aa018106a55dfb0bc39c9`.
Both self-tests (14/8 checks), install/UI (2 assets), licensing/demo (2 scored sheets,
Evaluate 1.131308 s, missing-ticket exit 24), identical samples (18 sets / 33 sheets),
one-byte tamper/restore, signed commit/forced rollback and read-only install (2 refused
write probes, ACL restored) pass. The retained PowerShell smoke produces 2 rows / 67
columns / 50 populated answers per sheet. TEST approval does not replace production
provisioning, installer, Authenticode or clean-machine gates.

The v2 release scripts and evidence supersede the legacy packaging instructions below.
Use `build/nuitka/build_release.ps1 -Test -Entitlement paid`, never change `omr` packages.
Run the full source suite with `--junitxml=<evidence>/pytest-full.xml`; derive exact
collected/pass/skip/xfail counts from XML, distinguishing xfails from ordinary skips.
Run `tools/check_readability.py`, preserve tracked CRLF, and run the shipped UI build.
Do not mirror UI assets into `docs/` during this unattended phase.

1. Audit the actual ZIP and signed payload: v2 three-root layout, no live config,
   plain ONNX, pyzbar or OpenCV FFmpeg; six encrypted models and `ffi-8.dll` present.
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
  - the 401-sheet Silverzone set (the two sample scans copied about 200 times
    each, half of them 1600×1133): 3,750/min with 8 workers, 4,770 with 18,
    4,800 with 20, 4,620 with 24 (the "up to 4,700 sheets a minute" in the
    film; round 3 measured 3,740 and 4,753);
  - CRATOR's own engine (7 October 2026, ADR-024), old and new alternated in
    one session, mean of 2 rounds: 400 Silverzone sheets 6,342/min with 8
    workers and 8,848 with 24 (old engine 3,831 and 4,701); the owner's 1,289
    EBSR scans with `ebsr0021273` 6,942 with 8 and 11,546 with 24 (old 4,001 and
    5,106). Whole command: 5,506 / 7,280 and 6,607 / 10,650;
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
remains the packaging gate for the command line and the Silverzone contact path.
The rules below apply to it.

- Run focused tests for every touched subsystem, including failure/cancellation paths.
- Compile/import shared modules and load `templates/main/template.json`.
- Validate lazy Matplotlib: importing the engine, the runner and `main.py` loads no `matplotlib` module (`tests/test_matplotlib_lazy_import.py`).
- Validate platform guards: Windows reports Windows capabilities and rejects the Mac-only template-folder route; Mac-specific imports do not break Windows.
- If UI changed, run the TypeScript/Vite production build and prove `web/dist` and `docs` are synchronized.
- Never change current behavior merely to satisfy obsolete JR/SR or upstream snapshot fixtures.

## Current regression behaviors

- `main.py` without `--template` reads the two baseline sheets with the built-in `silverzone-olympiad` template (the app's default) and writes the same values the former legacy entry point wrote, barcode codes included (`tests/test_current_omr_samples.py`); `templates/main` stays for the Silverzone contact path (`--contactInfoOnly`).
- In the packaged app the same two sheets run through the generic runner with the built-in `silverzone-olympiad` template: 67 columns (`File`, 62 template columns, `Status`, `Review Notes`, `Folder`, `File Path`), status OK, 50 answers each, Excel and (when requested) Access written, port 5757 released on shutdown (`agent/smoke_omr_release.ps1`).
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
locally verified. A public Mac release additionally requires a valid live
Gemini success check, stable Developer-ID signing/notarization/stapling, a
clean-Mac install/manual replacement test that proves Keychain persistence, and
a true newer-version assisted-update cycle. A dual-platform release also needs
the Windows package rebuilt and validated from the identical source and version.
See [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].
