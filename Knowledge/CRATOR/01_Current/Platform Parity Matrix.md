---
type: status
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-04
tags: [crator, status/parity]
---

# Platform parity matrix

“Local Mac verified” means exercised on the Apple-silicon development Mac. It
does not imply Developer-ID signing, notarization, clean-Mac installation, or
publication.

| Feature | Windows | macOS | Status/evidence |
| --- | --- | --- | --- |
| Local UI/API | React + FastAPI on `127.0.0.1:5757` | Same | Shared contract |
| OMR workers | `CRATORRunner.exe` | Same `.app` re-entry with `--crator-worker` | Local Mac verified at one and four workers with identical two-sheet output |
| OMR/Gemini concurrency | Independent equal-priority processes | Independent process groups | Local scheduling/isolation verified; successful live Gemini blocked by invalid credential |
| Standalone Gemini | Checkpoint/resume | Same | Local resume and partial-failure final CSV/Access verified; successful provider response still open |
| Credentials | Root/package config; fresh ZIP carries owner config; updates preserve installed file | Environment, then login Keychain; blank seed and no JSON fallback | CRUD passed; cross-ad-hoc replacement retained the item but waited for authorization, so stable-signature continuity remains a release gate |
| Access output | ACE/Windows implementation | Bundled Java 17 + Jackcess | Local Mac CSV/Access round trips verified for one/four-worker runs and partial Gemini failure |
| JPG compression | Bounded worker pool, atomic publication | Same plus metadata filtering | Local Mac completion and cancellation verified |
| File matching | Shared matching rules | Finder metadata ignored narrowly | Local Mac nested folders and real-image metadata decoys verified |
| Templates | Packaged templates | Writable seeded Application Support copy | Local Mac edit/relaunch persistence verified |
| Templates "Open folder" (Templates and Settings screens) | `POST /api/templates/open-user-folder` opens the user templates folder (`%APPDATA%\CRATOR\templates`) | Same route, Finder (`~/Library/Application Support/CRATOR/UserData/templates`) | Shared route, Mac check pending. The legacy Mac-only `POST /templates/open_folder` (seeded writable `templates/`, 404 on Windows; Finder action and Windows guard verified for v1.1.2) still exists but the UI no longer calls it |
| Matplotlib | Lazy import for diagnostics | Lazy import plus persistent user cache; diagnostic display forces one OMR worker | Normal packaged runs created no cache; level-6 cache creation/reuse and zero processing errors verified |
| Stop/Quit | Child/finalizer cancellation | Process-group termination | Local Mac OMR/JPG cancellation, shutdown, child cleanup, and port release verified |
| UI downloads | Direct `CRATOR.zip` | Direct `CRATOR-macOS-arm64.zip`, clearly labeled Apple Silicon/macOS requirement | Source/bundle labels and URLs plus both live HTTP 200 responses verified; offline-card visual not repeated and newest Pages build not uploaded |
| Diagnostic logs | On-demand labeled tail, maximum 20 lines | Same shared behavior | Browser verified no collapsed requests, one request per Show/Refresh, and no live follow |
| Updater | Automatic verified staged replacement and rollback | Verified/assisted download, then manual `.app` replacement | Current/busy/failure paths and download logic verified; real newer-version signed-app replacement is still open |
| Signing | Present release may be unsigned | Local candidate is ad-hoc signed, not notarized/stapled, and rejected by `spctl` | Public Mac distribution gate remains open |
| Generic platform (library, drawer, designer/print, evaluation, review, calibration, Guide) | Implemented and tested in source (3 Oct 2026; review rounds 2–3 on 4 Oct) | Shared code; Mac bundle work queued | `mac_updates.md` CHG-20261003-01…08, CHG-20261004-01/02 pending a real Mac |
| Hybrid process × thread runner | Spawn pool, `freeze_support` in `main.py` | Frozen worker path must call `freeze_support` first | CHG-20261003-02 pending |
| Offline ICR / handwriting | cv2.dnn CNNs in workers; onnxruntime PP-OCR reader pool in the handwriting process | Same; onnxruntime arm64 wheel + spec collection needed | CHG-20261003-07 pending |
| Agent-side grading process | Spawned `eval_worker` | Launcher agent path must call `freeze_support` | Noted in CHG-20261003-02 |
| Editor and Guide keyboard | Ctrl, Alt, F1 | Cmd counts as Ctrl (`metaKey`), Option as Alt (align keys use `event.code`); F1 needs Fn on a Mac keyboard unless F-keys are standard; the sidebar Guide entry always works | CHG-20261004-01/02 pending |
| Results "Stop reading" (post-run handwriting) | Job cancel stops the worker tree (`taskkill /T /F`) | `killpg(SIGTERM)` on the worker's session group (`start_new_session`); no SIGKILL follow-up because `terminate_tree` does not wait | CHG-20261004-02 / CHG-20261003-07 pending (`pgrep -fl CRATOR` after Stop) |
| Gemini key location in Settings | `GET /gemini/settings` returns `configPath` (the `gemini_config.json` it reads); Settings shows it, never the key | `configPath` is `null`; Settings offers Keychain add/replace/remove | Source verified; Mac UI check in CHG-20261004-02 |
| Evaluate "Open" files/folder (`POST /api/eval/open`) | `os.startfile` | Finder via `macos.platform.open_path` | Shared route; Mac check pending (CHG-20261004-02) |
| Folder pickers (Process, Tools, test samples, Print PDF folder, Evaluate output folder) | `POST /api/pick/folder` → STA PowerShell Common Item Dialog in a child process | Same route → `osascript` folder chooser in a child process (`macos.platform.pick_folder`) | Shared; the generic-UI pickers, including the Evaluate output folder, are not yet exercised on a Mac (CHG-20261004-02) |

Related: [[Knowledge/CRATOR/03_Architecture/Platform Integration|Platform Integration]], [[Knowledge/CRATOR/03_Architecture/Updater Architecture|Updater Architecture]], and [[mac_updates]].
