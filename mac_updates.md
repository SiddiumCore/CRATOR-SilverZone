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

## CHG-20261026-01: The Mac identity reads run at the same time (FINDINGS F37)

- Status: Pending Mac verification. In the shared source for the next release; commit in the git log of
  `src/licensing/fingerprint.py` (26 October 2026).
- Windows/shared change: `src/licensing/fingerprint.fingerprint()` on macOS runs its three reads (`ioreg`,
  `diskutil info /System/Volumes/Data`, `diskutil info /`) at the same time in a small thread pool instead of one
  after another. Owner's decision, 26 October 2026: "1. a" (run the two diskutil calls at the same time).
- Behavioral contract: the same commands, the same 5 s timeout, the same handling of a failed read (that part stays
  empty) and the same order of applying the results, so the fingerprint and the previous disk part are unchanged.
  Reading speed is not affected (the fingerprint is never read per sheet).
- Why it changed: F37 measured on the M1 Pro (median of 5): `ioreg` 17 ms, Data 210 ms, `/` 161 ms, about 390 ms
  per agent, runner and grading-worker start; at the same time it is the slowest read, about 210 ms. With these
  timings replayed on Windows (mocked commands): 421 ms before, 220 ms after, the same fingerprint.
- Shared files changed: `src/licensing/fingerprint.py`, `tests/test_licence_primitives.py`
  (`test_mac_identity_reads_run_at_the_same_time_with_unchanged_results`: the three reads must all be running at
  once, with each one failing in turn; it fails on the old code).
- Windows-only files changed: none (the Windows branch is untouched).
- Mac files likely affected: none in `macos/`; the next Mac build picks it up. `macos/FINDINGS.md` F37 can be marked
  adopted by the Mac side.
- Exact symbols/logic to merge: the `darwin` branch of `fingerprint()` (`reads`, `read()`, `ThreadPoolExecutor`).
- Platform guards required: none beyond the existing `sys.platform == "darwin"` branch.
- UI/docs/release impact: none visible except the licence check finishing about 0.2 s sooner at start-up.
- Mac commands and tests: `macos/run_tests.sh` (full suite); time `fingerprint()` on the built app as F37 did
  (median of 5); start the 2.1.0 TEST app and the new build on the same data and check that the licence stays
  `ok` and that the state is not re-signed again; the Mac gates that wait for the licence after start-up.
- Expected results: the full suite passes; `fingerprint()` about 0.2 s instead of about 0.4 s; identical `fp` and
  `previous` values before and after on the same Mac.
- Risks and rollback: low. A thread pool inside the agent, the runner and each grading worker for under a second;
  rollback is the previous loop (the git history of `fingerprint.py`).
- Completion evidence:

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
