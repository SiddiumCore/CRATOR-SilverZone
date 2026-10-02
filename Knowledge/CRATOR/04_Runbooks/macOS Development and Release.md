---
type: runbook
status: current
platforms: [macos]
last_verified: 2026-09-17
tags: [crator, runbook/macos]
---

# macOS development and release

The Mac release must be built and validated on actual Apple Silicon macOS. Windows review can prepare source and tests but cannot certify bundle architecture, process groups, Keychain, Gatekeeper, Java runtime, signature, or Finder behavior.

## Before building on Mac

1. Read [[mac_updates]] and apply every pending item by behavior/symbol, not blind whole-file replacement.
2. Confirm shared version and source match the intended release commit.
3. Run the `omr` Conda environment checks from `macos/README.md`, `macos/PACKAGING.md`, and `macos/Mac_Progress.md`.
4. Confirm the dedicated Gemini seed is exactly `{"gemini_api_key": ""}` and
   no development credential enters the app or either ZIP.
5. Move or copy the last known-good app and both Mac ZIP names to a resolved,
   explicit backup directory outside `macos/dist`; record their sizes and hashes
   before any cleanup or build.
6. Run safe platform-specific cleanup without touching the preserved artifacts,
   Application Support data, Keychain items, inputs, outputs, or Windows ZIP.

## Build and validate

- Use `macos/build_app.sh`; it rebuilds the UI and synchronizes `docs`. The
  script builds and verifies in a bounded private candidate directory, checks
  both extracted archives, then publishes the app and two ZIP names as a
  three-file transaction with rollback.
- Run the full focused Mac gate, compilation/static checks, shell syntax checks, and `macos/verify_bundle.sh`.
- Exercise source and packaged startup, `--crator-worker`, OMR at one and multiple workers, combined/standalone Gemini, Access round trip, JPG, file matching, template persistence/open-folder action, stop/quit, duplicate-start prevention, output finalization, updater assistance, and port release.
- Verify all Mach-O architecture/dependencies, CA/SSL, zbar, Java, symlinks, bundle contents, signature, ZIP integrity, and clean extraction.
- Confirm normal startup creates no Matplotlib font cache; run one level-6 diagnostic to confirm on-demand plotting.
- On macOS, diagnostic display levels 2–6 must use one OMR worker even when the
  user requests more. OpenCV diagnostic windows are not thread-safe; ordinary
  levels 0–1 retain the requested safe worker count.
- Verify the progress-first log behavior: no log request while collapsed, one
  bounded snapshot on open, explicit refresh, no live following while open,
  access after success/failure, and no loss of packaged diagnostic files.

## Artifact

Publish the stable-name asset `CRATOR-macOS-arm64.zip`. It must be clearly described as Apple Silicon and must state its actual minimum supported macOS version. Keep local versioned archives only as internal evidence if desired.

Ad-hoc signing supports local testing, not a promise of smooth public installation. Developer-ID signing, hardened runtime, notarization, and stapling require the owner’s Apple credentials and a clean-Mac test.

When the installed and available versions are equal, record that the live
packaged current-version and busy-work checks passed, but do not call the
assisted updater complete solely from mocked download tests. Before release,
exercise a true newer-version verified download/open/manual replacement and
prove that Application Support and the production Keychain credential survive.

After a local gate, update [[macos/Mac_Progress|Mac Progress]], append exact
evidence to every [[mac_updates]] item, and record the candidate in the release
timeline. Do not clear/reset `mac_updates.md` until the owner explicitly accepts
the Mac work. Do not upload Pages or publish a release without separate owner
instruction.
