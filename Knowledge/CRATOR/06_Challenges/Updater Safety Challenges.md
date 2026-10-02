---
type: challenge
status: implemented-platform-specific
platforms: [windows, macos]
last_verified: 2026-09-17
tags: [crator, challenge/updater]
---

# Updater safety challenges

- **Running executable lock:** the old process cannot replace itself; the validated new executable acts as staged helper after old PID exit.
- **Package mutation:** helper mode must avoid ordinary startup artifacts inside staging.
- **User-data loss:** replace only an exact managed set; preserve seeded/unmanaged config and all operator data.
- **False health:** require application ID and exact expected version, not merely an open port.
- **False duplicate agent:** startup accepts an existing listener as CRATOR only
  when `/health` returns the expected application ID.
- **Untrusted ZIP:** enforce GitHub host/HTTPS, one exact asset, size/digest, entry/expansion/ratio limits, safe paths, no links for Windows, exact roots, and manifest/tag agreement.
- **Transient Windows handles:** retry only access/sharing violations with bounded backoff; permanent errors trigger rollback.
- **Legacy path length:** deeply nested installs can fail; fail closed, roll back the full set, then move to a normal short installation path.
- **Old clients:** versions without updater code need one manual transition.

Mac bundles require symlinks and a complete signed `.app`, so Windows extraction/replacement rules are not reused. Current Mac behavior is assisted manual replacement. Its status reports whether Finder actually opened the downloaded archive, and terminal-state persistence is best-effort without overwriting a truthful in-memory failure.

The local Mac gate covered installed-version checks, busy-work rejection,
failure contracts, exact-asset verification logic, and leaving the running app
unchanged. A newer-version signed/notarized app replacement and production
Keychain-persistence test remains required before public release.
