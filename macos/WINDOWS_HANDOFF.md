# Handoff to the Windows side (from the Mac work, 16 October 2026)

For the Claude session working on the Windows checkout (`OMR_launch`, branch `launch`). Read this first,
then `macos/FINDINGS.md`. The Mac app OMR CRATOR 2.0.0 is built from this same `launch` source
(97cf8b1) plus this folder; the evidence is in `macos/Mac_Progress.md`.

## Ground rules

- `macos/` belongs to the Mac side. Do not edit it on Windows; the owner replaces the whole folder
  when the Mac side sends a new one. Commit it on `launch` as it is (`.gitignore` already ignores
  `macos/dist/`, `macos/build/` and the Access helper's build folders).
- The previous `macos/` (1.1 PyInstaller files at its top level) is replaced, not merged: those files
  now live in `macos/legacy_pyinstaller/`.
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
4. **Records:** fold the Mac results into the vault notes FINDINGS lists under "Old knowledge notes",
   and into `mac_updates.md` (each CHG item's Mac status is in `macos/PARITY.md`).
5. **Website (only when the owner says the Mac ZIP is uploaded):** apply `macos/WEBSITE.md` in the
   `site` worktree (`OMR_site/website`) with the Mac ZIP's SHA-256 the owner gives you, build, deploy.

## Afterwards

Every later Windows change that a Mac user would notice goes into `mac_updates.md` as before. The Mac
side then copies the shared folders, rebuilds and re-runs its gates (`macos/README.md`, "Updating the
Mac app after Windows changes"). A Windows release that adopts task 1 also needs a new Mac build so
both platforms ship the same version.
