# OMR CRATOR for macOS: verified evidence

Last Mac verification: **16 October 2026** · Version **2.0.0** (source: `launch` commit `b30ee06`, which
includes this `macos/` folder) · Build host: Apple M1 Pro (8 performance + 2 efficiency cores, 16 GB), macOS 27.0.1 (26A434),
Xcode Command Line Tools clang 21 · Target: Apple silicon (arm64), **macOS 14.0 or newer**.

This file records what was actually run on a Mac and what it showed. Plans and procedures are in
`PACKAGING.md`; open issues for the shared code are in `FINDINGS.md`.

> **Status:** the final TEST build passes all 14 Mac gates below, five UI campaigns covered every
> screen, and on the owner's 990 sheets it agrees with the 1.1 app in 99.9 % of 54,450 answer cells when
> each form variant has its own template; the rest are explained cell by cell (section 6). **Published
> 16 October 2026** in the public v2.0.0 release and **replaced 17 October 2026** with the Tab fix (owner signed
> with `rel-2026a` both times; section 9).

## 1. Environments

| Env | Contents | Check |
| --- | --- | --- |
| `crator_mac` (release builds) | conda-forge Python 3.10.22 + `release/requirements-mac-build.txt` (runtime versions = Windows release) + Nuitka 4.2.2 + OpenCV 4.12.0.88 built without FFmpeg | `pip check` clean; no test package |
| `crator_mac_test` (tests, gates) | the same + `release/requirements-mac-test.txt` (pytest, scikit-image, SciPy 1.14.1, jsonschema, Playwright 1.64) | `pip check` clean |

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

## 3. Test suites (Keychain-isolated, `macos/run_tests.sh`)

- Shared + Mac suites (`macos/run_tests.sh tests macos/tests`) on commit `a3ca2e2`, 17 October 2026: **10,698 passed**, 1
  failed (a Mac test that still expected to apply the F15 correction itself; fixed in `3c498ec`, the Mac suite then 78 of 78). On `b30ee06`, 16 October:
  **10,695 passed, 0 failed**, 85 skipped (Windows-only or opt-in Worker tests; listed with reasons in
  `tests/mac_guard.py`), 2 xfailed (expected), 9 min 56 s (the same on 15 October). Mac suite alone: **78 passed,
  0 skipped** (including the real Java/Jackcess `.accdb` round trip and the release-tool checks).
- The login Keychain's CRATOR items are counted before and after every run: unchanged.

## 4. Build

`release/build.sh --mode test --entitlement paid` (TEST keys, never publishable): build steps and
timings (ccache warm) — compile 264 s, whole build about 5.5 minutes. Notices gate: every payload
file accounted for (**1,424 third-party files mapped to 63 components, 0 unmapped**, the rest CRATOR's
own), licences reviewed (all permissive; Java runtime GPL-2.0 with Classpath
Exception; Nuitka runtime exception; FreeType licence credit shipped). Compiled-code gate: every
`agent`/`src`/`main`/`macos` module is a compiled module; no `.py`/`.pyc` of CRATOR ships.

## 5. Release gates on the final TEST app (`release/gates/run_gates.sh --mode all`)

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

## 6. Accuracy on the owner's sheets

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

## 7. UI campaigns (Codex GPT-6.1-Sol, xhigh; every finding re-checked by Claude)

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

## 9. Artifacts (in `macos/dist/`)

| Build | What | State |
| --- | --- | --- |
| `2.0.0-a3ca2e2-20261016T185615Z` | **Production**, paid, release date 2026-10-13, minimum macOS 14.0, ad-hoc Apple signature; commit `a3ca2e2`, built purely from the shared source (all 22 former Mac corrections adopted there in `9aeda0a`) plus the Tab fix (`71f0b5d`) | **Published, owner-signed, 17 October 2026** in `SiddiumCore/CRATOR-releases` v2.0.0: `CRATOR-2.0.0-mac-arm64.zip` = `CRATOR-macOS-arm64.zip`, **271,040,027 bytes, SHA-256 `9db8f9a1c814f41c4bb5826e5f2af013c40b86d3ff101a57baf505729eae9bbe`**, `.sha256`, and the re-signed two-platform `release.json`(+`.sig`; Windows entry byte for byte). Checked from the public URLs (both ZIP addresses, `latest/download/release.json` verified with the built-in key). Signed app self-tests 14/14 and 10/10, extracted copy codesign valid and integrity ok, signing dry run passed. Shared privately as `mac-build-2.0.0-a3ca2e2-20261016T185615Z`. |
| `2.0.0-ec168ca-20261016T184308Z` | TEST build of the same app source (TEST keys, loopback services): **NEVER PUBLISH** | Passed all 14 gates (section 5); holds the gate evidence in `gates/` |

**Replaced the same day:** the first published Mac file (build `b30ee06-20261016T112316Z`, SHA-256 `361fa12f…507cd00e`,
16 October) had a Tab regression from the Mac F20 correction: in "Start using CRATOR" and Open-source licences, Tab
stopped at a closed section (Chromium and WebKit; mouse unaffected). Found by the Windows session, reproduced on the Mac
(34 of 40 presses stuck), fixed in the shared source, and the Mac files of v2.0.0 were replaced on 17 October before
the website linked them (downloads until then: the owner's and the checks'). The `ui` gate now walks Tab through both
dialogs and fails on the old build.

After signing, `macos/dist/OMR CRATOR.app`, `CRATOR-2.0.0-mac-arm64.zip` (+ `.sha256`) and `CRATOR-macOS-arm64.zip`
are the release; `feed/` and `UPLOAD-STEPS.txt` in the build folder say what was uploaded (`PACKAGING.md` section 5),
and `WEBSITE.md` has the website edits.
