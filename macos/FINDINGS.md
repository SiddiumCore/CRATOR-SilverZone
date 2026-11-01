# Findings for the shared code (from the macOS work, 15 October 2026)

Building and testing OMR CRATOR 2.0.0 on a Mac surfaced the points below. They concern files
outside `macos/`, so they were **not changed** here (the Mac folder is the only thing copied
between the machines). Each has the evidence and a recommendation; nothing here blocks the Mac
release unless it says so. Where the Mac needed a workaround, it is inside `macos/` and named.

> **Status 26 October 2026.** Windows adopted F13, F15 and F18–F22 (`9aeda0a`) and fixed F2–F8, F10–F12, F14, F16,
> F17 and F23–F36 (commits of 16–17 October; F23 `d910ae6`, F24 `ea7a549`; `git log` names each F number). F1 stays
> as it is (decided), F9 is Mac-only (done here). The Mac 2.1.0 build verified the fixes on a real Mac (`PARITY.md`,
> `Mac_Progress.md`), F2 and F3 included. The 22 Mac build-time corrections were removed from
> `release/mac_text_patches.json` (17 October). **New: F37** (small, for the Windows side to decide).

**In order of importance:**

| # | What | Where | Mac build |
| --- | --- | --- | --- |
| F15 | Every Mac licence request refused (`os.build` too long) | `src/licensing/client.py` | corrected |
| F23 | Solid mark in an over-sized 1-bubble box reads blank, sheet OK | reader / Drawer auto-detect | reported only |
| F24 | Sheets without the template's markers can be "aligned" to a wrong frame | marker alignment | reported only |
| F27 | Unused empty set zeroes Question Analysis maxima and reliability | `src/scoring/engine.py` | reported only |
| F33 | Bulk Undo also undoes a newer correction of the same cell | `src/generic/runstore.py` | reported only |
| F22 | Evaluate writes Excel although unticked | `agent/api_eval.py` | corrected |
| F18–F21 | Collapsed sidebar, button names, Safari Tab in dialogs, env-key panel | `web/src` | corrected |
| F1–F6, F12, F13 | legacy crop check, fingerprint disk, key in argv, Mac wording, resource root, tamper suffixes, TEST-build keys | shared | F13 corrected |
| F25–F36 rest, F7–F11, F14, F16, F17 | smaller UI, Guide, notices, tests, logging | shared | reported only |
| F37 | Mac fingerprint reads `diskutil` twice: +about 0.2 s per app, batch and grading-worker start | `src/licensing/fingerprint.py` | reported only |

## BLOCKER (fixed in the Mac build; please fix in the shared source)

### F15. Every Mac licence request was refused by the licence server
- **What:** `src/licensing/client.os_info()` sends `"build": platform.version()`. On Windows that is
  short (`10.0.22631`); on macOS it is Darwin's kernel banner, about 100 characters
  (`Darwin Kernel Version 27.0.0: … RELEASE_ARM64_T6000`). The server (`licensing/worker/src/validation.ts`
  `osInfo`) accepts at most 40, so `/v1/activate`, demo start, renewal and offline requests from a Mac
  all fail with "That request could not be read". Found by the Mac licensing gate against the local
  TEST server; the production server has the same rule, so no Mac customer could have activated.
- **Mac build:** corrected in the staged source (`macos/release/mac_text_patches.json`, entry for
  `src/licensing/client.py`): on macOS it sends the macOS version and build (`27.0.1`, `26A434`, as
  `sw_vers` shows them); the Windows branch returns exactly what it returned before.
- **Please:** make the same change in `src/licensing/client.py` (the JSON holds the exact text). The
  usage-statistics facts (`computer_facts`) already send the short values and pass the schema.

## Product behaviour

### F1. Legacy-format templates refuse wide answer frames (EBSR/RBSR sheets)
- **What:** the owner's test sheets `Crator_Test/Input/EBSR125` and `RBSR018` (990 Silverzone
  "classes 3rd onwards" sheets) read with the old **Main** template: the 1.1 app read 951 of them
  (`Output/Output.csv`, 23 September); CRATOR 2.0 marks 988 of 990 "Alignment markers not found".
- **Why:** the markers ARE found (`SheetTemplate.straighten` succeeds); the straightened frame of
  this form is wider than tall (600 × 570, aspect 0.95) and `src/generic/crop_check.is_valid_crop`
  (used for templates without a `crator` block, `runner.py` "legacy_validation") accepts only
  aspect 1.0–2.0. Drawer/Designer templates use `generic_crop_is_valid` against their own page
  size and are not affected. Same on Windows (shared code).
- **Recommendation:** if customers still use legacy templates on wide-frame forms, compare the crop
  with the template's own `pageDimensions` aspect instead of a fixed 1.0–2.0; otherwise make sure
  every such customer has a drawn template. The Mac accuracy test uses a template drawn in the app.

### F23. A solid mark in an over-sized single-bubble box reads blank, sheet OK (accuracy, all platforms)
- Owner's sheet `RBSR018/RBSR0180511.jpg`, template drawn in the Drawer on `EBSR1250001.jpg` with
  Auto-detect: the 1 × 1 "Absent" field got a 36 × 37 px box around a smaller printed bubble. The
  bubble is solidly filled (blue pen), yet Absent exports **blank with status OK and no review reason**,
  at Standard, Sensitive and Very sensitive. Same box at 26 × 26 (same centre) reads `1`. The 2 × 1
  stream field shows the same on `EBSR1250466` (two crossed fills read blank; 26 px reads `PCBPCM`).
- Reproduced by Claude with the plain source engine (`src.generic.runner.GenericRun`, no app), so it
  is the shared reader, not the Mac build. A field with one or two bubbles has no unmarked neighbours
  to compare with; a large box dilutes the fill with white margin below the absolute threshold.
- Recommendation: (1) Auto-detect should fit boxes to the printed bubble; (2) the reader should judge
  a bubble by its darkest core (or the printed ring's inside, as CHG-20261012-01 does) rather than the
  box mean; (3) at least flag "unclear" when a single-bubble box holds a dark core. Until then: draw
  1- and 2-bubble fields tight (the Drawer's size fields), and spot-check absent/stream fields.

### F24. Sheets of a different marker variant can be "aligned" to a wrong frame (accuracy, all platforms)
- 39 of the owner's 543 RBSR scans are a print variant without the four bullseye targets (small dots
  instead). With a Corner-markers template, 30 correctly fail ("no markers"), but **9 are accepted**:
  the straightened image is a strongly warped, enlarged crop (e.g. `RBSR0180166`), and printed text is
  read as answers (343 wrong cells; Test P1/P2 A/A instead of B/B). They only get generic
  multiple/unclear-mark reasons, never an alignment reason. The 9: RBSR0180166, 0174, 0190, 0191, 0900,
  0901, 0903, 0920, 0921. Same values in WebKit and Chromium (engine behaviour).
- Recommendation: reject a marker set whose homography is implausible (scale, shear, area, or the
  marker inlier scores) and report it as an alignment problem. For this customer: a second template
  drawn with **Already aligned** for that variant read all 39 with 1 difference from 1.1 (a pencil mark
  the new app reads correctly).

### F25. Cmd+S right after typing a template description saves the previous text (Drawer)
- The Description field commits after a typing pause; Cmd+S pressed before that saves the old text
  (4 of 4 tries, both engines); the template then shows Unsaved. Recommendation: commit pending field
  edits (blur or flush the debounce) before the save shortcut runs.

### F26. "1 sheets in under a second" in the Process Finished panel
- Singular missing (the recent-results entry already says "1 sheet"). Found by campaigns A and E.

### F33. Results: Undo of a bulk "Set value" also undoes a newer correction to the same cell
- Set F050 = D on two sheets, then correct one sheet's F050 to B (autosaved), then click the bulk
  message's Undo: both sheets become C again, the B correction is lost (the audit shows D→B, then B→C
  by undo). The Guide says "corrections you made on the same sheets afterwards are kept".
- `src/generic/runstore._undo_target` ("set") puts back every column the action set, whatever its
  current value. Fix: keep the value the bulk action wrote in the undo record (`remember_undo` in
  `agent/api.py`) and restore a cell only while it still holds that value. Only reachable within the
  ~7 s the Undo button is shown.

### F34. Results: bulk "Set value…" starts on another column than the one shown in the editor
- After opening a sheet by its file name the editor shows F001, but Set value… preselects Test P1
  (clicking the F001 chip first makes it right). The Guide says it starts on the field shown.

### F35. Results: an invalid answer is dropped without the promised message when moving to the next field
- Typing Z into a single-choice field and clicking Next field discards the draft silently (the saved
  value stays, correct), although the Guide promises a "not saved" message; Enter shows the hint.

### F36. Performance "Maximum: Uses 9 workers" runs 8 on large batches
- `src/generic/runner.plan_parallelism` splits 9 into 4 processes × (9 // 4 = 2) threads = 8; with
  offline handwriting 7 becomes 3 × 2 = 6. The recommended 8 splits exactly (4 × 2). Either give the
  remainder to some processes, or describe the number as an upper limit.

### F27. Evaluate: an unused empty first set zeroes Question Analysis maxima and reliability (all platforms)
- `src/scoring/engine.py` `_plan` (line 540) takes the default set, else the **first** set, as the
  reference for item analysis. A batch keyed in sets AA–DD that still has the initial empty set A gets
  `Max = 0` for every question in Question Analysis (Excel and dashboard) and reliability over only the
  2 bonus items ("unavailable"); deleting the unused A restores Max 4 and 49 items. Student marks,
  totals and ranks are correct. Found by campaign C in both engines; root cause confirmed in the code.
- Recommendation: use as reference the set most sheets were graded with (or the first set that has
  a key), never an empty one. Workaround: delete unused empty sets before grading.

### F28. Evaluate: answers-only key files with several short rows are refused
- `src/scoring/keys.py` `_import_headerless` accepts several rows of answers only when each row
  covers at least half the questions; two rows of four answers for a 50-question batch get "The answer
  key layout was not recognised" (one short row is accepted). Deliberate guard, but the Guide does not
  say so: state the rule in the Guide's import section, or accept short rows when every cell is an option.

### F29. Evaluate: a weight of 0 or less keeps showing although grading uses 1
- The Guide says a weight ≤ 0 goes back to 1, and grading does use 1, but the Weight box keeps showing
  0 (or −2 in WebKit) after Enter and leaving the field. Display only; show the normalized value.

### F30. Drawer: starting a new zone on a selected zone's resize handle resizes that zone
- With a zone selected and another tool chosen (e.g. Image crop), a drag that starts on the selected
  zone's handle resizes it instead of drawing the new zone (both engines). Minor: start the drag
  elsewhere, or deselect first. Recommendation: with a creating tool active, handles should not capture.
- Superseded (owner, 1 November 2026): with any tool a drag on an item or a handle moves or resizes it, because
  items may not overlap (image crops and handwriting boxes excepted); Alt held draws a new box there instead.

### F31. Drawer: "Read code" shows raw Code 39 escapes for Code 39 Extended
- The reference sheet's Read code shows `Q+A-+X` for the Code 39 Extended value `Qa-x`; sample tests
  and processing read `Qa-x` correctly. The preview path does not apply the extended decoding.

### F32. Print: duplicate-barcode warning shows one value for all duplicate groups
- `src/design/print_jobs.py` groups all duplicate warnings under one key (`key="duplicate"`), so two
  groups (004233 twice, 104202 twice) read "value '004233' appears more than once (2 rows)" with rows 2
  and 4. Group by value (key `f"duplicate:{value}"`) or say "duplicate values in rows …". PDFs are correct.

### F2. Mac fingerprint: the "disk" part changes with every macOS update
- **What:** `src/licensing/fingerprint.py` reads `diskutil info /`. On macOS 11+ `/` is the sealed
  system **snapshot**; its "Volume UUID" is the snapshot's and changes with each macOS update.
- **Effect today:** none visible: matching needs 2 of the 3 Mac parts and the platform UUID and
  serial stay. But after any macOS update one part is already spent, so a later single change
  (e.g. a logic-board repair) would make the licence look like another PC.
- **Recommendation:** read `diskutil info /System/Volumes/Data` (the Data volume UUID is stable
  across updates). Because matching tolerates one changed part, switching later is seamless too.

### F3. The licence key is passed to `/usr/bin/security` on its command line
- **What:** `src/licensing/store.protect_key` runs `security add-generic-password … -w <key>`;
  for the few milliseconds it runs, any process of the same user can read the key with `ps`.
- **Keep:** using `/usr/bin/security` is good on a Mac: the Keychain item belongs to that Apple
  tool, so app updates (new signatures) never cause Keychain prompts for the licence.
- **Recommendation:** send the command through standard input instead (`security -i` reading
  `add-generic-password -U -s CRATOR/Licence -a <id> -w <key>`), which keeps that benefit.

### F4. The Mac update message names the old app
- `agent/updater.py` (MacUpdateManager): "…and replace CRATOR.app in Applications." The Mac app is
  now **OMR CRATOR.app**. Suggested: "…and replace OMR CRATOR in Applications."

### F13. Mac wording in the UI, Guide and updater predates the 2.0 Mac app
- The UI's download note ("Apple silicon only, macOS 26 or later. Extract, then open CRATOR.app."),
  the update dialog and message ("replace CRATOR.app in Applications") and five Guide lines name the
  old app and requirement. The 2.0 Mac app is **OMR CRATOR** and needs **macOS 14**.
- The Mac build applies exact corrections to its staged copy only (`macos/release/mac_text_patches.json`,
  10 entries; the build stops if one no longer fits, and accepts text already corrected). Please make
  the same edits in the shared source (the JSON lists file, old and new text); the Windows app's Guide
  then says the same.

### F5. `CRATOR_RESOURCE_ROOT` is still honoured by a packaged Mac app
- `src/runtime_paths.resource_root()` accepts the override when packaged on darwin (it served the
  retired PyInstaller resource copy). The 2.0 Mac app reads its resources from the signed payload and
  never sets it, so the override now only lets an environment variable point a packaged app at
  unverified templates/UI. Recommendation: honour it only when not packaged, as on Windows.

### F6. On macOS the tamper check does not flag extra `.so`/`.dylib` files
- `src/licensing/integrity.py` `CODE_SUFFIXES = {".exe", ".dll", ".pyd"}` decides which unlisted
  files count as injected code. On a Mac the equivalents are `.so` and `.dylib` (and extensionless
  Mach-O). Listed files are fully hashed either way, and the Mac app now also uses the hardened
  runtime (code injection via `DYLD_*` is refused, verified), but an added library would not be
  reported. Recommendation: add `.so` and `.dylib` to `CODE_SUFFIXES`.

## UI defects found by the Mac UI campaigns (corrected in the Mac build; please fix in the shared source)

Found by the Codex campaigns on the built Mac app (WebKit = Safari's engine, and Chromium) and
confirmed by Claude (browser reproduction or the cause in the code). The Mac build corrects them in its
staged copy (`macos/release/mac_text_patches.json`, exact old/new text); the Windows app still has F18,
F19 and F22 (F20 shows in Safari only, F21 is the Mac panel).

### F18. Collapsed sidebar: most of the Expand button cannot be clicked (all browsers)
- In the 64 px sidebar the footer row (status dot, theme button, Expand button) is wider than the
  sidebar; the Expand button spans x = 55–81 px and `.main` covers everything right of 64 px, so a
  click on the chevron's centre does nothing (only its left 9 px work; Tab + Enter works).
- Fix (`web/src/styles/layout.css`): in `.app.collapsed` (and the ≤ 900 px media query) stack that row:
  `.sidebar-footer .row.between, .sidebar-footer .row.between > .row { flex-direction: column; gap: var(--s-2); }`.

### F19. Collapsed sidebar: the seven navigation buttons have no accessible name
- `.nav-label` is `display: none` when collapsed (and ≤ 900 px), which also removes the only name
  of each icon button (screen readers say "button"). Fix: hide the label visually only (the
  `.sr-only` rules) instead of `display: none`. Keeps "Results 3" announced, unlike a fixed aria-label.

### F20. Safari: Tab leaves dialogs and the screenshot lightbox
- Safari's default Tab order visits text fields only (buttons and links need Option-Tab). The
  `Dialog` focus trap in `web/src/ui/index.tsx` and the one in `ImageLightbox.tsx` act only when
  focus is on the first/last focusable element, which Safari never reaches if it is a button: Shift+Tab
  in the activation dialog lands in the background "New Google Gemini API key" field (typing goes
  there), Tab from the last field reaches the page; in the lightbox the first Tab goes to the Guide
  search. Chromium is unaffected. Safari is the default browser on a Mac.
- Fix: on Tab, always move focus within the dialog's own controls (next/previous, wrapping), and let
  only the newest open dialog do it (a small module-level stack), skipping events a lightbox already
  handled (`event.defaultPrevented`). Same change in the lightbox's Tab branch.

### F21. AI key panel on a Mac when the key comes from an environment variable
- With `GEMINI_API_KEY`/`GOOGLE_API_KEY` set, the Mac panel offers **Replace key** with the help
  "Stored in your login Keychain…", but the variable always wins, so a saved key has no effect.
  (Rare on a Mac: apps opened from Finder do not see shell variables; only `launchctl setenv` does.)
- Mac build: the help text says so when `source` is `environment`. Also, `PUT /gemini/settings`
  answers `source: "macos_keychain"` even then; Settings re-reads the real source right after, so this
  is only momentary. Recommendation: answer with `get_gemini_api_key()`'s actual source.

### F22. Evaluate writes the Excel workbook although "Excel results" is unticked (all platforms)
- `agent/api_eval.py` reads `formats = [… for item in body.get("formats") or ["xlsx"]]`: the empty list the
  UI sends when Excel and CSV are unticked counts as "missing", so `<batch>_Results.xlsx` is written
  (or overwritten) anyway, e.g. with only Analysis PDF ticked. The Guide says each file is a choice and
  "the dashboard always appears, even with no file chosen"; `run_evaluation` handles an empty list.
- Fix (in the Mac build): use the list whenever the request has one; default to Excel only when
  `formats` is absent.

## Build and release tooling

### F12. Windows TEST builds compile without `src/licensing/keys.py` (since 12 October)
- **What:** `tools/nuitka/release_build.replace_constants` rewrites only the first line of an
  assignment. Since the production keys were added (`5801643`, 12 Oct), `LICENCE_PUBLIC_KEYS` and
  `RELEASE_PUBLIC_KEYS` span several lines, so a `-Test` build's staged `keys.py` gets an
  `IndentationError`; Nuitka only warns ("Cannot follow import to module 'src.licensing.keys'") and
  leaves the module out, so that TEST app cannot do anything with licences.
- **Not affected:** production builds (they do not rewrite `keys.py`): the published Windows 2.0.0 is fine.
- **Mac:** `macos/release/build_release_mac.py` has an AST-based `replace_constants` (whole statement
  span, re-parsed) and fails the build when Nuitka leaves out any `agent`/`src`/`main`/`macos` module;
  `macos/tests/test_release_build_mac.py` covers it. Recommendation: use the same in the shared builder.

### F7. The committed UI build is older than its source
- `web/dist` (and `docs/`) were built before commit `97cf8b1`, which changed
  `web/src/legal/values.json` (grievance e-mail). A fresh build differs in `index-*.js`,
  `GuidePage-*.js`, `index.html` and `bundle-origins.json`. The Mac build compiles the UI from source
  into its staging folder (it never touches `web/dist`), so the Mac app shows the current e-mail.
  Rebuild and commit `web/dist` + `docs/` on Windows before the next Windows release.

### F14. The Guide content check fails on the shared source
- `node tools/guide/check_content.mjs` reports 2 problems in `web/src/guide/content/14-licence.md`:
  line 18 "### Have a licence key?" and line 118 "## What needs the internet" have no `{#id}` (so they
  cannot be linked or found by section search). Add ids, e.g. `{#licence-have-key}` and
  `{#licence-internet}`. The Mac build checks that its corrected Guide adds no problem beyond these.

### F8. The shared notices tool assumes the Windows layout
- `tools/notices/build_notices.py` `Mapper`: `Lib/site-packages`, `.exe` names, and no symbolic links
  (macOS conda libraries such as `lib/libz.1.dylib` are links). It also crashes when a package's
  `License` metadata is not plain text (`len(Header)`), which the macOS pandas 2.3.3 wheel triggers.
  The Mac adapter `macos/release/notices_mac.py` handles all three without changing the shared tool.
  Recommendation: `str()` the metadata values in the shared tool too.

### F9. OpenCV's PyPI macOS wheel contains GPL-3 FFmpeg
- `opencv-python 4.12.0.88` for macOS links Homebrew FFmpeg configured `--enable-gpl --enable-version3`
  with x264/x265 (libavutil reports "GPL version 3 or later"). Windows is safe because its build leaves
  out `opencv_videoio_ffmpeg*.dll`; keep that rule. The Mac build uses `macos/release/build_opencv.sh`
  (same version, FFmpeg and AVIF off; proven pixel-identical: 2,059 images, 1,023 sheets).

## Tests

### F10. Plain `pytest` on a Mac uses the real Keychain
- On a Mac the shared suite reads the login Keychain (Gemini key) on every agent start, which shows
  macOS permission prompts, and the licence tests write `CRATOR/Licence` items to it (111 in one run).
  `macos/run_tests.sh` loads `macos/tests/mac_guard.py`, which isolates the Keychain, Finder, the
  folder chooser and the browser. Recommendation: add `pytest_plugins = ["macos.tests.mac_guard"]`
  to `tests/conftest.py` (it does nothing on Windows), so a plain `pytest` is safe on a Mac.

### F11. Shared tests that assume Windows
- 12 shared tests assert Windows conventions where the code has a deliberate macOS branch (listed
  with reasons in `macos/tests/mac_guard.py` `WINDOWS_ONLY`; Mac counterparts are in
  `macos/tests/test_mac_updater_counterparts.py`). Recommendation: mark them
  `@pytest.mark.skipif(sys.platform != "win32", …)` in the shared files.
- Two shared tests mock only `os.startfile`; on a Mac the same code calls Finder. The Mac guard
  forwards Finder calls to their mock.
- `tests/test_icr_decision.py` needs scikit-image → SciPy; SciPy 1.15 (last for Python 3.10) cannot
  load on macOS 27 (`__thread_bss`), so the Mac test environment pins SciPy 1.14.1.

## Small things noticed
- **F37 (26 October 2026, Mac 2.1.0).** Since F2 (`bb23d25`), `src/licensing/fingerprint.fingerprint()` on macOS
  reads `diskutil info /System/Volumes/Data` (the disk part) and then `diskutil info /` (the previous disk part, only
  needed for the one-time state migration), one after the other. On the M1 Pro (median of 5): `ioreg` 17 ms, Data
  210 ms, `/` 161 ms, so about 390 ms instead of about 180 ms. It is paid once per agent start (the licence says
  "checking" about 0.1–0.2 s longer; the Mac gates asked once and failed until they waited), once per runner start
  (`main.py` loads the licence before the first sheet), and once per grading worker (`src/scoring/checked_sheets.py`,
  `agent/eval_worker.py`). Never per sheet: reading speed is unchanged. Recommendation (low priority): read `/` only
  when the state does not verify with the current fingerprint (the migration case), or run the two `diskutil` calls
  at the same time.
- **F16.** `agent/run_server.setup_environment` calls `logging.config.dictConfig` without
  `"disable_existing_loggers": False`, so uvicorn's own `uvicorn.error` logger (created at import) is
  disabled: "Started server process", "Shutting down" and uvicorn errors never reach `CRATOR.log`
  (access lines do). Shutdown itself works (the Mac Quit test stops a running batch in 0.22 s).
- **F17.** With `CRATOR_NO_BROWSER=1` the agent logs "UI not found. Agent API available at …" although the UI
  exists (the browser condition and the UI check share one `if`). Only a misleading log line.

## Old knowledge notes now out of date (outside `macos/`)
- `Knowledge/CRATOR/04_Runbooks/macOS Development and Release.md`, `03_Architecture/Release Build.md`
  ("Keep Mac's PyInstaller .app build"), the Mac rows of `01_Current/Platform Parity Matrix.md` and
  the root `mac_updates.md` describe the PyInstaller build. The current truth is `macos/PACKAGING.md`
  and `macos/Mac_Progress.md`; please fold them into the vault on Windows.
