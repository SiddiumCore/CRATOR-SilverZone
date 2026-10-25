---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-10-25
tags: [crator, decision/adr, release, launcher, updater]
---

# ADR-037: The Windows launcher is frozen; a changed launcher ships only on purpose

- Status: accepted (owner, 24 October 2026, answer 2a: "fix U2, U4, U5 in the next release and freeze the
  launcher"). Built into the release script in source on 25 October 2026; not used in a release yet.
- Date: 24 to 25 October 2026
- Platforms: Windows (the Mac app has its own native launcher, [[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]])

## Context

Every installed copy keeps the root `CRATOR.exe` launcher (`build/launcher/crator_launcher.c`) it was installed
with: an in-app update replaces only a version folder. The update manifest carries the launcher's SHA-256
(`bootstrap.sha256`), and an installed copy whose launcher differs stops the update with "install from the website"
(`versioned_update.check_bootstrap`, enforced in `updater.py` and the helper). Until now every release build compiled
the launcher afresh with whatever MSVC `vswhere -latest` found (`/Brepro` gives identical bytes only for an identical
toolchain). One compiler update on the build PC would have sent every user to the website for that release and every
later one (inspection U5, [[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection findings]]).

## Decision

- `build/launcher/launcher.lock.json` (committed) pins the shipped launcher: its SHA-256 and the SHA-256 of its
  source files (`crator_launcher.c`, `build_launcher.ps1`, CRLF read as LF; since 2.1.0 also the icon resource
  `crator_launcher.rc` and the icon `crator.ico`, hashed byte for byte). Pinned at first: the 2.0.0 launcher
  `fdc3282e2976078c6301e05eccc53b9701ae1a4154828f8b137252c66f1e3d00` (the same bytes as in the published
  `CRATOR-2.0.0-win-x64.zip`, SHA-256 `d75ac05d...`, checked against GitHub's asset digest on 24 October 2026).
- The binary itself is kept in `build/launcher/frozen/CRATOR.exe` (git-ignored, like every build output) and reused
  by every build while the source is unchanged (`tools/nuitka/release_build.py` `place_launcher`). A missing frozen
  copy is rebuilt and kept only if it hashes to the pinned value.
- A production build **stops** when the launcher would change: when its source changed, or when a rebuild of the same
  source gives other bytes (the message says to copy `CRATOR.exe` from the root of the last published Windows ZIP into
  `build/launcher/frozen/`). A test build only warns.
- A changed launcher ships only on purpose: `build_release.ps1 -NewLauncher` (`--new-launcher`). It rebuilds, keeps
  the new binary as the frozen copy and rewrites the lock (commit it). Installed copies of earlier versions then need
  the installer once.
- **The next release does exactly that once**: U2 (a deleted previous version no longer stops CRATOR) and U4 (the
  launcher waits for an update instead of asking for a reinstall) change the launcher source. So 2.0.0 users install
  the next version with the installer once; from then on in-app updates keep the launcher.
- **2.1.0 (25 October 2026)** is that release. It also gives the launcher the app icon (the owner's new emblem,
  answers "1. a" and "2. a" of 25 October 2026): the 2.0.0 launcher had no icon resource, so shortcuts, the Start
  menu and the installed-apps list showed Windows' blank program icon. New launcher SHA-256
  `99f911acc1c9c473f0af12b078c35305036549855a9f1a02cc9d6baf11a49162` (two builds byte-identical), pinned with
  `since: 2.1.0` by the release script's own `-NewLauncher` path.

## Alternatives considered

- Commit the built `CRATOR.exe`: rejected, builds are not committed (owner rules); the hash in the lock plus the
  published ZIP as the source of the bytes gives the same guarantee.
- Let the helper replace the root launcher during an update: the long-term fix the inspection names; it touches the
  crash-safe switch and needs its own design and tests. Not now.
- A publish gate comparing the new manifest's `bootstrap.sha256` with the published one: covered earlier, at build
  time, by the lock.

## Consequences and risks

- A new build PC or a lost `build/launcher/frozen/` folder needs the frozen copy restored from the last published ZIP
  (the build says so and stops).
- U8 (a PC learns only after the 230 MB download that it needs the installer) stays open; with a frozen launcher it
  matters only for the one release that ships a new launcher.

## Invariants

- The lock's `sha256` equals the root `CRATOR.exe` of the newest published Windows release.
- Never edit `launcher.lock.json` by hand; only `-NewLauncher` rewrites it.

## Validation

- `tests/test_inspection_fixes.py`: frozen copy reused without rebuilding; a missing copy kept only when identical; a
  compiler difference stops production and only warns in a test build; a changed source needs `-NewLauncher`, which
  updates the lock, and the next release reuses it; the repository lock is well formed.
- The changed launcher source compiles with `cl /W4 /WX` and passes the native launcher tests
  (`tests/test_launcher.py`, built with `build_launcher.ps1`).

## Related code and notes

- `tools/nuitka/release_build.py` (`LAUNCHER_LOCK`, `FROZEN_LAUNCHER`, `launcher_sources`, `place_launcher`),
  `build/nuitka/build_release.ps1` (`-NewLauncher`), `build/launcher/launcher.lock.json`, `.gitignore`.
- [[Knowledge/CRATOR/05_Decisions/ADR-006 - Manifest Based Windows Updates|ADR-006]],
  [[Knowledge/CRATOR/05_Decisions/ADR-026 - Release Build and Tamper Check|ADR-026]],
  [[Knowledge/CRATOR/03_Architecture/Release Build|Release Build]],
  [[Knowledge/CRATOR/04_Runbooks/Windows Development and Release|Windows Development and Release]].
