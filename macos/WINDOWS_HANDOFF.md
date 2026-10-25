# Handoff to the Windows side (from the Mac work; updated 26 October 2026)

For the Claude session working on the Windows checkout (`OMR_launch`, branch `launch`). Read this first,
then `macos/FINDINGS.md`. The Mac app OMR CRATOR 2.1.0 is built from this same `launch` source (`25d2a5a`,
plus the Mac commits `6970acc` and `541c77c`); the evidence is in `macos/Mac_Progress.md` and the result of each
`mac_updates.md` item in `macos/PARITY.md`. Both computers work in one folder, `OMR_launch`, synced through the
private repository `https://github.com/SiddiumCore/OMR`.

> **Status 26 October 2026:** **Mac 2.1.0 is published** (26 October 2026, 02:57 IST) in the public
> `SiddiumCore/CRATOR-releases` v2.1.0 beside Windows 2.1.0; its `release.json` lists `win-x64` and `mac-arm64`
> (Windows entry unchanged). Every task of the 16 October handoff is done: the 22 Mac corrections (`9aeda0a`, Tab
> follow-ups `71f0b5d`, `179a4d8`), F23 (`d910ae6`), F24 (`ea7a549`), F27 (`7bfffdd`), F33 (`2f1786e`), the smaller
> findings (commits of 16–17 October), the Windows records, and the website's Mac download (`b0cef83`, 17 October).
> Old task 5 (a Windows equivalent of `macos/release/share_build.sh`) is needed only if the owner asks. New tasks
> below.

## Ground rules

- Pull before you start, push when you finish. Never create a new folder (worktree, copy, clone) for a
  piece of work: use a branch in `OMR_launch` and merge it back.
- `macos/` belongs to the Mac side and arrives through git. Do not edit it on Windows (`.gitignore`
  already ignores `macos/dist/`, `macos/build/` and the Access helper's build folders). The 1.1
  PyInstaller files now live in `macos/legacy_pyinstaller/`.
- Do not change `APP_VERSION`, publish releases or deploy the website without the owner's instruction.
- Do not touch the Mac's release entry in the feed by hand: a release's `release.json` lists `win-x64` and
  `mac-arm64`; the Mac build keeps the Windows entry byte for byte (`macos/release/feed.py`).

## Tasks after the Mac 2.1.0 release, in order

1. **Website: the Mac download to 2.1.0 (only on the owner's go).** In `website/config.json` set
   ```json
   "MAC_DOWNLOAD_URL": "https://github.com/SiddiumCore/CRATOR-releases/releases/download/v2.1.0/CRATOR-2.1.0-mac-arm64.zip",
   "MAC_DOWNLOAD_SHA256": "08bf647ae882bc75c4806b806259fb09e0a7cfe2c2e43e9f4e69d3db6d51cb49"
   ```
   then build and deploy the website as usual (`Publish-CRATOR.ps1` switches only the Windows link) and check the
   live Download page: the Mac card links the 2.1.0 ZIP and shows this SHA-256, and the download's SHA-256 matches.
   Until then the site offers the Mac 2.0.0 ZIP (still a valid, signed release). (Sections 2 to 5 of
   `macos/WEBSITE.md` were applied in `b0cef83`; per Mac release only these two values change.)
2. **`mac_updates.md`:** copy the "Mac evidence" of `macos/PARITY.md` (section "OMR CRATOR 2.1.0 for macOS") into
   the "Completion evidence" of CHG-20261016-01 to CHG-20261025-03, set their status to "Verified on the Mac
   (26 October 2026), awaiting the owner's acceptance", and move the sync point to the Mac 2.1.0 baseline (`launch`
   with `541c77c`). The items list what was not run on the Mac; keep those notes.
3. **Records:** `Current_Progress.md` (the header lines and "Current release state" still say "Mac 2.1.0
   pending") and the Status Dashboard "Windows 2.1.0" section: Mac 2.1.0 published 26 October 2026, 02:57 IST,
   `CRATOR-2.1.0-mac-arm64.zip` = `CRATOR-macOS-arm64.zip`, 268,893,710 bytes, SHA-256
   `08bf647ae882bc75c4806b806259fb09e0a7cfe2c2e43e9f4e69d3db6d51cb49`, from build
   `2.1.0-541c77c-20261025T211119Z`, owner-signed with `rel-2026a`; checks in `macos/Mac_Progress.md` section 9.
4. **FINDINGS F37** (small, for the owner to decide): since F2 the Mac fingerprint reads `diskutil` twice, about
   0.2 s more per app, batch and grading-worker start (never per sheet).

## Afterwards

Every later Windows change that a Mac user would notice goes into `mac_updates.md` as before. The Mac side then
pulls, rebuilds and re-runs its gates (`macos/README.md`, "Updating the Mac app after Windows changes"). A Windows
release that changes shared code needs a Mac build of the same version: Windows publishes first, the release stays
mutable until the Mac adds its files and the re-signed feed (`macos/PACKAGING.md` section 5).
