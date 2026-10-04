---
type: challenge
status: locally-verified
platforms: [macos, shared]
last_verified: 2026-09-17
tags: [crator, challenge/macos]
---

# macOS portability challenges

- **Frozen multiprocessing:** workers re-enter the same app with `--crator-worker`; `freeze_support()` runs before dispatch.
- **Reliable cancellation:** each worker gets a process group so Quit/Stop terminates descendants.
- **Signed bundle immutability:** templates/UI/state are seeded into Application Support and refreshed by content hash rather than edited inside `.app`.
- **Credentials:** Security.framework targets the real login Keychain even under isolated test `HOME`; secrets never enter arguments/output, and macOS never falls back to the Windows JSON config.
- **Signing identity and Keychain:** an ad-hoc cross-build replacement retained
  the item but made the new app wait for authorization. Use one stable Developer
  ID identity and repeat the clean-Mac replacement test before distribution.
- **Access without Microsoft ACE:** bundled Java/Jackcess creates and reopens `.accdb`; atomic replacement preserves old databases on failure.
- **Native dependencies:** bundle zbar, CA certificates, Java, and required licenses; verify architecture, deployment target, rpaths, and external references.
- **Finder debris:** narrowly ignore `.DS_Store`, AppleDouble, and `__MACOSX` without excluding legitimate hidden user content.
- **Matplotlib startup:** defer plotting imports and use a persistent user cache only for diagnostics. Force diagnostic display levels 2–6 to one OMR worker because OpenCV GUI windows are not thread-safe on macOS.
- **Template access:** Mac-only API opens the active writable templates directory; Windows returns unavailable.
- **Safe candidate publication:** build and verify the app and both extracted ZIPs in a bounded private directory, then publish the three final paths transactionally while retaining the prior known-good artifacts outside the build directory.

The merged canonical shared source passed its owner-accepted local
Apple-silicon functional gate recorded in [[macos/Mac_Progress|Mac Progress]].
The actual-Mac and Windows `v1.1.2` candidate gates passed and that parity queue
was reset; the October 2026 generic-platform items now pending in
[[mac_updates]] (frozen process pools, `killpg` of reader children, bundle
dependencies, Mac keyboard) have not yet run on a Mac. The unavailable
live Gemini success, stable Developer-ID signing/notarization, seamless Keychain
replacement, and true newer-version assisted update remain documented
distribution limitations rather than reasons to redo the completed port.
