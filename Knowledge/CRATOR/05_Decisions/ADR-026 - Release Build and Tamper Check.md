---
type: decision
status: accepted
platforms: [shared, windows, macos]
last_verified: 2026-10-09
tags: [crator, decision/adr, release, nuitka, integrity]
---

# ADR-026 — Release build and tamper check

- Status: accepted direction; phases 6b-1 and 6b-2a implemented and tested from source.
- Date: 2026-10-09.
- Related: [[Knowledge/CRATOR/03_Architecture/Release Build|Release Build]],
  [[Knowledge/CRATOR/05_Decisions/ADR-006 - Manifest Based Windows Updates|ADR-006]],
  [[Knowledge/CRATOR/05_Decisions/ADR-025 - Licensing and Demo|ADR-025]].

## Context

Installed payloads must work in read-only program folders, detect missing or changed release bytes,
and distribute the six ONNX models without plain files. The launcher's small native surface must
stay independent of Python and cryptographic libraries. Source development must keep working.

## Decision

Use Nuitka Standard 4.2.2, Python 3.10 x64, MSVC 2022 and standalone multidist for the Windows agent
and runner. Preserve one shared native dependency tree. Compilation/build-environment proof,
actual builds and installer remain outside this source implementation.
Phase 6b-2a adds the native launcher and versioned updater; see ADR-006's v2 amendment.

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
it then verifies the full payload before processing. Integrity refusal exits **29**; model refusal
at runner preflight exits **30**. Spawn dispatch precedes parent preflight; no environment flag grants trust.

The build encryptor requires an explicit staging root, rejects repository source models and linked
files, and removes only staged plain copies. One random 32-byte AES key belongs to a build, with
a distinct random 12-byte nonce per model. Envelope: `CRMODEL1\0`, nonce, AES-256-GCM ciphertext/tag.
AAD: `crator-model-v1|<BUILD_ID>|<relative model name>`. The build captures the key once and passes it
to `tools/write_build_info.py --model-key ... --output <staged src/build_info.py>`; the checked-in
`MODEL_KEY` stays `None`. Never record that key in logs, manifests or reports.
Both model loaders accept authenticated in-memory bytes; decryption is cached once per process
under a lock, while OpenCV networks keep their existing per-reader/thread ownership.
The parent validates assets before the batch; bubble and handwriting workers validate/decrypt only
their ICR and PP-OCR model groups respectively, avoiding unused PP-OCR bytes in bubble workers.
Encrypted assets are checked before batch processing; a corrupt tag or missing key gives one short
error. No plaintext temporary model is written. Plain source models keep their existing behavior.

**Built-in library templates are not encrypted.** Existing PC-bound demo-template protection remains
the responsibility of ADR-025 and does not gain a separate build/template key.

Frozen Windows uses existing `user_data_dir()` for `agent_work/`, `logs/CRATOR.log` and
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
