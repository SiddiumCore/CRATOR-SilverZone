---
type: challenge
status: resolved-for-2.0.0
platforms: [macos, shared]
last_verified: 2026-10-16
tags: [crator, challenge/macos]
---

# macOS portability challenges

Problems met while building and testing the 2.0 Mac app (October 2026), each with its cause, fix and the
rule that keeps it fixed. Evidence: [[macos/Mac_Progress|Mac Progress]]; shared-code items in
`macos/FINDINGS.md`. Design: [[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]].

## Every Mac licence request was refused (blocker, F15)

- **Symptom:** activation, demo start, renewal and offline requests from a Mac failed with "That request
  could not be read".
- **Cause:** `src/licensing/client.os_info()` sent `platform.version()`, which on macOS is Darwin's ~100-character
  kernel banner; the server accepts at most 40.
- **Fix:** on macOS send the macOS version and build (`sw_vers`); Windows unchanged. Applied in the Mac build
  as a staged-copy correction until the shared source adopts it.
- **Test:** `macos/tests/test_release_build_mac.py` (limits), licensing and keychain gates against the TEST server.
- **Do not regress:** any field the app sends must fit the server's limits on every platform.

## GPL-3 FFmpeg inside the PyPI OpenCV wheel (F9)

- Cause, fix and proof: [[Knowledge/CRATOR/05_Decisions/ADR-033 - OpenCV Without FFmpeg on macOS|ADR-033]].
- **Do not regress:** never install `opencv-python` from PyPI into the Mac environments; the payload check
  refuses GPL video libraries.

## Codesign and the payload layout

- **Nuitka multidist dispatch is case-sensitive on macOS:** the wrappers must be named `CRATOR.py` and
  `CRATORRunner.py` exactly.
- **Folders with dots** inside `Contents/MacOS` are treated as nested bundles by `codesign`: the notice
  folders use dot-free names.
- **Read-only files** cannot be signed: permissions are normalised (755/644) before signing.
- **Data files carry their Apple signature in extended attributes:** `shutil.copytree` drops them (the
  signing dry run failed on `pytz/zoneinfo/Indian/Chagos`); copy apps with `ditto`.
- **Do not regress:** `check_payload` and the static gate (codesign `--deep --strict`, 0 external dependencies).

## Hardened runtime with an ad-hoc signature

- Without it, `DYLD_INSERT_LIBRARIES` injected code into CRATOR. With the hardened runtime (and
  `disable-library-validation` only for ad-hoc builds) the injection is refused; the hardening gate tries it.

## Tests touched the owner's Keychain, Finder and screen

- **Symptom:** plain `pytest` on the Mac showed repeated Keychain prompts for `CRATOR/GeminiAPIKey` and
  wrote 111 `CRATOR/Licence` items; UI test agents opened a native folder chooser on the owner's screen.
- **Cause:** the shared suite uses the real platform services on darwin; Results → "Open a CRATOR results
  folder" (`/api/runs/open`) opens the chooser server-side.
- **Fix:** `macos/run_tests.sh` loads `macos/tests/mac_guard.py` (test Keychain folder, fake `security`,
  no Finder/chooser/browser); gate instances get a Keychain stand-in and `GEMINI_API_KEY=TEST-not-a-key`;
  UI agents intercept every picker/open route.
- **Do not regress:** always test through `macos/run_tests.sh`; count the login Keychain's CRATOR items
  before and after (the script warns).

## Safari's Tab order leaves dialogs (F20)

- Safari tabs only between text fields by default. Focus traps that act at the first/last focusable element
  (often a button) never trigger, so Tab reached background fields. The Mac build moves focus itself within
  the newest dialog and the lightbox; the `ui` gate checks it in WebKit and Chromium.
- **Follow-up (17 October):** that correction moved focus to fields of a *closed* `<details>`, which report a layout
  box but cannot take focus, so Tab stood still (first-run dialog after E-mail; Open-source licences), in Chromium and
  WebKit. It shipped in the first published Mac file. Fixed in the shared source (`71f0b5d`, then `179a4d8`: Tab tries
  the next control when one refuses focus); the Mac files were replaced. **Do not regress:** the `ui` gate walks Tab
  through every dialog with closed sections and opens them with Enter.

## Shared-code text replacement broke a TEST build (F12)

- A line-based constant replacement cut multi-line `*_PUBLIC_KEYS` assignments; Nuitka only warned and left
  `src.licensing.keys` out. The Mac builder replaces whole statements via the AST and fails when any own
  module is missing from the Nuitka log.

## Environment pitfalls

- SciPy 1.15 wheels do not load on macOS 27 (`__thread_bss`): the test environment pins SciPy 1.14.1.
- The macOS pandas wheel's `License` metadata is an email `Header`: the Mac notices adapter converts it (F8).
- Conda libraries are symbolic links: the notices mapping resolves them.

## Still true from the 1.1 port

- Frozen multiprocessing: `freeze_support()` before dispatch; workers are the same compiled program.
- Quit/Stop must end every worker: the launcher's SIGTERM reaches the agent, which stops all runner processes
  (lifecycle gate: 5 processes gone in 0.22 s).
- Access without Microsoft ACE: bundled Java 17 (jlinked Temurin) + Jackcess.
- Finder debris (`.DS_Store`, AppleDouble, `__MACOSX`) is ignored narrowly.
- Nothing is written inside the signed app: user data in `~/Library/Application Support/CRATOR/UserData`.
