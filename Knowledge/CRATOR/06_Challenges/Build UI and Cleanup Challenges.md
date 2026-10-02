---
type: challenge
status: controlled
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, challenge/release]
---

# Build, UI, and cleanup challenges

## Hashed UI drift

Copying only `index.html` or retaining generated files from another branch leaves stale/missing hashed assets. Always rebuild from merged TypeScript/CSS, remove obsolete hashes, and synchronize the complete `web/dist` tree to `docs` and packages. Verify byte equality.

## Source snapshots and blind replacement

A platform snapshot may contain coherent changes across more files than a transfer note lists. Inspect dependencies and merge current owner policy rather than replacing files wholesale. In particular, Mac credential UI must not restore a Windows API-key editor.

## Cleanup risk

Generated directories can sit beside inputs, outputs, current packages, configs, and historical evidence. Cleanup must be workspace-bounded, refuse active use, retain last known-good artifacts, and list uncertain items rather than guessing.

A transferred Mac workspace exposed a concrete form of this risk: a broad
`__pycache__` search entered `macos/dist/CRATOR.app` and removed signed bundle
members. The stable ZIP was unaffected, but the loose app no longer represented
the verified candidate. The Windows cleanup now protects all Windows/Mac
artifact, app, runtime, dependency, virtual-environment, and Git trees while
removing only source-side caches and Finder/AppleDouble transfer metadata.

The Mac builder keeps work in a bounded private candidate directory, verifies
the source app and both cleanly extracted archives, then publishes the app and
two ZIP names as one rollback-capable transaction. Preserve the previous
known-good app/ZIP outside `macos/dist` before invoking the build.

## Release naming

Stable asset names allow reliable direct links and exact updater selection: `CRATOR.zip` and `CRATOR-macOS-arm64.zip`. Version remains inside package metadata/tag; do not mutate bytes under a published tag.
