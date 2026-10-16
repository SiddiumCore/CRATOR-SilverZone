---
type: status
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-16
tags: [crator, status/current]
---

# Status dashboard

For exact published artifacts and hashes, use [[Current_Progress]] and [[macos/Mac_Progress|Mac Progress]]. This note summarizes the source direction without pretending pending work is released.

## macOS 2.0.0 (16 October 2026)

- **OMR CRATOR 2.0.0 for Mac** (Apple silicon, macOS 14+) is built from `launch` `b30ee06`, the same source as
  the published Windows 2.0.0: Nuitka payload, native launcher, signed tamper check, encrypted models, hardened
  runtime ([[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]]).
- Verified on the built app: 14 Mac gates (licensing, demo, tamper, speed 10,476 sheets/min vs 7,513 from
  source, identical reading on 1,023 sheets, Quit stops every worker, Keychain, signed update download, UI
  corrections in WebKit and Chromium), 10,695 shared + Mac tests, five UI campaigns, and the owner's 990
  EBSR/RBSR sheets at 99.9 % agreement with 1.1 when each print variant has its template
  ([[macos/Mac_Progress|Mac Progress]]).
- **Published 16 October 2026:** the owner signed it; `CRATOR-2.0.0-mac-arm64.zip` (= `CRATOR-macOS-arm64.zip`,
  SHA-256 `361fa12f…507cd00e`) is in the public v2.0.0 with the re-signed two-platform `release.json`.
  Still to do: the website's Mac button (`macos/WEBSITE.md`).
- Open: not notarized (users click "Open Anyway" once); a real Gemini key, the native folder chooser,
  Finder actions and folder-access prompts still need one manual check on the Mac.
- Shared-code findings for Windows, most important first: F15 (Mac licence requests, corrected in the Mac
  build), F23/F24 (two reading-accuracy cases), F27 (Question Analysis with an empty set), F33 (bulk Undo):
  `macos/FINDINGS.md`, `macos/WINDOWS_HANDOFF.md`.

## Generic platform (source: 3 October 2026, owner review rounds 2 and 3 on 4 October 2026)

- Implemented and tested on Windows in source: template library, drawer,
  designer and printing, zone codes and ICR (boxed CNN + offline PP-OCR
  handwriting, Gemini kept), review with zoom-to-field, evaluation with PDF
  analysis, calibration on sample sheets, hybrid runner (measured 3,740
  sheets/min with 8 workers and 4,753 with 20 on the i7-14700K, round 3).
  Map: [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]].
- Owner review round 2 (`624f3e3` source, `4875fa6` UI build): Photoshop-style
  drawer/designer workspace, lock in place, "Use defaults", instant edits,
  Results bulk actions, EBSR drawer vision, zones outside the marker frame.
- Owner review round 3 (`c6863d7` source, `4504a90` UI build): in-app Guide
  ([[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020]]), review
  reasons, handwriting Read/Continue/Retry/Read again with partial results kept
  on Stop, Evaluate output folder, designer marker-area rules.
- Round 3 verification: `tests/` 674 collected (671 passed, 1 Windows symlink
  skip, 2 documented drawer xfails), `src/tests` 16 known legacy failures, `tsc`
  clean, `web/dist` = `docs`. Gates: [[Knowledge/CRATOR/04_Runbooks/Test and Release Gates|Test and Release Gates]].
- Light marks setting (`b758214`, [[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019]]):
  Standard / Sensitive / Very sensitive per template; higher levels only fill
  blanks and flag each one; Standard reads exactly as before. `tests/` 687
  collected (684 passed, 1 skip, 2 xfails).
- Owner review round 4 (`f307b36` source, `2d3be16` UI build, 5 October 2026):
  checked sheets ([[Knowledge/CRATOR/05_Decisions/ADR-021 - Checked Sheets|ADR-021]]),
  packaged self-test and the reportlab barcode bundling fix, ICR review reasons and
  expected values ([[Knowledge/CRATOR/05_Decisions/ADR-022 - Boxed ICR Review Rule|ADR-022]]),
  offline-first handwriting with AI optional
  ([[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]]),
  Process screen performance modes, guide Esc, attribution clean-up. `tests/` 780
  collected (777 passed, 1 skip, 2 xfails).
- **CRATOR's own sheet engine** (`9d48479`, 7 October 2026, source only,
  [[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]]): the
  OMRChecker-derived engine is replaced by `src/engine` with identical results on
  6,886 sheets and 1.7–2.3× the reading speed (400 Olympiad sheets 8,848/min
  and the owner's 1,289 scans 11,546/min with 24 workers). No OMRChecker code or
  files ship, so the MIT notice is gone from the product; `src/tests` and the
  legacy command-line pipeline were removed. Mac checks: [[mac_updates]]
  CHG-20261007-04.
- **Ink only inside the printed ring** (`fbe8aa8` source, `df37942` UI build, 12 October
  2026, [[Knowledge/CRATOR/05_Decisions/ADR-027 - Ink Inside the Printed Ring|ADR-027]]): the
  centre-ink and Light marks looks no longer count the printed outline (drawn templates'
  1.44x boxes reached it: up to 63 of 256 blank questions read on synthetic pink rings, 47
  outline reads at Very sensitive on the owner's 1,289 scans, now 0 and removed); bubble size
  edits in the drawer keep the centre. Checked on other sheet designs the same day; finder
  corrections `c7d87d0`, `8bc047a` (dense grids). Mac checks: [[mac_updates]] CHG-20261012-01.
- **Second mark setting** (`8e7ff4e` source, `627027b` UI build, merged `a769ba7`, 13 October 2026, [[Knowledge/CRATOR/05_Decisions/ADR-030 - Second Mark Setting|ADR-030]]):
  Process screen "How marks are read": Ignore it / Flag if strong (default, unchanged) / Always flag, with
  example images. Owner's 1,289 scans: default identical at all three levels; Ignore resolved 7 double marks,
  all correct, and flags crossed-out fills; Always flags 218 (Standard) / 722 (Very sensitive) real second
  marks. Mac checks: [[mac_updates]] CHG-20261013-03.
- **v1.2.0 Windows candidate** rebuilt and smoke-tested locally on 5 October 2026
  with round 4 (`dist/CRATOR.zip` 310,290,524 bytes, SHA-256 `07EC7360…C898D494`;
  packaged self-tests ok; packaged speed 5,392/min on the owner's 1,289 scans; full
  record in [[Current_Progress]]). Not published: the Mac v1.2.0 package needs the
  parity queue first.
- Mac parity: every [[mac_updates]] item through CHG-20261013-06 was verified on the 2.0.0 Mac app on
  15 October 2026 (item by item in `macos/PARITY.md`); see "macOS 2.0.0" above.

## Current product baseline

- Shared release-candidate version is `1.1.2`; the public latest remains
  `v1.1.1` until both platform assets are published.
- The Windows `v1.1.2` candidate passed source and packaged gates. Its fixed-name
  ZIP is 212,365,195 bytes with SHA-256
  `78C0204969EBD21B4389819B10E0A39FB93AE125EF49906D1234FD831F68D739`.
- The Mac `v1.1.2` candidate also passed its actual-Mac source, bundle, and
  packaged gates. Its stable ZIP is 153,249,402 bytes with SHA-256
  `F886AEDDCF845A5D4D1E121A6BB9233B98EFA41969FADEA7976FCC4F5CE9E8DE`.
- Windows has an automatic manifest-based updater with verified staged installation and rollback.
- macOS has an assisted updater: verified download/checking followed by manual replacement of `CRATOR.app`. Automatic bundle replacement is not claimed.
- Shared source now contains the full Mac portability layer rather than keeping newer behavior only in a Mac snapshot.
- Normal OMR startup uses lazy Matplotlib loading; level-6 diagnostics still load plotting on demand.
- The published website now provides working direct Windows and Apple Silicon Mac download buttons.
- Canonical Mac release asset name is `CRATOR-macOS-arm64.zip` for a stable latest-release URL.
- The byte-identical stable-name v1.1.1 Mac ZIP is attached to the current
  GitHub Release and the owner verified the website download.
- The merged source passed the local Apple-silicon functional gate: 131 focused
  tests passed, packaged one/multiple-worker OMR and Access output matched, and
  lifecycle, cancellation, Keychain CRUD, templates, Finder filtering, JPG,
  lazy diagnostics, updater guards, and bundle verification passed.
- The release-candidate source uses a progress-first UI: logs are not continuously
  streamed/buffered, and the user requests a bounded 20-line snapshot only for
  troubleshooting. Browser network behavior passed on Mac. `web/dist` and
  `docs` are byte-identical; the complete Pages build still needs uploading.

## Verification boundary

- Windows tests can validate imports, platform guards, UI production build, API behavior, and Windows packages.
- The Mac 2.0.0 app is arm64-only, needs macOS 14, and is ad-hoc signed with the hardened runtime: Gatekeeper
  asks once ("Open Anyway"); there is no notarization ticket until a Developer ID exists. Disclosed, not passed.
- The available Gemini credential returned `API_KEY_INVALID`; partial-failure,
  checkpoint, concurrency, and final-output behavior passed, but a successful
  live-provider extraction is not claimed.
- Mac 2.0 keeps the licence key in the Keychain through `/usr/bin/security` (an Apple tool, so app updates never
  re-ask for it); an AI key saved by an older CRATOR may ask once ("Always Allow") after the app is replaced.
- The Mac 2.0 assisted updater downloaded and verified a newer version from a signed TEST feed (updates gate);
  replacing the app in Applications stays a user step.
- The owner accepted the shared Mac implementation of 17 September and both
  `v1.1.2` candidates passed; that queue was reset. The October generic-platform
  items listed above are pending in [[mac_updates]]. Detailed Mac verification
  remains in [[macos/Mac_Progress|Mac Progress]].

## Watch items

- Keep Windows key policy unchanged while supporting Mac Keychain APIs.
- Keep the Mac template-folder route unavailable on Windows.
- Do not publish a shared latest tag until the intended Windows and Mac assets for that tag are present.
- Rebuild and synchronize `web/dist` and `docs` after every UI change.
- Upload both verified fixed-name `v1.1.2` assets together. Record the known
  live-Gemini, Developer-ID/notarization, Gatekeeper, Keychain-replacement, and
  post-publication assisted-update limitations truthfully; do not reopen
  completed implementation work merely because those distribution capabilities
  are not available.
- No `v1.1.2` release asset or Pages update has been uploaded yet.
