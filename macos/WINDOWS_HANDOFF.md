# Handoff to the Windows side (from the Mac work, 16 October 2026)

For the Claude session working on the Windows checkout (`OMR_launch`, branch `launch`). Read this first,
then `macos/FINDINGS.md`. The Mac app OMR CRATOR 2.0.0 is built from this same `launch` source
(`b30ee06`); the evidence is in `macos/Mac_Progress.md`. Both computers now work in one folder,
`OMR_launch`, synced through the private repository `https://github.com/SiddiumCore/OMR`.

> **Status 17 October 2026:** task 1 done (`9aeda0a`, plus the Tab follow-up `71f0b5d`/`179a4d8`), tasks 3 and 4
> done, task 2: F27 and F33 done, **F23 and F24 in progress**. Task 6 (website) waits for the owner; `WEBSITE.md`
> carries the SHA-256 of the Mac file published on 17 October (`9db8f9a1…`), which replaced the 16 October file.

## Ground rules

- Pull before you start, push when you finish. Never create a new folder (worktree, copy, clone) for a
  piece of work: use a branch in `OMR_launch` and merge it back.
- `macos/` belongs to the Mac side and arrives through git. Do not edit it on Windows (`.gitignore`
  already ignores `macos/dist/`, `macos/build/` and the Access helper's build folders). The 1.1
  PyInstaller files now live in `macos/legacy_pyinstaller/`.
- Do not change `APP_VERSION`, publish releases or deploy the website without the owner's instruction.
- Do not touch the Mac's release entry in the feed by hand: from now on a release's `release.json` lists
  `win-x64` and `mac-arm64`; the Mac build keeps the Windows entry byte for byte (`macos/release/feed.py`).

## Tasks, in order

1. **Adopt the Mac corrections in the shared source.** `macos/release/mac_text_patches.json` has 22
   exact `old` → `new` edits (Mac wording F13, the licence-client blocker F15, UI defects F18–F21,
   Evaluate formats F22). Apply each `new` text exactly; the Mac build then reports them "already in the
   shared source" and its `ui` gate keeps checking them. Windows keeps working the same except for the
   real fixes (F18, F19, F22 also fix Windows; F15's Windows branch is unchanged). Then run the Windows
   tests, `node tools/guide/check_content.mjs`, and rebuild and commit `web/dist` and `docs/` (F7).
2. **Accuracy and data issues (decide with the owner; they change results):** F23 (solid mark in an
   over-sized 1- or 2-bubble box reads blank, sheet OK), F24 (sheets without the template's markers
   "aligned" to a wrong frame), F27 (unused empty answer set breaks Question Analysis and reliability),
   F33 (bulk Undo also undoes a newer correction of the same cell). Each entry gives the cause and a fix.
   Changes to reading (F23, F24) need the accuracy suite and the owner's sheets before any release.
3. **Smaller items:** F1–F6, F8, F10–F12, F14, F16, F17, F25, F26, F28–F32, F34–F36 (each is one
   paragraph with the file and the fix). F10/F11 make plain `pytest` safe on a Mac.
4. **Records:** the Mac side already updated the Mac facts in the vault (ADR-032/033, the Mac runbook, parity
   matrix, challenges, Status Dashboard "macOS 2.0.0", Current_Progress "Project folder, GitHub and the Mac
   app", release timeline, retired behaviour, `mac_updates.md` status). Refresh the **Windows** facts that are
   still from before the 2.0.0 release: Status Dashboard "Current product baseline" (says 1.1.2) and the top of
   `Current_Progress.md` (says "never publish", last published v1.1.2). Accept or reset the verified
   `mac_updates.md` items when the owner agrees.
5. **Builds between computers:** release files in the private repository, never commits.
   `macos/release/share_build.sh` does it for the Mac; make the Windows equivalent if the owner wants Windows
   builds on the Mac.
6. **Website (the Mac ZIP is published since 16 October 2026; do it when the owner asks):** apply `macos/WEBSITE.md` in
   `website/` of `OMR_launch` (the `site` branch is merged into `launch`; no separate folder) with the SHA-256 already filled in there, build, deploy.

## Afterwards

Every later Windows change that a Mac user would notice goes into `mac_updates.md` as before. The Mac
side then copies the shared folders, rebuilds and re-runs its gates (`macos/README.md`, "Updating the
Mac app after Windows changes"). A Windows release that adopts task 1 also needs a new Mac build so
both platforms ship the same version.
