# CRATOR macOS port progress

Last Mac verification: **17 September 2026**  
Shared application version: **`1.1.1` (unchanged)**  
Verified build host/target: Apple silicon (`arm64`), macOS 26.0+

> This record describes the locally rebuilt candidate in `macos/dist`. It is
> not a published release. No GitHub Release was created or modified, and the
> public stable Mac download still serves the previously verified build.
> This local Mac verification was handed back for owner review on 17 September
> 2026. It has not yet been explicitly accepted, and `mac_updates.md` must retain
> that pending state. Review does not authorize an `APP_VERSION` change or a
> release upload/publication.

## Gate result

The canonical shared source, React UI, Mac launcher, bundled Java/Jackcess
exporter, and local ad-hoc candidate passed the current-product source gate and
the local packaged feature gate. The candidate is suitable for continued local
testing, but it is **not yet an externally distributable dual-platform release**:

- the app is ad-hoc signed, rejected by Gatekeeper assessment, not notarized,
  and has no stapled ticket;
- replacing the old ad-hoc build with the newly ad-hoc-signed build caused
  access to the existing Keychain item to wait for macOS authorization;
- the available Gemini key is invalid, so a successful live Gemini response
  could not be reverified in this build; and
- production `latest` is still version 1.1.1, so a real newer-version assisted
  updater download could not be run without publishing or temporarily using a
  separate test channel.

Do not upload or publish this candidate without the owner's instruction. A
public candidate should be Developer-ID signed with a stable identity, hardened,
notarized, stapled, and retested on a clean Mac before release.

## Preserved known-good build

Before building, the complete previous `macos/dist` was moved out of the
working tree and retained at:

`/Users/siddharth/Documents/OMR_CRATOR_26_08_2026/CRATOR_macOS_known_good_20260916`

Preserved evidence:

- `CRATOR.app`: 309,731,822 regular-file bytes; payload-tree SHA-256
  `d1e862189a13ef54382d269e4e4a49411caa355027cf636222dc633c73071ee1`.
- `CRATOR-macOS-1.1.1-arm64.zip`: 154,014,629 bytes; SHA-256
  `0bc0dc8d1163d92b6d4a160b45faebf90cce36d0c460b37e03c9d2e02e2eefc4`.
- `CRATOR-macOS-arm64.zip`: 154,014,629 bytes; the same SHA-256 as the
  versioned archive.
- The preserved app passed strict deep code-signature verification before the
  new build began.

The retained Windows `dist/CRATOR.zip` was not rebuilt or changed during this
Mac gate: 212,315,602 bytes, SHA-256
`246ec7dab13cfe5e8ed970fbf74321bf5522d67e2bb0df12757968f654650fa2`.

## Architecture and platform behavior

The Mac app keeps the shared product architecture: a FastAPI agent bound to
`127.0.0.1:5757`, the compiled React UI, and independent child processes for
OMR and Gemini work. Frozen workers re-enter the same executable with
`--crator-worker`; `multiprocessing.freeze_support()` runs before dispatch.
macOS worker processes use independent process groups so Stop, Quit, SIGTERM,
and shutdown can terminate descendants as a unit.

macOS-specific implementation remains under `macos/`:

- `launcher.py` seeds UI/templates into writable Application Support and sets
  the persistent Matplotlib cache;
- `platform.py` provides Finder operations and native Security.framework
  Keychain access;
- `access_export/` supplies bundled Java/Jackcess `.accdb` creation and
  verification;
- `CRATOR-macOS.spec`, `build_app.sh`, and `verify_bundle.sh` package and gate
  the `.app` and ZIPs; and
- `smoke_candidate.py` exercises an already-built app with an isolated `HOME`.

Platform-specific contracts verified in source and package:

- macOS Gemini credentials resolve only from `GEMINI_API_KEY` /
  `GOOGLE_API_KEY` or the login Keychain. The Mac does not fall through to the
  Windows/root `gemini_config.json`.
- The bundled Mac seed is exactly `{"gemini_api_key": ""}`. Both pre-build and
  post-build gates now reject any other schema. A byte scan using the configured
  Windows development credential found zero occurrences in the app and both
  new ZIPs.
- Templates and UI live in
  `~/Library/Application Support/CRATOR/resources/`; user-edited templates are
  preserved while untouched vendor templates can refresh.
- **Open Templates Folder** is exposed only on macOS and reveals that writable
  templates directory in Finder.
- Access output uses the bundled Java 17 runtime and shaded Jackcess helper;
  Microsoft Access/ACE is not required on macOS.
- OMR, standalone Gemini, JPG, preview, and file-match scans filter known Finder
  metadata while retaining legitimate dot-prefixed user content.
- Normal imports and OMR runs do not import `matplotlib.pyplot`; interactive
  diagnostics load it only when needed.
- Diagnostic display levels 2-6 use one OMR worker, avoiding unsafe concurrent
  macOS OpenCV window operations. Normal level-0/1 processing retains the
  requested worker count.

## Development environment and source gate

`./macos/setup.sh` completed twice against the named Conda environment `omr` at
`/opt/miniconda3/envs/omr`. The verified environment was Python 3.11.16
`arm64`, OpenSSL 3.5.8 with 121 trusted CA certificates, PyInstaller 6.22.3,
Homebrew OpenJDK 17.0.20.1 for the app runtime, and Maven 3.9.16. `pip check`
reported **No broken requirements found**.

Latest source-test evidence:

```bash
python -m pytest -o addopts='' -q tests src/tests macos/tests \
  --ignore=src/tests/test_all_samples.py \
  --deselect=src/tests/test_edge_cases.py::test_different_bubble_dimensions
python -m pytest -o addopts='' -q tests src/tests macos/tests --tb=no
```

- Focused current-product gate: **131 passed, 1 deselected, 1 warning in
  6.09s**.
- Broad `tests src/tests macos/tests` gate: **15 failed, 131 passed, 1 warning
  in 12.39s**. The 15 expected historical failures are the 14 obsolete
  `src/tests/test_all_samples.py` snapshots and the documented legacy
  `src/tests/test_edge_cases.py::test_different_bubble_dimensions`; no new
  current-product failure was present.
- `src/tests/test_matplotlib_lazy_import.py`: all 4 tests passed, covering lazy
  import, the historical figure size, the macOS diagnostic single-worker rule,
  and unchanged Windows diagnostic worker counts.
- Python compilation, Bash syntax checks, changed-file Pyflakes checks, Maven
  Jackcess build/round-trip verification, `npm run build`, and TypeScript/Vite
  production compilation passed. Vite reported only its non-blocking stale
  browser-data notices.

This working copy has no `.git` metadata, so a literal clean-clone build was
not available to prove here. The documented setup/build path did recreate the
generated Jackcess helper and Java runtime in the existing tree.

## Packaged application verification

`./macos/build_app.sh` built in a private release-candidate directory, verified
the app and both ZIPs before publication into `macos/dist`, extracted the
versioned ZIP, compared every regular-file digest and symlink target with the
candidate, verified the extracted app, and then transactionally published the
three local artifacts. A separate final `./macos/verify_bundle.sh` run also
passed.

Identity and binary evidence:

- Bundle identifier: `org.crator.omr`.
- `CFBundleShortVersionString`: `1.1.1`.
- `CFBundleVersion`: `1.1.1`.
- `LSMinimumSystemVersion`: `26.0`.
- 341 Mach-O files checked; **341/341 are `arm64`**.
- Observed Mach-O deployment targets range from 11.0 through 26.0; none exceeds
  the declared 26.0 bundle minimum.
- No Homebrew, Conda, user-directory, prohibited rpath, or unexpected external
  dependency escaped the application/system boundary.
- Bundled Java `-version`, SSL/CA self-test, same-executable worker re-entry,
  and normal worker startup all passed.

Signature/distribution evidence:

- `codesign --verify --deep --strict --verbose=2`: passed.
- Signature class: **ad-hoc**; `TeamIdentifier=not set`.
- `spctl --assess --type execute --verbose=4`: rejected (exit 3).
- `xcrun stapler validate`: no ticket stapled (exit 65).
- Notarization: not performed.

ZIP verification:

- Both archives passed `unzip -t` and safe-root/path validation.
- The stable-name and versioned archives are byte-identical.
- Clean extraction retained 803 regular files, 519 symlinks, and 187
  directories, with zero missing, extra, or changed payload entries.
- The extracted app again passed bundle identity, architecture, dependency,
  signature, Java, SSL/CA, lazy-Matplotlib, and UI-parity verification.

## Packaged feature results

The final app was launched directly with disposable `HOME`, Application
Support, logs, inputs, and outputs. Unless explicitly described below, tests did
not touch the real user's application data.

### Lifecycle, OMR, Access, JPG, templates, and metadata

- Startup reached `/health` with `status=ok`, the expected app ID, and version
  1.1.1. API shutdown exited with status 0 and released port 5757. A second
  launch while the first was healthy exited without disturbing the first app.
  A final true simultaneous-launch stress passed 3/3 iterations: exactly one
  packaged server survived each race, the duplicate exited (observed loser
  codes 1 and 3), shutdown completed, and port 5757 was released; normal
  sequential duplicates exit cleanly, while the OS bind safely arbitrates the
  sub-second pre-health race.
- Nested test input contained real `Input_1.jpeg` and `Input_2.jpeg` plus real
  JPEG decoys under AppleDouble, `__MACOSX`, `.Spotlight-V100`, and `.Trashes`,
  and a `.DS_Store`. Exactly the two intended sheets were processed.
- One-worker and four-worker OMR runs each produced 2 rows, 65 ordered columns,
  `Template Used=Main`, and all 50 answer fields. Their CSV bytes were identical
  within the final smoke run: SHA-256
  `634e58cf90bd104484fc73641f982d5875b8f6bcfca082cee1c36ba2e00eaaf2`.
  This run-specific digest changes when the disposable absolute input/output
  roots change; byte equality between worker counts is the durable assertion.
- Both `.accdb` files reopened through the Java runtime/JAR inside the app and
  matched the CSV schema, field mapping, row count, row order, and values; no
  Access warning file was emitted.
- JPG compression processed exactly the two intended images, produced two
  valid non-empty JPEGs, ignored metadata decoys, and left no temporary output.
  A separate cancellation run ended `stopped`, processed 0 of 240 queued
  images, and left no temporary files.
- File-match verification reported one real folder, one real file, and one JPG
  after filtering metadata. Nested-folder reporting remained available.
- The main template was writable under isolated Application Support, a marker
  edit survived full shutdown/relaunch, and the path remained the same.
  **Open Templates Folder** returned and opened the active isolated Application
  Support templates path in Finder.
- OMR cancellation reached `stopped` and the worker PID exited. Duplicate start
  during active work returned HTTP 409. Updater checks during active work also
  returned HTTP 409. Shutdown/finalizer and process-group cleanup regression
  tests passed.

The reusable `macos/smoke_candidate.py` result therefore covered two OMR rows,
65 columns, two Java-verified Access databases, byte-identical 1/4-worker CSVs,
two verified JPGs, a bounded recent-log response of at most 20 lines, template
persistence, assisted-updater contract, duplicate launch, graceful relaunch,
and final port release.

### Gemini and partial-result behavior

- In combined packaged mode, OMR and Gemini ran as independent equal-priority
  children in distinct process groups. OMR completed while Gemini was still
  active, so Gemini did not serialize or block OMR. Finalization still produced
  a 2-row/65-column CSV and a Java-verified Access database.
- The configured development Gemini credential was rejected by Google's live
  API with HTTP 400 `API_KEY_INVALID`. Consequently that run correctly reported
  two missing contacts, but this gate **does not claim a new successful live
  Gemini extraction**.
- Standalone packaged checkpoint/resume was exercised with one seeded successful
  checkpoint row and one retry that failed with the invalid live credential.
  It resumed one row, retried one row, produced the final ordered 2-row,
  5-column CSV and a two-row Java-verified Access database, removed the
  checkpoint, and reported one failure.
- Partial Gemini failure therefore retained completed data, left failed fields
  blank, and still finalized CSV/Access output as required. Source tests also
  cover successful mocked extraction, row association, blank successes, and
  checkpoint retry semantics.

A valid owner-provided test key is still required to reverify successful live
combined and standalone extraction against the current Google service. No key
was printed or copied into an artifact.

### Keychain and replacement boundary

- Against the final app alone, native packaged API create, read, replace,
  delete, and repeated-delete operations passed using Security.framework and
  the real login Keychain. The former misleading “Keychain Not Found” behavior
  did not occur.
- A cross-build replacement test then used the preserved old app to create a
  disposable Keychain item, a template marker, and JPG output, stopped it, and
  launched the final candidate with the same isolated `HOME`. The filesystem
  data and Keychain item persisted, but the new app's Keychain access blocked
  awaiting a macOS authorization prompt because the two builds use different
  ad-hoc code signatures.
- Both apps were stopped. The preserved old app was relaunched to delete the
  disposable Keychain item and template marker. The real Keychain was restored
  to its original absent state and port 5757 was free.

This is not data loss, but it prevents claiming seamless credential persistence
across public ad-hoc replacements. A stable Developer-ID signature must be used
and this migration test repeated before external distribution.

### Matplotlib and diagnostic plotting

- Fresh isolated normal startup and normal OMR created no
  `fontlist-*.json` and emitted no “Matplotlib is building the font cache”
  warning.
- A final packaged level-6 diagnostic run requested four workers and was
  deliberately reduced to one with the expected safety warning. The sheet
  completed without an OpenCV processing error.
- The first diagnostic run created `fontlist-v390.json`, 145,138 bytes,
  SHA-256 `04e7cef2bd0b75288f558132ba456f4809e06856e9771417d4d739a48c85b7b9`.
- A second run with the same `HOME` completed in about two seconds, emitted no
  cache-build warning, and left both the font-list hash and modification time
  unchanged.
- Both diagnostic processes were deliberately stopped with Ctrl-C only after
  reaching the final interactive OpenCV “Press Q” wait. The verification set
  `MPLBACKEND=Agg` so the plotting code and cache behavior could run without
  opening dozens of blocking Matplotlib windows.

### UI, recent logs, downloads, and updater

- Connected-browser verification displayed version 1.1.1, the macOS Keychain
  editor, and **Open Templates Folder**.
- With the log drawer collapsed, no `/logs/stream` or `/logs/tail` request was
  made while normal progress polling continued. **Show recent logs** made one
  bounded tail request; **Refresh recent logs** made one additional request;
  the snapshot did not live-follow and no further log request occurred. The
  browser's **Hide logs** click was not repeated after the active Chrome tab
  changed; its no-fetch behavior is source/test evidence rather than claimed
  as a second browser action here.
- Static source/bundle inspection confirmed that the offline page contains
  separate Windows and Apple-silicon/macOS 26+ download cards with the stable
  URLs:
  - `https://github.com/SiddiumCore/OMR/releases/latest/download/CRATOR.zip`
  - `https://github.com/SiddiumCore/OMR/releases/latest/download/CRATOR-macOS-arm64.zip`
- Both public stable URLs returned HTTP 200. No new asset was uploaded; the Mac
  URL still resolves to the previous known-good public build.
- The packaged updater reported `platform=macos`, `installMode=assisted`, exact
  asset `CRATOR-macOS-arm64.zip`, and current version 1.1.1. A live check
  reported the production release as current; install correctly refused because
  no newer stable version exists, and the installed executable remained
  unchanged.
- Unit/integration coverage verifies exact asset selection, GitHub-declared
  size/SHA-256 validation, bounded progress status, atomic `.part` publication,
  partial-file cleanup on size/digest failure, versioned Downloads path, Finder
  opening, truthful `archiveOpened`, open failure messaging, active-work
  refusal, terminal-state persistence, and no app-bundle mutation.

A real newer-version packaged download/open could not be performed without
changing `APP_VERSION`, publishing a release, or temporarily pointing at a
separate draft/test channel. None of those actions was authorized, so the
production assisted-update path remains limited to live current-version checks
plus regression-tested download behavior.

## UI parity and hashes

The production files in `web/dist`, `docs`, and the app's bundled UI match
byte-for-byte. `docs` may additionally contain Markdown documentation.

- `web/dist` production tree SHA-256:  
  `525d94ef5fff9e18257ce7b086af274a7c574741035619acc70eca0c0a10fea8`
- Bundled `Contents/Resources/ui` production tree SHA-256:  
  `525d94ef5fff9e18257ce7b086af274a7c574741035619acc70eca0c0a10fea8`
- Active JavaScript: `assets/index-4z1FiQMs.js`, SHA-256  
  `2287b3e2cc33c49187a76009c376876bd0643c59d0369aa3b2dc6e4f3e468bd8`
- Active CSS: `assets/index-TQ4iD48S.css`, SHA-256  
  `afabba8022c3221772805d9ed6660c0db5eeb2eb6c6475b60cc21ecacd3a8fda`
- `index.html` SHA-256:  
  `9b66a1fdfd636ac73f620074d65db731e647cedc81bfed115f483aaaad643534`

The UI tree digest is the launcher-compatible deterministic digest over each
sorted relative file path and its content, not a filesystem metadata hash.

## Final local artifact fingerprints

- `CRATOR.app`: 803 regular files, 519 symlinks, 187 directories;
  **303,608,872 regular-file bytes**. Deterministic payload-manifest SHA-256:  
  `df334c1e24d938c5af524704cb2843de2f9a4303c4a2d2d8410d504f31041b4a`
- Main executable `Contents/MacOS/CRATOR` SHA-256:  
  `52a739009e88e9b9a38ae0ce9ce4eed1772e6881e15e482bc942534953f593c7`
- `CRATOR-macOS-1.1.1-arm64.zip`: **153,249,175 bytes**; SHA-256  
  `c562f149abc35c6080b447972fb96cd125b42c491e3a2f763b6139219ce86add`
- `CRATOR-macOS-arm64.zip`: **153,249,175 bytes**; byte-identical SHA-256  
  `c562f149abc35c6080b447972fb96cd125b42c491e3a2f763b6139219ce86add`

The app payload digest is not a direct hash of a directory (directories have no
portable byte representation). It is SHA-256 over a deterministic, sorted
manifest that records each entry as `F` or `L` plus its relative path, with
regular-file size and content SHA-256 or the exact symlink target.

## Remaining release actions

1. Sign the candidate and every nested executable with a stable Developer-ID
   identity and hardened runtime, notarize it, and staple the ticket.
2. Repeat strict signature, `spctl`, clean ZIP extraction, clean-Mac launch, and
   old-to-new Keychain persistence tests using that stable signature.
3. Reverify successful live combined and standalone Gemini extraction with a
   valid test credential.
4. Exercise a real newer-version assisted update through an isolated test
   channel or the next authorized release candidate, including visible progress,
   digest, Downloads publication, Finder opening, cancellation/failure UX, and
   preservation after manual replacement.
5. Obtain explicit owner acceptance of this local Mac gate before clearing the
   pending state in `mac_updates.md`. Changing `APP_VERSION` or
   publishing/uploading a release still requires separate owner instruction.
