---
type: runbook
status: current
platforms: [windows, macos]
last_verified: 2026-09-17
tags: [crator, runbook/updater]
---

# Update, rollback, and recovery

## Windows test

- Use a disposable copy of the previous package, never the sole production installation.
- Confirm check discovers the intended stable semantic version and exact `CRATOR.zip`.
- Verify visible download, validation, install/restart, and terminal status.
- Confirm exact-version health, installed Gemini config preservation, backup creation, and port reuse.
- Force a disposable health failure and prove the complete old managed set is restored/relaunched.
- Keep installation paths reasonably short on systems without long-path support.

If rollback is reported, do not repeatedly press Update. Inspect updater status/error and logs, correct the release, increment the version, and publish new bytes under a new tag.

## macOS assisted update test

- Use a genuinely newer disposable version/feed; a check where latest equals
  installed verifies discovery but cannot prove download/open/replacement.
- Confirm release check selects `CRATOR-macOS-arm64.zip` and verifies declared metadata/download.
- Confirm UI clearly says replacement is manual.
- Quit the old app, replace the complete `CRATOR.app`, and start the new app.
- Confirm exact version, Application Support resources, templates, outputs, and Keychain credentials remain available.
- Do not modify individual files inside a signed bundle or remove quarantine as an update strategy.

Automatic Mac update/rollback remains future work. The assisted path is not a
public-release pass until a Developer-ID-signed/notarized replacement has been
tested on a clean Mac and the production Keychain credential survives. See
[[Knowledge/CRATOR/03_Architecture/Updater Architecture|Updater Architecture]].
