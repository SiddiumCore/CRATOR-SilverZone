---
type: decision
status: accepted
platforms: [shared, windows, macos]
last_verified: 2026-10-09
tags: [crator, decision/adr, release, nuitka, integrity]
---

# ADR-026 — Release build and tamper check

- Status: accepted; rebuilt TEST artifacts pass all eight gates; production provisioning and installer gates remain pending.
- Date: 2026-10-09.
- Related: [[Knowledge/CRATOR/03_Architecture/Release Build|Release Build]],
  [[Knowledge/CRATOR/05_Decisions/ADR-006 - Manifest Based Windows Updates|ADR-006]],
  [[Knowledge/CRATOR/05_Decisions/ADR-025 - Licensing and Demo|ADR-025]].


## Phase 6b-4: notices, fonts and compiled-code checks

Release staging copies `legal/third_party/` into `CRATOR_Files/legal/third_party/` and generates
`CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt` with component headings and full upstream texts.
The original upstream bytes, versions, licence names, homepages, hashes, source URLs and shipped paths
are recorded in `index.json`. Both forms enter the signed integrity inventory like other payload files.
The app serves these read-only on demand; the website generates its Open-source licences page from
this same committed bundle. A notice refresh is explicit and reviewed, never automatic in the builder.

Before signing, `tools/notices/build_notices.py` maps every payload file using the compilation report,
pip RECORD/top_level metadata, conda file lists, and the delivered frontend chunk/font provenance.
Unknown origins, missing committed/delivered notice folders, version/build drift, changed upstream
notice bytes or missing notice files fail the build. Future builds use Rollup module lists and hashes;
the historical 2.0.1 UI has a separate exact-hash inventory. Only production npm dependencies are
listed, plus Vite's actually delivered preload/polyfill helpers (not its development dependency tree).

All `reportlab/fonts/*` package data are excluded. Source inspection found PDF-only `renderPDF`,
vector QR/barcodes, built-in PDF fonts and PC font fallback in `src/design/fonts.py::_FONT_DIRS`;
no CRATOR `renderPM`/`drawToPIL`/raster barcode path needs ReportLab's font files. The fresh-process
source test hides that folder and checks report, student-report, design-print and graphics PDFs.
The font gate permits only Matplotlib `mpl-data/fonts`, exact Geist/Geist Mono UI paths whose bytes
match the locked npm fonts, and an empty explicit ReportLab keep-list. It rejects training fonts.

The compiled-code gate reads the real Nuitka report's **`module/@kind`** attribute. Every reported
`agent`, `src`, `main` and `__main__` module must be a `CompiledPythonModule`, `CompiledPythonPackage`,
`CompiledPythonNamespacePackage` or `PythonMainModule`; all four roots must be present and the
report must be complete. Own `.py`/`.pyc` files anywhere in the payload fail the build.
**Our own code is compiled to machine code and checked at every build; Nuitka does not promise
that no Python bytecode exists anywhere in the program.**
Source: https://nuitka.net/user-documentation/user-manual.html (read 2026-10-09).

Read-only inspection of the existing 2.0.1 ZIP/report: **123 own modules pass**; no own source/bytecode
files are present; all **1,701 files map**. That old ZIP has no new notice bundle and contains the
**25 ReportLab font files** rejected by the new gate. Its 32 ReportLab font-folder assets will be
excluded at the next build. No Nuitka release build or release gate rerun was performed in this phase.
See [[Knowledge/CRATOR/04_Runbooks/Phase 6b-4 Notice Review|Phase 6b-4 Notice Review]] for evidence and tests.

Phase 6c installer requirement: install the payload including both notice forms; the uninstaller
must remove every installed payload version and its notices, leaving **no copy of the notices behind**.
Do not create a second notice copy outside the payload. Installer/uninstaller delivery needs the
phase 6c test before publication.

## Context

Installed payloads must work in read-only program folders, detect missing or changed release bytes,
and distribute the six ONNX models without plain files. The launcher's small native surface must
stay independent of Python and cryptographic libraries. Source development must keep working.

## Decision

Use Nuitka Standard 4.2.2, Python 3.10 x64, MSVC 2022 and standalone multidist for the Windows agent
and runner. Preserve one shared native dependency tree. Compilation/build-environment proof,
the full TEST build and actual artifact gates are phase 6b-2b. The installer remains pending.
Phase 6b-2a adds the native launcher and versioned updater; see ADR-006's v2 amendment.

Phase 6b-2b uses a permanent, fully pinned `crator_build`: conda-forge Python 3.10.22
`hc20f281_0_cpython`, one OpenCV 4.12.0.88, Nuitka 4.2.2 and runtime versions matching
the untouched `omr` environment. Activation plus `--force-dll-dependency-cache-update`
collects `_ctypes`'s `ffi-8.dll`, resolving the prior proof abort. Build scripts use
`--msvc=latest`, at most 12 jobs, below-normal compilation priority and short paths.
Model-key injection is in-process into external staging, avoiding secrets in argv/logs.
Build the launcher and both transport manifests before inventory signing. The ZIP
retains its three-root update contract; fresh-install pointers are emitted separately.

TEST channel bakes public fixture keys and loopback licence/site/feed endpoints and
ships a signed NEVER PUBLISH marker. Production requires real HTTPS service addresses
and public keys, refuses TEST ids and uses the encrypted-key `getpass` signer. It must
currently stop before building because no production keys are provisioned. Version
2.0.0 is the first v2 release. Read-only installation update attempts now explain that
IT must install the update; the launcher still starts without writing to the payload.
Actual artifact testing found Nuitka's 8.3 `sys.executable` directory alias: normalize
it before inventory lookup and retain original-path link rejection before hashing.
Compiled self-tests use a build-injected module inventory instead of filesystem
package discovery, require the shipped Silverzone template, and exercise AES-GCM,
Ed25519, pywin32 imports and an in-memory DPAPI round trip.
The updater's installation probe also resolves the executable's short path before
checking the active version. The documented console fallback is required: compile
with console mode `force`, then use `CREATE_NO_WINDOW` for launcher, candidate,
rollback and batch children, with valid redirected handles and `DEVNULL` batch input.
Full inventory verification uses four bounded workers, each below-normal priority,
checking every ancestor, size and hash on every invocation. It still scans for extra
code and rejects links; no timestamp cache or prior-success cache grants trust.
The HEAD `381d2c0` rerun passes all eight TEST artifact gates. Whole-command 300-sheet
medians are **4.187579 s built / 4.373073 s source (−4.241740%)**, within the +2% limit;
reading medians are **3.809 / 4.020 s (−5.248756%)**. The earlier +11.153% failure was
caused by redundant full-payload verification in `runner_preflight`. It now authenticates
and hashes only its actual executable, as designed, and retains encrypted-model validation.
The agent and update helper retain full-payload verification. No success cache, environment
bypass or licensing relaxation was added. The executable-only regression test passes.

Both self-tests (14 agent / 8 runner checks), licensing/demo (2 evaluated sheets, no-ticket
exit 24), all 18 sample sets / 33 sheets, one-byte tamper/restore, signed 2.0.0→2.0.1 commit,
forced rollback and both write-denying ACL probes pass. Five warm starts reach health in
**1.529448 s** and completed integrity in **1.903413 s** (medians). Full source JUnit:
**1,915 collected = 1,905 passed + 8 skipped + 2 xfailed**, zero failures/errors, 423.507 s;
58 focused tests pass. No further profiling or runtime fix was required after speed passed.

Total TEST build commands took 557.739 s for 2.0.0 and 564.475 s for 2.0.1; compile steps
were 436.162 / 446.655 s, using at most 12 jobs at below-normal priority. The 2.0.0 ZIP is
228,572,291 bytes, SHA-256 `39a9dfecfe42ea9c216a281481dec97c838afd0e715260b38df10ef7a425be2c`.
The Release Build note and `dist/nuitka/rerun-381d2c0/REPORT.md` contain both artifact identities
and all measurements. Update tests use fresh short `dist/g/` installs: the first deep test
workspace hit a 262-character staging path, whereas the successful rerun's maximum was 233.
The ACL is restored and all owned test services stop after testing; TEST ZIPs must never be published.

Phase 6b-2a places each complete immutable payload in `versions/<version>-<build>/`.
The stable install-root `CRATOR.exe` follows an atomic `current.json` and recovers an uncommitted
journal to the previous known-good pointer. **The launcher has no cryptography.** The updater
must verify a candidate before switching; the payload agent verifies itself in the background.
There is no v1-to-v2 in-app bridge: install v2 with the installer and set the feed minimum accordingly.

`src/runtime_paths.py` detects PyInstaller and its own Nuitka `__compiled__` marker, with an explicit
`RuntimePaths` seam for tests. Payload-relative means the running executable's folder, irrespective
of an install-root launcher, a version directory or the current working directory.

The signed inventory is `CRATOR_Files/integrity.json` plus a detached `.sig`. Its exact schema is
`{v:1, kid, version, build, files:[{path,size,sha256}]}`. Paths are sorted, forward-slash relative to
the **active payload root**, following the phase 6b-1 brief. This supersedes the design body's
installation-relative schema; the stable launcher, installer and retained versions are outside this
inventory. The release Ed25519 keys authenticate its exact UTF-8 bytes; licence keys cannot sign it.
Inventories are bounded to 16 MiB / 100,000 files. Unsafe/aliased paths and reparse points are refused.
Work, results, logs, caches, settings, licences, usage, update state, install metadata and the
inventory's own two files are excluded. Immutable templates, data and JSON remain included.
Every listed size/hash must match; any unlisted EXE, DLL or PYD under the payload refuses new work.
Additional non-code files are allowed. Verification never removes or repairs files.

Only packaged, licensing-enforced agents start the below-normal-priority background verifier.
Health/UI remain responsive. New work waits up to 60 seconds, then gives a retry message.
Failure overrides licence status with `readonly / tampered`. The runner independently checks its
actual executable against the signed list, including version/build, before parsing input arguments;
it does not repeat the agent's full-payload hashing. Encrypted models are validated before processing.
Integrity refusal exits **29**; model refusal at runner preflight exits **30**.
Spawn dispatch precedes parent preflight; no environment flag grants trust.

The build encryptor requires an explicit staging root, rejects repository source models and linked
files, and removes only staged plain copies. One random 32-byte AES key belongs to a build, with
a distinct random 12-byte nonce per model. Envelope: `CRMODEL1\0`, nonce, AES-256-GCM ciphertext/tag.
AAD: `crator-model-v1|<BUILD_ID>|<relative model name>`. The build captures the encryptor's key
in process memory and updates the external staged `src/build_info.py` directly. It never passes
the key through a command-line argument; the checked-in `MODEL_KEY` stays `None`.
Never record that key in logs, manifests or reports.
Both model loaders accept authenticated in-memory bytes; decryption is cached once per process
under a lock, while OpenCV networks keep their existing per-reader/thread ownership.
The parent validates assets before the batch; bubble and handwriting workers validate/decrypt only
their ICR and PP-OCR model groups respectively, avoiding unused PP-OCR bytes in bubble workers.
Encrypted assets are checked before batch processing; a corrupt tag or missing key gives one short
error. No plaintext temporary model is written. Plain source models keep their existing behavior.

**Built-in library templates are not encrypted.** Existing PC-bound demo-template protection remains
the responsibility of ADR-025 and does not gain a separate build/template key.

Frozen Windows uses `local_data_dir()` (`%LOCALAPPDATA%/CRATOR`) for `agent_work/`, `logs/CRATOR.log` and
`cache/matplotlib/`. Select paths before config/handlers and before lazy Matplotlib import.
Gemini settings live in `settings/gemini_config.json`: copy an old installed file once without
deleting it, or generate a blank default in code. Ship no Gemini config. Installed precedence is
environment, Credential Manager, settings file. Windows source retains its actual environment,
repository file, Credential Manager order; the brief's claimed existing credential-first order
did not match the inspected implementation. Never use the developer's live file as build/test input.
Mac's existing Application Support/UserData, resource-cache, Logs, Matplotlib-cache and Keychain
paths remain in place; check them on real Mac hardware before the Mac release.

## Validation and consequences

Offline TEST release keys and temporary payloads cover signature/path/file attacks, independent
runner refusal, asynchronous health and batch waiting, frozen seams and model authentication.
All six encrypted repository models produce identical inference arrays to their plain models on
the repository glyph and rendered-field fixtures. `tools/licensing/measure_phase6b.py` records
verification/decryption times without keys. First-pass timings after tree creation are cache-populated;
they must not be presented as cold-storage measurements.

Phase 6b-2a verifies signed staged/incoming inventories, strict versioned transport metadata and
bootstrap compatibility; it requires exact health version/build/nonce plus `integrity: ok` and tests
transaction rollback, crash recovery, lock ownership and pruning with TEST payloads. The launcher
is 263 lines, static-CRT GUI C, with no cryptography or file deletion. The payload-relative signed
inventory excludes root bootstrap/transport metadata; the signed feed authenticates the ZIP.

Phase 6b-2b must supply final-byte signing order, staging-only key injection, no-plain-model/no-config
gates and actual packaged/non-admin smoke tests. Source tests establish behavior, not successful Nuitka native loading or deployment.
When installing v2 into a new location, migrate settings from the old installed folder before it is
replaced or removed. The runtime's copy-once migration sees only its active resource root; it does
not search arbitrary old installations or the developer's repository.
