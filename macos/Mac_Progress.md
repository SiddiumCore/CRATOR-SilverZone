# OMR CRATOR for macOS: verified evidence

Last Mac verification: **26 October 2026** · Version **2.1.0** (source: `launch` `25d2a5a`, the published Windows
2.1.0 source, plus the Mac commits `6970acc` and `541c77c`; the production build is `541c77c`) · Build host: Apple M1
Pro (8 performance + 2 efficiency cores, 16 GB), macOS 27.0.1 (26A434), Apple clang 21 · Target: Apple silicon
(arm64), **macOS 14.0 or newer**.

This file records what was actually run on a Mac and what it showed. Plans and procedures are in
`PACKAGING.md`; open issues for the shared code are in `FINDINGS.md`; the result of each Windows change is in
`PARITY.md`.

> **Status:** 2.1.0 passes the full test suite (11,334 passed, 0 failed) and all 14 Mac gates on its TEST build;
> against 2.0.0 it reads every sheet identically except the intended F23/F24 changes, 96% to 135% faster on the
> 1,200 olympiad sheets and the owner's two batches, and within 1% on the 300-sheet benchmark (section 5). **Published 26 October 2026** (02:57 IST) in the public v2.1.0 release beside Windows 2.1.0,
> signed by the owner with `rel-2026a` (section 9). Sections 6 and 7 are the 2.0.0 accuracy and UI campaigns, still
> the deepest UI and accuracy record of the Mac app. 2.0.0 was published 16 October 2026 and replaced 17 October
> 2026 with the Tab fix.

## 1. Environments

| Env | Contents | Check |
| --- | --- | --- |
| `crator_mac` (release builds) | conda-forge Python 3.10.22 + `release/requirements-mac-build.txt` (runtime versions = Windows release) + Nuitka 4.2.2 + OpenCV 4.12.0.88 built without FFmpeg | `pip check` clean; no test package |
| `crator_mac_test` (tests, gates) | the same + `release/requirements-mac-test.txt` (pytest, scikit-image, SciPy 1.14.1, jsonschema, Playwright 1.64) | `pip check` clean |

Unchanged for 2.1.0: no requirement file changed since 2.0.0; `pip check` clean in both on 26 October 2026.

## 2. OpenCV without the GPL FFmpeg

The PyPI macOS wheel of opencv-python 4.12.0.88 links Homebrew FFmpeg configured `--enable-gpl
--enable-version3` with x264/x265 (libavutil: "GPL version 3 or later"). `release/build_opencv.sh`
builds the official source package (SHA-256 `8b738389…d2994d`) with only `WITH_FFMPEG=OFF` and
`WITH_AVIF=OFF`; everything else equals the official wheel's build information (bundled libjpeg-turbo
3.1.0, libpng 1.6.43, libtiff 4.6.0, WebP, OpenJPEG, zlib, OpenEXR; NEON; Accelerate; Carotene; GCD).
The resulting `cv2.abi3.so` links only macOS system frameworks.

- `release/check_opencv_equivalence.py`: **2,059 images** (all repository inputs and samples and the
  owner's test folder) decode bit-identically in 7 read modes; JPEG/PNG/WebP encoders byte-identical
  on 83 images.
- Full reading results (records, CSV, Excel) with each OpenCV: **identical on 20 sample sets, 1,023
  sheets**, including the owner's 990 EBSR/RBSR sheets.
- Measured for 2.0.0 (15 October 2026); 2.1.0 ships the same OpenCV build (4.12.0, cached by `build_opencv.sh`).

## 3. Test suites (Keychain-isolated, `macos/run_tests.sh`)

- **2.1.0**, commit `6970acc` (the Keychain stand-in reads `security -i`, `WINDOWS_ONLY` empty), 26 October 2026:
  `macos/run_tests.sh tests macos/tests` **11,334 passed, 0 failed**, 93 skipped (Windows-only or opt-in Worker
  tests, each marked in the shared test files), 2 xfailed (expected), 10 min 17 s. Mac suite alone **78 passed** (also
  after the gate changes of `541c77c`). `cd web && npm test`: **21 passed** (9 + 12). Login Keychain CRATOR items 2
  before and 2 after.
- 2.0.0: shared + Mac suites (`macos/run_tests.sh tests macos/tests`) on commit `a3ca2e2`, 17 October 2026: **10,698 passed**, 1
  failed (a Mac test that still expected to apply the F15 correction itself; fixed in `3c498ec`, the Mac suite then 78 of 78). On `b30ee06`, 16 October:
  **10,695 passed, 0 failed**, 85 skipped (Windows-only or opt-in Worker tests; listed with reasons in
  `tests/mac_guard.py`), 2 xfailed (expected), 9 min 56 s (the same on 15 October). Mac suite alone: **78 passed,
  0 skipped** (including the real Java/Jackcess `.accdb` round trip and the release-tool checks).
- The login Keychain's CRATOR items are counted before and after every run: unchanged.

## 4. Build

**2.1.0** (26 October 2026): TEST build `2.1.0-6970acc-20261025T191527Z` in 333 s (Nuitka compile 269 s), production
build `2.1.0-541c77c-20261025T211119Z` (`--unsigned`) in 308 s (compile 260 s). Both: 0 Mac text corrections (built
purely from the shared source), Guide check 0 problems, notices gate 63 components and 0 unmapped files,
compiled-code gate passed. The production build took its release date 2026-10-25 from the signed Windows feed. The
app code of both builds is the same: `541c77c` changed only `mac_gates.py`, `README.md` and `FINDINGS.md`, none of
which is staged into the app.

2.0.0: `release/build.sh --mode test --entitlement paid` (TEST keys, never publishable): build steps and
timings (ccache warm) — compile 264 s, whole build about 5.5 minutes. Notices gate: every payload
file accounted for (**1,424 third-party files mapped to 63 components, 0 unmapped**, the rest CRATOR's
own), licences reviewed (all permissive; Java runtime GPL-2.0 with Classpath
Exception; Nuitka runtime exception; FreeType licence credit shipped). Compiled-code gate: every
`agent`/`src`/`main`/`macos` module is a compiled module; no `.py`/`.pyc` of CRATOR ships.

## 5. Release gates on the TEST app (`release/gates/run_gates.sh --mode all`)

### 2.1.0

Build `2.1.0-6970acc-20261025T191527Z`, 26 October 2026, `--owner-scans Crator_Test/Input`, TEST licence server on
127.0.0.1:18791. **14 of 14 gates passed** on the second run (evidence `<build>/gates/`; the first run's in
`<build>/gates-run1/`). The first run failed licensing, keychain and launcher, all from the gate code: the gates
asked `/api/licence` once right after start-up and saw "checking" (the Mac licence now loads about 0.1–0.2 s after
the integrity check because F2 reads `diskutil` twice, FINDINGS F37), and the launcher gate ran the Keychain
stand-in from `~/Documents`, so the Dock-opened TEST app needed the owner's Documents permission (macOS asked on
screen at 00:55, the stand-in waited, activation timed out). Both fixed in `541c77c`; the app was not changed. In the
second run the Mac went to idle sleep on battery at 01:05 (display off), so its wall time was 86 minutes and its
speed rounds after 01:05 are disturbed: the speed row quotes the first run (before the sleep).

| Gate | Result |
| --- | --- |
| static | codesign `--verify --deep --strict` valid; 214 Mach-O files, all arm64; **0 dependencies outside the app or macOS**; tamper check `ok`; 1,551 files, 706.9 MB; minimum macOS 14.0 |
| hardening | hardened runtime on the launcher, CRATOR, CRATORRunner and Java; `DYLD_INSERT_LIBRARIES` into CRATOR and CRATORRunner **refused**; `DYLD_LIBRARY_PATH` ignored |
| selftests | agent 14/14, runner 8/8, Mac 12/12 (real TLS to crator-api.eleway.in and api.github.com, a Keychain round trip on a disposable item, Java/Jackcess `.accdb`) |
| startup | 5 warm starts: health in **0.66 s** (median), signed tamper check of all files done in 0.90 s |
| licensing | paid activation → licensed batch (2 rows, 67 columns, 50 answers, CSV/XLSX/ACCDB) → licence kept after restart; free demo with contact details → sealed batch → evaluation with DEMO marks in both workbooks, the analysis PDF and report cards; 5 checked sheets; runner without ticket exits 24 |
| samples | built app == source on **20 sample sets / 1,023 sheets** (records, CSV, Excel), including the owner's 990 |
| speed | 8 workers (4 processes × 2 threads), median of 3: 300-sheet benchmark **10,485 sheets/min** built vs 7,535 source; 1,200 full-size olympiad sheets **8,108/min** vs 7,317 (second run, partly asleep: 10,500 vs 7,567 and 7,719 vs 6,994) |
| tamper | one changed byte in a shipped template → `tampered`, licence read-only; exact restore → `ok` |
| readonly | runs from a read-only disk image; integrity ok |
| lifecycle | duplicate start 409; Stop mid-batch → 0 processes; **Quit (SIGTERM) during a 4,000-sheet batch → all 5 runner processes gone in 0.21 s**; a second launch leaves the first running |
| keychain | licence key stored only in the login Keychain by Apple's `security -i` (F3), never in clear in any file; read back after restart; the one test item removed (CRATOR items 2 before, 2 after) |
| updates | signed TEST feed → 2.1.1 offered → verified download into Downloads (Archive Utility opened it, as for a user) → app bundle byte-identical |
| launcher | opened through LaunchServices (`open -g`): 1,200-sheet batch at **7,837 sheets/min** vs 7,719 for the runner started directly in the same run (no App Nap slowdown); Quit via Apple Event stops agent and launcher |
| ui | WebKit and Chromium: Tab never stands still in the first-run dialog or Open-source licences, Enter opens a closed section and the next Tab enters it; Expand sidebar works at its centre, 7 named icon buttons, Tab/Shift+Tab stay in dialogs (also one opened on top) and in the screenshot viewer, the AI key panel explains an environment key; Evaluate with no file ticked writes no workbook (a request without `formats` still writes Excel) |

### 2.0.0 against 2.1.0 on this Mac (TEST apps `ec168ca` and `6970acc`)

- **Sheet by sheet** (status, values, review reasons, straightening matrix, bubble statistics), 8 workers: the 33
  repository sample sheets identical; the owner's 990 sheets, read with the bullseye template drawn in the 2.0.0
  campaign (section 6): identical except the intended changes. F23: `EBSR1250466` (crossed stream fills) and
  `RBSR0180511` (solid Absent, blank with status OK in 2.0.0) are read and flagged "Read from the bubble's centre".
  F24: the 9 wrongly aligned RBSR018 sheets are refused (10°–23° off square, page scores 0.107–0.318, refused below
  0.38).
- **Reading speed** (built runners, 8 workers, alternating, median of 4 after a warm-up round): 1,200 olympiad sheets
  4,148 → **8,126** sheets/min (+95.9%), owner EBSR125 4,478 → **10,542** (+135%), owner RBSR018 4,630 → **10,034**
  (+117%), 300-sheet benchmark 10,567 → 10,465 (−0.96%; inside the owner's 2%). The gain is P1 (each batch tries its
  own marker size first, ADR-038).
- **F36:** this Mac's maximum is 9 workers; 2.1.0 runs 4 processes with 9 threads (2.0.0: 8), 8,255 sheets/min, and
  every one of 1,200 sheets equals a 1-worker run.
- **F2/F3:** activated with 2.0.0, then 2.1.0 on the same data: licensed, Terms not asked again, the state re-signed
  with the Data-volume fingerprint; every `security` call logged: 2.1.0 stores with `security -i` only, the key on no
  command line (2.0.0: once). **F6:** a stray `.dylib` or `.so` in the payload makes 2.1.0 `tampered` (2.0.0 did not
  notice).

### 2.0.0

Build `2.0.0-ec168ca-20261016T184308Z` (commit `ec168ca`, shared source with the 22 corrections and the Tab fix), 17 October 2026,
`--owner-scans Crator_Test/Input`. **14 of 14 gates passed** (evidence in `<build>/gates/`). The same gates
also passed on the earlier builds `b30ee06` (16 October) and `97cf8b1m` (15 October), both removed.

| Gate | Result |
| --- | --- |
| static | codesign `--verify --deep --strict` valid; 214 Mach-O files, all arm64; **0 dependencies outside the app or macOS**; tamper check `ok`; 1,551 files, 709 MB; minimum macOS 14.0 |
| hardening | hardened runtime on the launcher, CRATOR, CRATORRunner and Java; a real `DYLD_INSERT_LIBRARIES` injection into CRATOR and CRATORRunner is **refused** (without the hardened runtime it ran); `DYLD_LIBRARY_PATH` ignored |
| selftests | agent 14/14, runner 8/8, Mac 12/12 (incl. real TLS to crator-api.eleway.in and api.github.com, a Keychain round trip on a disposable item, Java/Jackcess `.accdb`) |
| startup | 5 warm starts: health in **0.64 s** (median), signed tamper check of all 1,551 files done in ≈ 0.9 s |
| licensing | paid activation → licensed batch (2 rows, 67 columns, 50 answers, CSV/XLSX/ACCDB) → licence kept after restart; free demo with contact details → sealed batch → evaluation with DEMO marks in Excel, analysis PDF, report cards; checked sheets; runner without ticket exits 24 |
| samples | built app == source on **20 sample sets / 1,023 sheets** (records, CSV, Excel), including the owner's 990 |
| speed | 8 workers (the app's recommendation, 4 processes × 2 threads), median of 3: 300-sheet benchmark **10,489 sheets/min** built vs 7,527 source; 1,200 full-size olympiad sheets **4,085/min** vs 3,749 (earlier runs: 10,476 vs 7,513 and 4,017 vs 3,409; 10,228 vs 7,452 and 3,685 vs 3,563; 10,554 vs 7,485 and 4,126 vs 3,718) |
| tamper | one changed byte in a shipped template → `tampered`, licence read-only; exact restore → `ok` |
| readonly | runs from a read-only disk image; integrity ok |
| lifecycle | duplicate start 409; Stop mid-batch → 0 processes; **Quit (SIGTERM) during a 4,000-sheet batch → all 5 runner processes gone in 0.22 s**; a second launch leaves the first running |
| keychain | licence key stored only in the login Keychain (`/usr/bin/security`), never in clear in any file; read back after restart; test item removed |
| updates | signed TEST feed → newer version offered → verified download into Downloads → app bundle byte-identical |
| launcher | opened through LaunchServices (`open -g`, in the background): 1,200-sheet batch at **4,129 sheets/min** vs 4,085 for the runner started directly (no App Nap slowdown); Quit via Apple Event stops agent and launcher |
| ui | WebKit and Chromium: Tab walks through the first-run dialog and Open-source licences never stand still, Enter opens a closed section and the next Tab enters it; Expand sidebar works at its centre, 7 named icon buttons, Tab/Shift+Tab stay in dialogs (also in a dialog opened on top) and in the screenshot viewer, AI key panel explains an environment key; Evaluate with no file ticked writes no workbook (a request without `formats` still writes Excel). The same gate on the previous build fails all of these as expected |

## 6. Accuracy on the owner's sheets (2.0.0, campaign E)

With 2.1.0 the two shared-engine issues found here are fixed: the 9 falsely aligned scans are refused (F24) and the
solid one- and two-bubble marks are read and flagged (F23); section 5.


`Crator_Test/Input` holds 990 Silverzone "classes 3rd onwards" sheets (EBSR125: 447, RBSR018: 543),
a different form from the built-in olympiad-50 template; the old Main template is refused by 2.0
(FINDINGS F1). Campaign E drew a template for this form in the app's Drawer (Auto-detect plus one
hand-drawn paper-type column, 55 output columns named like the 1.1 CSV), processed all 990 sheets
in the built Mac app, and compared every cell with the 1.1 results (`Output/Output.csv`). Every one of
the 1,481 disagreeing cells was cropped from the original scan and judged by eye.

| Run | Cells | Agree with 1.1 | Notes |
| --- | ---: | ---: | --- |
| One drawn template for all 990 | 54,450 | **97.28 %** | 1,476 of 1,481 differences are form compatibility: 39 RBSR scans are a print variant without the bullseye targets (30 refused, 9 wrongly "aligned", FINDINGS F24) and 1 sheet with an inked-over target |
| Right template per variant (+ tight 1-/2-bubble boxes) | 54,450 | **99.906 %** | 51 differences: 45 on the inked-over sheet (refused, correct), 1 ambiguous correction ring, 1 light pencil left out at Standard, **4 where 2.0 is right and 1.1 was wrong** |

- Speed of these runs in the app: about 4,000 full-size sheets per minute (8 workers).
- WebKit and Chromium gave identical values and review flags for all 990 sheets.
- Two shared-engine accuracy issues found here are in FINDINGS: F23 (a solid mark in an over-sized
  one-bubble box reads blank with status OK; reproduced by Claude with the plain source engine) and F24.

## 7. UI campaigns (2.0.0; Codex GPT-6.1-Sol, xhigh; every finding re-checked by Claude)

Five independent Codex agents drove the built TEST app through its own UI in WebKit (Safari's
engine) and repeated key flows in Chromium, each against its own isolated app instance (own user
data, TEST licence server, Keychain stand-in), 15 October 2026 22:05–23:25. Native folder choosers
were intercepted (one chooser reached the screen via Results → "Open a CRATOR results folder" and was
closed; a guard closed two more instantly).

| Area | Covered (examples) | Findings |
| --- | --- | --- |
| A Process + Results | every Process option, 29 runs / 1,672 rows reconciled CSV = XLSX = review records, ACCDB, Stop, handwriting stop/continue/retry, review editor, bulk actions, filters, exports, Unicode paths | 5 (F26, F33–F36) |
| B Templates | gallery, import/export, Drawer (every tool, alignment mode, auto-detect, 13 barcode types + QR), Designer (127 number controls, 49 toggles), Print (17 PDFs checked; printed → scanned → read back exactly) | 3 (F30–F32) |
| C Evaluate | keys (typed, pasted, imported), sets, 5 partial-marking modes, 5 ranking methods, every tie-break, grace, sections; totals, ranks, percentiles and all 50 item statistics recomputed independently and matched; report cards, checked sheets | 4 (F22, F27–F29) |
| D Licence, Settings, Guide, Tools, shell | demo and paid activation, offline licence file, privacy and legal pages, all Settings, 16 Guide chapters (72 screenshots), search and keyboard, JPG compression, file-name check | 4 (F18–F21) |
| E Owner's sheets | section 6 | 4 (F23–F26) |

The 20 reports are 19 distinct issues, FINDINGS F18–F36 (A-005 and E-004 are the same), none in the
Mac-only code. Claude confirmed 12 directly: D-001…D-003 reproduced in WebKit/Chromium,
D-004, C-001, C-002, C-004, B-003, A-001 and A-003 by their cause in the code, E-001 with the plain source
engine, E-002 from its saved aligned image. The other 8 (A-002, A-004, A-005, B-001, B-002, C-003, E-003,
E-004; all minor UI behaviour) rest on the agents' reproductions in both browsers with screenshots.
**Corrected in the Mac build** (`release/mac_text_patches.json`,
verified in WebKit and Chromium on the rebuilt app): F18 Expand sidebar button, F19 button names, F20
Safari Tab leaving dialogs and the lightbox, F21 AI key panel with an environment key, F22 Excel
written although unticked. The other 14 (F23–F36) are shared behaviour, identical on Windows, documented
with causes and fixes in `FINDINGS.md`.

## 8. Not automated (owner checks on a Mac)

1. First open of the downloaded ZIP: "Open Anyway" in Privacy & Security.
2. Browse… on the Process screen: the native folder chooser opens and returns the folder.
3. The first batch from Downloads/Documents/Desktop: macOS asks for folder access; allow.
4. Optional: Settings → AI handwriting with a real Gemini key, then a run with AI boxes.
5. Done for 2.1.0 (26 October 2026, with the owner): the Dock icon of the signed app, photographed in Dark and in
   Light mode: the new emblem on its light rounded tile, sharp, the same size and corner shape as its neighbours.

## 9. Artifacts (in `macos/dist/`)

| Build | What | State |
| --- | --- | --- |
| `2.1.0-541c77c-20261025T211119Z` | **Production**, paid, release date 2026-10-25 (from the Windows feed), minimum macOS 14.0, ad-hoc Apple signature; commit `541c77c` (shared source of `25d2a5a`) | **Published, owner-signed, 26 October 2026** (uploaded 21:26–21:28 UTC = 02:56–02:58 IST) in `SiddiumCore/CRATOR-releases` v2.1.0 beside Windows 2.1.0: `CRATOR-2.1.0-mac-arm64.zip` = `CRATOR-macOS-arm64.zip`, **268,893,710 bytes, SHA-256 `08bf647ae882bc75c4806b806259fb09e0a7cfe2c2e43e9f4e69d3db6d51cb49`**, `.sha256`, and the re-signed two-platform `release.json` (589 bytes, SHA-256 `b0ac42d3…9b5306db`) + `.sig` (`f53f864e…618560b6`): every top-level field and the Windows entry unchanged, verified with the built-in key. Before upload: signing dry run passed; the uploaded ZIP extracted again: codesign valid, tamper check `ok` with the release key, self-tests agent 14/14, runner 8/8, Mac 11/11 (with network). After upload: GitHub's digests equal the local SHA-256; `latest/download/release.json` lists `win-x64` and `mac-arm64` and verifies; both public ZIP addresses download `08bf647a…`; v2.1.0 is the latest release. App: 1,550 files, 706.9 MB. Shared privately as `mac-build-2.1.0-541c77c-20261025T211119Z` (pre-release in `SiddiumCore/OMR`). |
| `2.1.0-6970acc-20261025T191527Z` | TEST build of the same app code (TEST keys, loopback services): **NEVER PUBLISH** | Passed all 14 gates (section 5); evidence in `gates/`, `gates-run1/`, `compare-2.0.0/`, `item-checks*/`, `f36/` |
| `2.0.0-a3ca2e2-20261016T185615Z` | **Production**, paid, release date 2026-10-13, minimum macOS 14.0, ad-hoc Apple signature; commit `a3ca2e2`, built purely from the shared source (all 22 former Mac corrections adopted there in `9aeda0a`) plus the Tab fix (`71f0b5d`) | **Published, owner-signed, 17 October 2026** in `SiddiumCore/CRATOR-releases` v2.0.0: `CRATOR-2.0.0-mac-arm64.zip` = `CRATOR-macOS-arm64.zip`, **271,040,027 bytes, SHA-256 `9db8f9a1c814f41c4bb5826e5f2af013c40b86d3ff101a57baf505729eae9bbe`**, `.sha256`, and the re-signed two-platform `release.json`(+`.sig`; Windows entry byte for byte). Checked from the public URLs (both ZIP addresses, `latest/download/release.json` verified with the built-in key). Signed app self-tests 14/14 and 10/10, extracted copy codesign valid and integrity ok, signing dry run passed. Shared privately as `mac-build-2.0.0-a3ca2e2-20261016T185615Z`. |
| `2.0.0-ec168ca-20261016T184308Z` | TEST build of the same app source (TEST keys, loopback services): **NEVER PUBLISH** | Passed all 14 gates (section 5); holds the gate evidence in `gates/` |

**Replaced the same day:** the first published Mac file (build `b30ee06-20261016T112316Z`, SHA-256 `361fa12f…507cd00e`,
16 October) had a Tab regression from the Mac F20 correction: in "Start using CRATOR" and Open-source licences, Tab
stopped at a closed section (Chromium and WebKit; mouse unaffected). Found by the Windows session, reproduced on the Mac
(34 of 40 presses stuck), fixed in the shared source, and the Mac files of v2.0.0 were replaced on 17 October before
the website linked them (downloads until then: the owner's and the checks'). The `ui` gate now walks Tab through both
dialogs and fails on the old build.

After signing, `macos/dist/OMR CRATOR.app`, `CRATOR-<version>-mac-arm64.zip` (+ `.sha256`) and `CRATOR-macOS-arm64.zip`
are the newest release (now 2.1.0; the 2.0.0 ZIPs stay beside them); `feed/` and `UPLOAD-STEPS.txt` in the build
folder say what was uploaded (`PACKAGING.md` section 5). The website still links the Mac 2.0.0 ZIP until its two
`MAC_` values are changed (`WINDOWS_HANDOFF.md`).
