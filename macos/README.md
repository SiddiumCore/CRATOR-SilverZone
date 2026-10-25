# OMR CRATOR for macOS

Everything Mac-specific for CRATOR lives in this folder: the Mac code the app runs, the release
build, the tests and gates, and the documentation. The app itself is the shared CRATOR source
(`agent/`, `src/`, `main.py`, `web/`, `templates/`, `legal/`), compiled and packaged for Apple silicon.

The Mac and the Windows PC work in the same git repository, `OMR_launch` (private GitHub `SiddiumCore/OMR`, branch
`launch`): pull before work, push after. Windows work reaches the Mac with `git pull`, then a rebuild (section
"Updating"); Mac work reaches Windows the same way. Never copy folders between the computers.

| Read this | For |
| --- | --- |
| this file | what is where, everyday commands, where the app keeps its data |
| [`PACKAGING.md`](PACKAGING.md) | building, signing, notarizing and publishing the Mac release |
| [`Mac_Progress.md`](Mac_Progress.md) | the verified evidence of the current Mac build (tests, gates, speed, hashes) |
| [`PARITY.md`](PARITY.md) | every Windows change since the last Mac release and its Mac status |
| [`FINDINGS.md`](FINDINGS.md) | issues found on the Mac that live in shared code (for the Windows side to decide) |
| [`WINDOWS_HANDOFF.md`](WINDOWS_HANDOFF.md) | what the Windows side should do with this folder and the findings |
| [`CHANGELOG.md`](CHANGELOG.md) | what changed in the Mac app and tooling, newest first |

## The app

- Every build has its own folder `macos/dist/<version>-<build id>/` with the app, ZIPs and all evidence.
- The real app: `macos/dist/OMR CRATOR.app`, with the release ZIPs `macos/dist/CRATOR-<version>-mac-arm64.zip`
  and the identical `CRATOR-macOS-arm64.zip` (the stable name the website and updater use). They appear
  there only when a production build is **signed** (`sign_release.sh`); TEST builds never go there.
- Requirements: Apple silicon (M1 or newer), **macOS 14 Sonoma or newer**. About 710 MB on disk (a 269 MB download for 2.1.0), as Finder counts.
- Opening it: double-click. A Dock icon appears and the browser opens CRATOR at
  `http://127.0.0.1:5757`. Click the Dock icon (or ⌘O) to reopen the browser window. Quit with ⌘Q,
  the Dock menu, or CRATOR's own Quit: running batches are stopped cleanly.
- A **TEST build** (`--mode test`) uses TEST keys and a local licence server; it shows
  `TEST BUILD: NEVER PUBLISH` in its payload and must never be uploaded.

### Where the app keeps its data (nothing is ever written inside the app)

| What | Where |
| --- | --- |
| Licence, your templates, run work folders, usage, update settings | `~/Library/Application Support/CRATOR/UserData` |
| Logs | `~/Library/Logs/CRATOR` (Dock menu → Show Logs Folder) |
| Caches (fonts, HTTPS certificate store) | `~/Library/Caches/org.crator.omr` |
| Licence key | login Keychain, item `CRATOR/Licence` |
| AI handwriting key (optional) | login Keychain, item `CRATOR/GeminiAPIKey` (Settings → AI handwriting) |
| Results | wherever you choose (default `~/Downloads/CRATOR Results/…`) |

Updates on a Mac are assisted: CRATOR downloads the verified new ZIP into Downloads and opens it;
quit CRATOR and replace the app in Applications. Licence, templates and settings stay.

### If something does not work (users)

| What happens | What to do |
| --- | --- |
| "Apple could not verify OMR CRATOR…" on first open | Done → System Settings → Privacy & Security → "OMR CRATOR was blocked" → **Open Anyway** (once). |
| The browser shows the **old** CRATOR 1.1 screens | The old `CRATOR.app` is still running and answers on the same address. Quit it (its Dock icon or Activity Monitor), then open OMR CRATOR again. |
| "OMR CRATOR stopped… another app is using port 5757" | Quit the other program, or restart the Mac, then open OMR CRATOR. |
| macOS asks whether OMR CRATOR may access Downloads / Documents / Desktop / a USB disk | Allow: it reads the scans and saves results in the folders you chose. Change later in System Settings → Privacy & Security → Files and Folders. |
| "OMR CRATOR wants to use … CRATOR/GeminiAPIKey in your keychain" | Only if an AI key was saved by an older CRATOR: choose **Always Allow** (or remove and re-add the key in Settings). |
| Licence says "damaged program files" (read-only) | The app was changed after download. Download it again and replace the app in Applications. |

## Everyday commands (from the repository root)

```bash
macos/release/make_build_env.sh            # once, or after a requirements change: the two conda envs
macos/run_tests.sh                         # all tests (shared + Mac), never touching your real Keychain
macos/run_source.command                   # run CRATOR from source (development)
macos/release/build.sh --mode test --entitlement paid                     # TEST app
macos/release/build.sh --mode production --entitlement paid --unsigned    # release, step 1
macos/release/sign_release.sh macos/dist/<build>/pending-signature.json   # release, step 2 (owner)
macos/release/gates/test_licence_server.sh start                           # for the gates
macos/release/gates/run_gates.sh --app "macos/dist/<build>/OMR CRATOR.app" --mode all
```

## What is in this folder

| Path | What it is |
| --- | --- |
| `launcher.py` | Mac entry points: compiled agent/runner start-up (Matplotlib cache, HTTPS certificate store = bundled list + macOS system roots, logs) and source runs |
| `platform.py` | Finder open, the native folder chooser, Keychain via Security.framework (test-folder stand-in for source tests only) |
| `self_test.py` | `CRATOR --mac-self-test [--network] [--keychain]`: what the shared self-test cannot see on a Mac |
| `access_export/` | `.accdb` export with Java + Jackcess (Java source in `java/`, `build_helper.sh` for development) |
| `release/build_release_mac.py` (`build.sh`) | the release builder (Nuitka, Java, notices, Apple signing, signed inventory, ZIP, feed) |
| `release/launcher/OMRCrator.m` | the native launcher (Dock, menu, Quit) |
| `release/sign_release.sh`, `owner_signing.py`, `feed.py` | the owner's signing step and the release feed |
| `release/mac_text_patches.json` | exact text corrections for the Mac build's staged copy of the shared source, while Windows has not adopted a fix (empty since 17 October 2026) |
| `release/share_build.sh` | shares a finished build with the other computer as a pre-release of the private repository (builds are never committed) |
| `release/build_opencv.sh` | OpenCV 4.12.0.88 without the GPL FFmpeg of the PyPI macOS wheel |
| `release/notices_mac.py`, `legal_third_party/`, `notice_sources_mac.json`, `notice_upstream/` | open-source notices of the Mac payload (reviewed bundle shipped in the app) |
| `release/make_build_env.sh`, `requirements-mac-*.txt` | the pinned build and test environments |
| `release/entitlements-*.plist` | hardened-runtime entitlements for future Developer ID builds |
| `release/check_opencv_equivalence.py` | proves a rebuilt OpenCV reads pixel-identically |
| `release/gates/` | release gates (`mac_gates.py`, `run_gates.sh`), the local TEST licence server, the signing dry run (`dry_run_signing.py`) and isolated TEST app instances for UI testing (`serve_instances.py`) |
| `tests/` | Mac tests; `mac_guard.py` keeps every test away from the real Keychain, Finder and browser |
| `run_tests.sh`, `run_source.command` | test runner, source launcher |
| `legacy_pyinstaller/` | the retired 1.1.x PyInstaller build (kept until you delete it) |
| `dist/` | build outputs (ignored by git) |

## Updating the Mac app after Windows changes

1. `git pull` on `launch` (the Windows side pushes the shared source there).
2. Read the newest items of the root `mac_updates.md` and `PARITY.md`: anything marked as affecting
   Mac files must be applied here.
3. `macos/release/make_build_env.sh` (only if `requirements*.txt` changed), then `macos/run_tests.sh`.
4. Build a TEST app, start the TEST licence server, run all gates; fix anything red.
5. Build production `--unsigned`, sign with `sign_release.sh`, publish as in `PACKAGING.md`.
6. Record the evidence in `Mac_Progress.md` and the change in `CHANGELOG.md`.

If a new runtime package or native library appears, the build stops at the notices gate: run the
build once with `--refresh-notices`, review the changed notices in `release/legal_third_party`
(licences must allow a closed-source paid app), then build again.
