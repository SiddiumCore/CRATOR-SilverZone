# CRATOR macOS parity queue

Status (26 October 2026): **the owner accepted the Mac verification of every item through CHG-20261025-03**
(verified in the published Mac 2.1.0 on 26 October 2026, item by item in `macos/PARITY.md`, full record in
`macos/Mac_Progress.md`; owner: "I accept the Mac verification of these items"); those items are cleared from this
file. Their last text, with the Mac evidence copied in, is commit `5666844`. Earlier: every item through
CHG-20261013-06 was accepted on 17 October 2026 (Mac 2.0.0).

Not run on the Mac for the items accepted on 26 October 2026 (from `macos/PARITY.md`; check them when a release
touches the same code):
- CHG-20261017-01: a `crator` engine warning line in `CRATOR.log` was not checked separately.
- CHG-20261017-02: a pending demo seal across the upgrade (needs an offline demo); "a different Mac never opens the
  state" (one Mac; the shared test passes).
- CHG-20261017-03: by hand, Option-Tab in Safari and Cmd+S right after typing in both editors.
- CHG-20261017-04: Stop during a 9-worker batch (the `lifecycle` gate stops a 6-worker batch: 0 processes left).
- CHG-20261025-01: E4's warning (on macOS a file open elsewhere does not block replacing it).

This file records shared or Windows-side changes that still need replication
and verification on a real Apple-silicon Mac. Items stay until the owner accepts
the actual-Mac verification; then fold the lasting lesson into the knowledge
vault, update `macos/Mac_Progress.md`, and reset the item.

Never copy the Windows root `gemini_config.json` into a Mac bundle. The Mac seed
must remain exactly `{"gemini_api_key": ""}`, and credentials must use
environment variables or the macOS login Keychain.

Overview of the October work: [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]].
Almost everything is shared Python/TypeScript; the Mac work is packaging,
process handling and verification.

## Sync point and how to bring the source to the Mac

- Mac baseline: `launch` `541c77c` (the shared source of `25d2a5a` plus the Mac commits `6970acc` and `541c77c`), the
  source of the Mac 2.1.0 files in the public v2.1.0 (published 26 October 2026, 02:57 IST, build
  `2.1.0-541c77c-20261025T211119Z`; `macos/Mac_Progress.md` section 9). Previous baseline: `a3ca2e2` (Mac 2.0.0).
- Sync (since 16 October 2026): both computers work in `OMR_launch`, a complete git repository with the private
  remote `https://github.com/SiddiumCore/OMR`; pull before work, push after
  ([[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]]). Never copy the working folder
  between the computers: it carries git-ignored local files such as the root `gemini_config.json`
  ([[Knowledge/CRATOR/07_Reference/Workspace and Local Files|Workspace and Local Files]]).
- Version: 2.1.0 is published for both platforms in one GitHub release v2.1.0 (Windows 26 October 2026, 00:01 IST;
  Mac 26 October 2026, 02:57 IST). New items are for the next release; a Windows release that changes shared code
  needs a Mac build of the same version before both are announced.
- On the Mac after pulling Windows changes: `macos/README.md`, "Updating the Mac app after Windows changes"; then
  record the completion evidence per item.
- Windows changes after `541c77c` without Mac impact (no item needed): the website's Mac download values (2.1.0) and
  the release records, 26 October 2026. (After `a3ca2e2`: `b4570f5`, `562a241`, the merges `c87ddbc` and `9e98997`.)

No open items (26 October 2026). Add the next Windows change that a Mac user would notice with the template below.

## Empty item template

```markdown
## CHG-YYYYMMDD-01 — Short title

- Status: Pending Mac replication
- Windows/shared change:
- Behavioral contract:
- Why it changed:
- Shared files changed:
- Windows-only files changed:
- Mac files likely affected:
- Exact symbols/logic to merge:
- Platform guards required:
- UI/docs/release impact:
- Mac commands and tests:
- Expected results:
- Risks and rollback:
- Completion evidence:
```
