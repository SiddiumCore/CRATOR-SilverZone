---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-10-27
tags: [crator, decision/adr, edition, licensing, updater, output]
---

# ADR-039: The in-house (SilverZone) edition is a separate project

- Status: accepted and in source on 27 October 2026 (owner's brief and answers of 27 October 2026); not built yet.
- Date: 2026-10-27
- Platforms: Windows (no Mac build of this edition is planned)

## Context

The owner copied the product folder to `D:\AI_Models\OMR_SILVERZONE\OMR_launch` to customise CRATOR for SilverZone's
own use. Owner, 27 October 2026: "This is a branch off program from the main program, and this program exist only for
the personal use ... inhouse use only ... This is a seperate project and only this copy of this will remain for this
project." And: "When this program's exe will be made, it will contain no key, it will work unlimited for the PCs its
in." He chose a private repository with its own update feed ("New private repo + own update feed") and asked for an
**Error** column: a sheet that goes to people is "marked one and all the answers of that sheet will be left blank".
He chose which sheets those are: "Unreadable + no markers + alignment unsure".

When copied, the folder's git remote still pointed at the product repository `SiddiumCore/OMR`, and an installed build
would have taken updates from the product feed `SiddiumCore/CRATOR-releases`, replacing this edition.

## Decision

- **Repository.** The link to `SiddiumCore/OMR` is removed. The folder's `origin` is the private
  `https://github.com/SiddiumCore/CRATOR-SilverZone` (created 27 October 2026, branch `launch`). Nothing from this
  folder goes to `SiddiumCore/OMR`, `SiddiumCore/CRATOR-releases` or the website.
- **No licence.** The production build writes `LICENSING = "off"` (`tools/nuitka/release_build.py`): no key, no
  activation, no demo limits, no usage statistics or crash reports sent anywhere, and no tamper check (it is part of
  licensing; the agent reports `integrity: "disabled"`, which `tools/nuitka/smoke_release.py` accepts). Settings >
  Licence says *In-house edition: no licence needed*. Test builds still enforce licensing, as the release gates expect.
- **Own update feed.** The updater reads `https://github.com/SiddiumCore/CRATOR-SilverZone/releases/latest/download`
  (`agent/updater.py`), with the same signed `release.json` (release key `rel-2026a`). The repository is private, so
  PCs can update only while the owner makes it public; `build/nuitka/Publish-CRATOR.ps1` uploads there, checks the
  upload through the signed-in GitHub CLI and prints the public/private steps. The app's manual-download links point
  there too. Without a licence the updater treats every signed newer release as covered (licence state `dev`).
- **Error column.** Result files (CSV, Excel, Access, Export selected) have `Error` after the template's columns:
  `1` for a sheet with status *error*, else `0` (a number in Excel). An Error row leaves every bubble column blank
  (`fields.answer_columns`: every output column that is not a zone's); barcodes, ICR and handwriting stay so the sheet
  can be found. Column positions of the template's own columns are unchanged.
- **Which sheets are errors.** Unreadable image, corner markers not found (or refused frame, ADR-035), and now also
  *alignment unsure* (`frame_check` flag): the runner gives such a sheet status *error* while keeping its read
  answers in the run record for the reviewer. A reviewer's verify or edit resolves an error sheet (as before), after
  which `Error` is `0` and the answers are exported.
- **Answers decided by the program.** Every bubble answer is decided by the team's policy without review flags:
  Second mark **Decide**, the default of this edition ([[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]]).

## Alternatives considered

- Leave the remote and push to `SiddiumCore/OMR` on a branch: rejected by the owner (separate project).
- Local git only: offered; the owner preferred the private repository.
- Updater off: offered; the owner preferred his own feed, made public only while PCs update.
- `Error` blank instead of `0` for good sheets: `0` chosen so ERP filters and imports see a value on every row.
- Blanking answers in the run record itself: rejected; the reviewer would have to type 50 answers instead of checking
  the reading.

## Consequences and risks

- The edition and the product share app identity (`crator-omr`) and data folders (`%APPDATA%\CRATOR`,
  `%LOCALAPPDATA%\CRATOR`): installed on the same PC, one replaces the other.
- No tamper check: a damaged install is not refused. Re-install from the release.
- The product's later fixes reach this edition only by hand (no remote to the product repository).
- Version numbers are this edition's own; pick one newer than any product version installed on the company PCs.

## Invariants

- No build of this edition contains a licence key, a Gemini key (ADR-026) or the product feed address.
- `Error` is `1` exactly when the exported sheet's status is *error*; its bubble answers are then blank.
- The template's own columns keep their order and positions.

## Validation

- `tests/test_decide_policy.py`: Error column in CSV and Excel (numeric), blanking, codes kept, fallback without
  template columns; `answer_columns` of olympiad-50. Full suite: see [[Current_Progress]].
- GitHub: `gh repo view SiddiumCore/CRATOR-SilverZone` reports `PRIVATE`, default branch `launch` (27 October 2026).

## Related code and notes

`tools/nuitka/release_build.py`, `tools/nuitka/smoke_release.py`, `agent/updater.py`, `build/nuitka/Publish-CRATOR.ps1`,
`licensing/tools/sign_release.py`, `src/generic/export.py`, `src/generic/runner.py`, `src/generic/runstore.py`,
`src/generic/fields.py`, `web/src/App.tsx`, `web/src/components/Updater.tsx`, `web/src/components/Licence.tsx`,
`web/src/pages/ResultsPage.tsx`; [[Knowledge/CRATOR/02_Product/Output Data Contract|Output Data Contract]],
[[Knowledge/CRATOR/03_Architecture/Updater Architecture|Updater Architecture]],
[[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]].
