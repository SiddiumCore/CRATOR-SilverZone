---
type: governance
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-16
tags: [crator, governance/rules]
---

# Owner rules and definition of done

## Non-negotiable working rules

- **One project folder, synced through GitHub (owner, 16 October 2026).** The whole project lives in one
  folder, `OMR_launch` (Windows `D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch`, Mac
  `~/Documents/OMR_CRATOR_GENERIC_MODE/OMR_launch`), a complete git repository whose remote is the private
  `https://github.com/SiddiumCore/OMR` (default branch `launch`; its old `main` and v1.x releases are left
  alone). Pull before starting work and push when done, on both computers. The old `OMR` and `OMR_site`
  folders are retired. Builds are not committed: they go to GitHub release files or stay in `dist/`.
- **Never create a new folder (worktree, copy or clone) for a piece of work.** Use a git branch in the same
  folder and merge it back; GitHub now carries everything between the computers.
- Things the owner keeps local only (never committed): `Motion_as_kit/` (Mac), `gemini_config.json`,
  `outputs/`, `.obsidian/` and other ignored files.
- Implement and test requested source work, but do not build a release EXE, app, or ZIP unless explicitly requested.
- Run bounded [[Knowledge/CRATOR/04_Runbooks/Safe Cleanup|safe cleanup]] before every requested build. Preserve the previous known-good release until the replacement passes.
- Do not delete uncertain files. Present a review list to the owner instead.
- Every release handoff must include exact GitHub tag, asset names, upload steps, Pages steps when relevant, and platform-specific first-run/update notes.
- Every UI source change requires `npm run build` and complete `web/dist` → `docs` synchronization. Hashed assets move as a set.
- Any change to a screen, button, option, label, shortcut or message updates its in-app Guide chapter (and its screenshot, captured with synthetic demo data only) in the same change ([[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]]).
- Real student data never appears in documentation, Guide screenshots or demo data; screenshots use the synthetic `tools/guide` demo (the drawer chapter uses the blurred EBSR test fixture).
- Do not reveal, print, log, hash-with-value, or copy a Gemini secret into documentation.
- No Windows package contains a Gemini key (owner, 17 October 2026, keeping 2.0 as built): the release build, the
  installer builder and the updater refuse a `gemini_config.json` ([[Knowledge/CRATOR/05_Decisions/ADR-026 - Release Build and Tamper Check|ADR-026]]).
  Customers add their own key; an installed copy reads `%APPDATA%\CRATOR\settings\gemini_config.json`, which
  updates never touch. (Until 1.x every Windows ZIP carried the owner's key.)
- A Mac bundle has a blank seed and uses environment/Keychain credentials. Never copy the Windows/source key into the Mac artifact.
- OMR and Gemini remain independent, equal-priority processes. Do not lower Gemini CPU priority.
- Per-sheet Gemini failure leaves four blank contact fields but does not prevent final CSV/Access creation for successful OMR work.
- Preserve single-template `Main` behavior, marker calibration, CSV/Access schema, text identifiers, and current two-sheet baseline.
- Every shared Windows change is reviewed for Mac parity. Work that cannot be tested on Windows is documented in [[mac_updates]] with exact Mac tests.
- Do not restore continuous or unbounded browser log streaming. Keep progress
  and structured errors visible, preserve diagnostic files, and expose only the
  bounded on-demand recent-log view defined by [[Knowledge/CRATOR/05_Decisions/ADR-010 - Progress First UI and On Demand Logs|ADR-010]].

## Definition of done for source changes

- Scope and platform impact are understood.
- Focused tests and compilation pass; relevant negative/failure paths are exercised.
- Windows behavior is not silently changed by a Mac-only feature; platform guards are tested.
- Relevant vault notes, ADRs, or challenge records are updated without duplicating current facts.
- The Guide chapters (and screenshots) of every changed screen are updated; `node tools/guide/check_content.mjs` reports no problems.
- UI builds are synchronized when UI source changed.
- No release build is produced unless requested.

## Additional definition of done for a release

- Version is strictly newer and consistent in package metadata.
- Safe cleanup, source tests, build, archive audit, packaged smoke tests, and shutdown/port-release checks pass.
- No Windows package contains a Gemini config (the build and installer refuse one); Mac blank-seed/Keychain policy is verified.
- Both required platform assets are ready before publishing a shared stable tag, or the release explicitly remains unpublished.
- Exact hashes, sizes, validation evidence, and GitHub instructions are recorded.
- Actual-Mac claims come only from a Mac run, never inference from Windows.
