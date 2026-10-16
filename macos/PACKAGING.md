# Building, signing and publishing OMR CRATOR for macOS

This is the complete procedure for the Mac release (Apple silicon). Everything it uses lives in
`macos/`. The Windows release procedure is `build/nuitka/README.md`; the two are deliberately
parallel, and this file names the differences.

## 1. What gets built

```
OMR CRATOR.app/
  Contents/
    Info.plist                      name "OMR CRATOR", id org.crator.omr, version, minimum macOS
    MacOS/
      OMR CRATOR                    native launcher (macos/release/launcher/OMRCrator.m)
      payload/                      the compiled program: everything the tamper check covers
        CRATOR                      the local agent (serves the UI on 127.0.0.1:5757)
        CRATORRunner                reads batches (the same compiled program, dispatched by name)
        *.so, *.dylib, numpy/, cv2/ …   Python runtime and libraries (Nuitka standalone)
        CRATOR_Files/
          ui/  templates/  legal/  licensing/schema/
          src/generic/models/*.onnx.enc        the six AI models, AES-256-GCM encrypted per build
          access/runtime/  access/crator-access-export.jar   Java + Jackcess for .accdb export
          integrity.json(.sig)      the signed inventory of every payload file (tamper check)
    Resources/CRATOR.icns
```

- **Launcher.** A small Cocoa program is the bundle's main executable: Dock icon and menu, a Dock
  click reopens the browser, Quit (⌘Q, Dock, logout) sends SIGTERM to the agent, which stops every
  batch and its worker processes. It holds no licence logic. It exists separately because macOS
  writes the app's signature into the main executable last; the signed inventory must list final bytes.
- **Payload.** Nuitka 4.2.2 compiles CRATOR's own code (agent, src, main, macos) to machine code,
  exactly as on Windows (multidist: `CRATOR.py` and `CRATORRunner.py` wrappers; on macOS the wrapper
  names must equal the executable names, case included). Licensing is enforced in every build.
- **Data locations at run time** (shared code, `src/runtime_paths.py`, `src/generic/library.py`):
  `~/Library/Application Support/CRATOR/UserData` (licence, templates, work, usage, update state),
  `~/Library/Logs/CRATOR`, `~/Library/Caches/org.crator.omr` (Matplotlib font cache, HTTPS store),
  the login Keychain (`CRATOR/Licence` via `/usr/bin/security`; `CRATOR/GeminiAPIKey` via
  Security.framework). Nothing is ever written inside the app.

## 2. One-time setup on a Mac

```bash
xcode-select --install                 # clang (once)
brew install maven node ccache         # Access helper, UI build, fast rebuilds
macos/release/make_build_env.sh        # creates crator_mac and crator_mac_test (conda-forge Python 3.10.22)
```

- `crator_mac` (release builds): exactly `macos/release/requirements-mac-build.txt` — the same
  runtime versions as Windows' `build/nuitka/requirements-build.txt`, plus Nuitka. No test package
  can ever reach a release.
- `crator_mac_test` (tests, gates, browser checks): the same pins plus `requirements-mac-test.txt`.
- **OpenCV is built here** (`macos/release/build_opencv.sh`, ~20 minutes, cached): the PyPI macOS
  wheel of opencv-python 4.12.0.88 links an FFmpeg built `--enable-gpl --enable-version3` with
  x264/x265, which a closed-source paid app must not ship (Windows leaves FFmpeg out the same way).
  The Mac build is the official source package (SHA-256 checked) with only `WITH_FFMPEG=OFF` and
  `WITH_AVIF=OFF`; every image codec is OpenCV's own bundled one, as in the official wheel.
  Verified: 2,059 images decode bit-identically in all 7 read modes, encoders byte-identical, and
  1,023 sheets (20 sample sets incl. the owner's 990) give identical reading results.
- **Java** for Access export: the builder downloads Eclipse Temurin JDK 17.0.20.1+1 (SHA-256 pinned
  in `build_release_mac.py`), builds the Jackcess helper with Maven and `jlink`s a small runtime.
  Temurin targets macOS 11, so Java does not raise the app's minimum macOS.

## 3. Build

```bash
# TEST build (TEST keys, loopback licence server and feed): NEVER publish. For gates and trials.
macos/release/build.sh --mode test --entitlement paid

# Production, step 1 (anyone; ~15 minutes unattended): compile and stop before the release key.
macos/release/build.sh --mode production --entitlement paid --unsigned
```

Each build writes `macos/dist/<version>-<build id>/` with the app, timings, the compile command,
the Nuitka compilation report, notice mapping, the staged-source list, the Java runtime record and
(after signing) the ZIPs and feed. `macos/dist/OMR CRATOR.app` and the two ZIP names show the newest
**signed production** build; a TEST build stays only in its own folder, so it can never be mistaken for
the release.

Build steps (each timed in `build-timings.json`): 01 clean staging (outside the checkout:
`~/Library/Caches/CRATOR-nuitka`, which holds the staged model key and is never shipped) → 02 UI
(`npm ci`, `tsc -b`, `vite build` into staging; the committed `web/dist` is never touched) → 03 stage
sources and resources (TEST: TEST keys and loopback endpoints) → 04 build metadata (licensing
enforce, channel, build id, release date, entitlement) → 05 encrypt the six models (key injected in
process, never in arguments or logs) → 06 Nuitka (niced) → 07 Java → 08 assemble the app, payload
checks (no plain models, no `.py`, no Gemini file, no GPL video libraries, no test packages, six
encrypted models), minimum macOS from every Mach-O file → 08b notices and compiled-code gates →
08c Apple-sign every payload file, then build the signed inventory → 09 sign the inventory with the
release key, sign launcher and bundle, verify (`codesign --verify --deep --strict` and the tamper
check) → 10 optional notarization → 11 ZIP with `ditto` (keeps the signatures of data files),
extract it again and verify byte-identity, signature and tamper check, then write the feed.

**Production release date.** If the version is already published (by Windows), the build takes
that release's date from the signed public feed, because paid-update coverage is checked against
it. `--release-date` must then match.

## 4. Sign and package (the owner, step 2)

Copy the passphrase-protected release key `rel-2026a.pem` from the Windows PC
(`Documents\CRATOR-secrets\release-keys\`) to the Mac, e.g. `~/Documents/CRATOR-secrets/release-keys/`.
The key file is encrypted; the passphrase never leaves your head.

```bash
macos/release/sign_release.sh "macos/dist/<build>/pending-signature.json"
# or with an explicit key path:
macos/release/sign_release.sh "macos/dist/<build>/pending-signature.json" /path/to/rel-2026a.pem
```

It asks for the passphrase once (hidden, three tries), signs the inventory, verifies the whole
payload, Apple-signs, ZIPs, re-verifies the extracted copy and writes, in the build folder:

- `CRATOR-<version>-mac-arm64.zip` (+ `.sha256`) and the identical alias `CRATOR-macOS-arm64.zip`;
- `feed/release.json` and `feed/release.json.sig`: when Windows already published the version, this
  is the **published feed with the Mac asset added** (every Windows field unchanged), re-signed;
- `UPLOAD-STEPS.txt`.

Every signature is checked against the public key built into CRATOR before it is written, so a wrong
key cannot produce a release installed apps would refuse.

## 5. Publish (GitHub `SiddiumCore/CRATOR-releases`)

For a version Windows has already published (e.g. v2.0.0):

1. Open the release `v<version>` → Edit.
2. Upload `CRATOR-<version>-mac-arm64.zip`, `CRATOR-macOS-arm64.zip` and the `.sha256` file.
3. Replace `release.json` and `release.json.sig` with the two files from `feed/` (delete the old
   two first; GitHub keeps names unique).
4. Check: `curl -sL https://github.com/SiddiumCore/CRATOR-releases/releases/download/v<version>/release.json`
   lists both `win-x64` and `mac-arm64`; download the Mac ZIP and compare its SHA-256.
5. Website: add the Mac download link
   `https://github.com/SiddiumCore/CRATOR-releases/releases/download/v<version>/CRATOR-<version>-mac-arm64.zip`
   (or the stable `…/releases/latest/download/CRATOR-macOS-arm64.zip`) with its SHA-256 and the note
   "Apple silicon (M1 or newer), macOS 14 Sonoma or newer", plus the first-open instructions below.

Installed Windows copies are unaffected: the feed's version, date, minimum version, entitlement and
Windows asset are byte-for-byte the published values; only the signature and the added Mac entry change.

**Immutable releases.** Adding the Mac files changes an existing release, which GitHub allows only
while that release is not immutable. On 15 October 2026 the API reported `"immutable": false` for
v2.0.0 (assets: the Windows installer, its `.sha256`, `CRATOR-2.0.0-win-x64.zip`, `CRATOR.zip`,
`release.json`, `release.json.sig`). The shared release steps recommend turning immutability on:
upload the Mac files to v2.0.0 first. From the next version on, publish both platforms in the same
release before it is made immutable.

## 6. First open on a customer's Mac (until Developer ID signing)

The app is ad-hoc signed, so macOS 15+ refuses the first open with "Apple could not verify…".
Tell users (website and README):

1. Double-click the downloaded ZIP; drag **OMR CRATOR** to **Applications**.
2. Open it once: macOS shows the warning → **Done**.
3. **System Settings → Privacy & Security** → scroll to "OMR CRATOR was blocked" → **Open Anyway** →
   confirm with Touch ID or password. From then on it opens normally.

## 7. Developer ID and notarization (when you have an Apple Developer account)

```bash
# once: store notary credentials in the Keychain
xcrun notarytool store-credentials CRATOR-notary --apple-id <id> --team-id <TEAMID>
# step 1: the identity is chosen when the payload is Apple-signed, i.e. at build time
CRATOR_CODESIGN_IDENTITY="Developer ID Application: Eleway (TEAMID)" \
  macos/release/build.sh --mode production --entitlement paid --unsigned
# step 2: release-key signature, then notarize and staple (key path may be omitted for the default)
CRATOR_NOTARY_PROFILE=CRATOR-notary \
  macos/release/sign_release.sh "macos/dist/<build>/pending-signature.json" ~/Documents/CRATOR-secrets/release-keys/rel-2026a.pem --notarize
```

The builder then signs with the hardened runtime and `macos/release/entitlements-*.plist` (Java gets
JIT entitlements; CRATOR needs none). Signing refuses a different identity than the build used, and
refuses `--notarize` for an ad-hoc build. This path is prepared but has **not** been run: no Developer
ID exists yet. Before the first notarized release, run the full gates on the notarized build.

## 8. Gates before any publication

```bash
macos/run_tests.sh                                   # shared + Mac suites, Keychain-isolated
macos/release/gates/test_licence_server.sh start    # local TEST licence server (TEST builds)
macos/release/gates/run_gates.sh --app "macos/dist/<test build>/OMR CRATOR.app" --mode all \
  --owner-scans /path/to/sheet-folders
macos/release/gates/test_licence_server.sh stop
```

Results go to `<build>/gates/`. The `ui` gate opens the built app in Playwright's WebKit (Safari's
engine) and Chromium and checks the Mac build's UI corrections (FINDINGS F18–F22); the browsers are
installed by `make_build_env.sh`. See `Mac_Progress.md` for the current evidence and `README.md` for
what every folder and file in `macos/` is.
