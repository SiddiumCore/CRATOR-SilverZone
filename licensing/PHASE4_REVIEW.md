# Phase 4 independent review — 9 October 2026

Worktree: `D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch`; branch `launch`; baseline `028a692`.
Changes are uncommitted. No commit, push, login, deployment, production key or external API was used.
All scans were synthetic repository samples. The owner's main checkout and running port 5757 were left alone.

The requested UI fixes are complete. Three additional defects were reproduced and fixed:
one privacy validation gap, duplicate acceptance on renewal retries, and counts lost by the Close action.
The final attacks found no private scan values, names or paths in daily files, previews or captured uploads.

## Findings: severity, proof and fix

| Finding | Severity | Proof before the fix | Fix and verification |
| --- | --- | --- | --- |
| P4-01: a relative account path passed as a time zone | High: privacy | `Users/WindowsUser_TEST` satisfied the time-zone pattern. The telemetry route returned 200 for an activated synthetic install instead of 400. The same pattern also allowed the client computer-facts normalizer to retain it. See `phase4_review_worker_before_TEST.log`. | The shared schema now enumerates 555 known time-zone names. The native normalizer checks that enumeration and falls back to UTC. Python and Worker regression tests reject the user path; legitimate Windows mappings and the shared maximal fixture still pass. |
| P4-02: a renewal retry duplicated an agreement | Medium: audit correctness | One activation plus two concurrent renewals carrying the identical new agreement produced three acceptance rows, where two were expected. See the same before-fix Worker log. | Renewal uses an atomic, indexed `INSERT ... SELECT ... WHERE NOT EXISTS` keyed by PC/install, versions, institution and client acceptance time. Activation history remains append-only. Concurrent identical renewals now leave one new row. Distinct agreement times still create history. |
| P4-03: normal Close bypassed the exit flush | Medium: lost statistics | `/shutdown` calls `os._exit`, bypassing the FastAPI shutdown handler where the forced flush lived. The new test observed 10 saved sheets immediately before exit after recording 15. See `phase4_review_exit_before_TEST.log`. | Move licence cleanup and the forced flush into the shared shutdown cleanup, after batch watchers have joined. Both normal shutdown and `/shutdown` pass. The latter observes 15 saved sheets before the simulated process exit. |
| UI-a: updates looked like a single radio choice | Low: usability | The original `BubbleCheck` drew a round control. Its underlying input was already a checkbox; a one-way radio-input defect was not present in this HEAD. | Replace it with the same native checkbox/switch presentation used for statistics. Browser tests turn it on and off. IT policy forces checked/disabled and the required explanatory text, even when the separate user preference is false. |
| UI-b: privacy summary was hard to scan | Low: clarity | Six distinct network uses were combined into one dense paragraph. | Bold the requested first sentence and give the six uses separate bullets. Use “confirmation code” and “computer details”; mirror the plain wording in Guide chapter 15. Browser checks verify the bold sentence and six bullets. |
| UI-c: duplicate activation policy link | Low: clutter | Activation had an extra policy button below the local-data assurance, in addition to its agreement link. | Remove the standalone button. Browser checks find exactly one Privacy policy link in the activation dialog and still open the linked Terms. |

## Attack results

| Attack | Evidence and outcome |
| --- | --- |
| Full batches through fake HTTP and real `wrangler dev` | Three complete one-sheet batches per transport using `samples/community/UPSC-mock/scan-angles/angle-1.jpg` and its repository template. All six completed and their results were readable. |
| Hostile names in input, output, scan filenames and template names | ASCII student/school/account markers; Hindi; Tamil; Chinese; accented names; spaces; apostrophes; emoji. Template names also include double quotes. Results were edited to contain the same markers. None appeared in queued daily JSON or previews. |
| Agent exception messages containing names and full paths | Force `OSError` in the actual agent launch boundary. The local API visibly contained the synthetic error marker, proving the message existed; statistics contained only safe exception metadata. |
| Runner exception messages containing names and full paths | A real child runs `main.py` with the runner function made to raise `RuntimeError` containing all markers. Its local `run.log` contains the message and the agent records a failed batch. The message never enters statistics. |
| Exact upload bytes | A loopback capture receives the actual client HTTP body, replies as the fake server or forwards it unchanged to real local `wrangler dev`. Each capture equals the preview byte for byte: 2,594 bytes. Local D1 contains the same report. Each report has 3 read sheets, 3 finished batches and 2 failed batches. |
| Daily files, preview and upload leak assertions | Check both literal and JSON-escaped private markers, the actual synthetic root path, Windows user marker, any drive path and any backslash. All absent. Captures: `fake_queued_TEST.json`, `fake_request_TEST.json`, `worker_queued_TEST.json`, `worker_request_TEST.json`. |
| Agent usage injection and repetition | Six hostile payload shapes, three repetitions each: unknown ids, a Windows path, 20,000 characters, an object, a list and null. Guide refuses each with 400. Heartbeat/crash ignore the bodies; heartbeat records one visible minute and crash records fixed metadata. No free-form field or guide id is stored. |
| Worker injection into every report string | 36 string locations in the maximal report, each attacked with three Windows/POSIX/non-ASCII paths: 108 refusals. Nine report objects also receive private extra-property names. All return 400 without echoing the injected property or storing telemetry. Relative account-path time zones and trailing control characters are also refused. |
| Statistics required for demo | UI displays “Required during the demo” with no switch. Direct API refuses disabling it. Existing recorder tests also cover disabled licensing. |
| Paid statistics disabled and re-enabled | Disabling removes buffered events and every queued JSON file. Counters, measurements, guide, heartbeat and crash events record nothing while off. Re-enabling starts with 7 newly recorded sheets rather than the old 123 or disabled 999; old guide/crash data is absent. |
| Activation without agreement or institution | UI starts unticked and disabled; valid key alone and spaces-only institution remain disabled. App API without the terms object is refused before any server call. Offline-link creation has the same gate. |
| Invalid institutions and mismatched versions | Empty/spaces-only, 121 characters, NUL, newline and C1 control characters are refused by the app API and Worker parser. UI limits input to 120 UTF-16 units. App activation and offline link reject validly formatted Terms/Privacy versions differing from the bundle. |
| Raised bundled `acceptance` version | Use an isolated copy of bundled legal texts: first raise the text version without the acceptance threshold, then raise the threshold to that version. Existing consent initially permits scanning, then blocks it. Results remain available. New consent restores scanning and appears in exactly one of two renewals. Canonical legal text is unchanged. |
| Acceptance storage and retries | Actual local Worker activation/renewal stores the institution, both policy versions and client/server times. Concurrent retry test confirms one row per renewal agreement. |
| Tampered local acceptance | Existing HMAC test modifies `state.json` consent; load discards the claim and requires agreement. No real registry or clock is changed. |
| Offline QR agreement | The real app API’s decoded URL fragment retains the exact agreement. Browser displays the QR and confirms all fragment terms match the submitted object. Website fragment/parser tests pass. |
| Admin detail, export, old clients | Worker tests verify stored rows in detail and JSON/CSV exports and null acceptance for older clients. Real admin UI renders the history, displays “Not recorded” in the old-client history/seat, and downloads checked JSON/CSV exports. |
| Close-time persistence | Force a normal throttled flush to refuse the most recent counts, then invoke actual `/shutdown` with a simulated process-exit function. Counts are on disk before exit. Existing forced-flush test also covers two pending UTC days. |

Institution and acceptance time intentionally travel in the separate activation/renewal request, as disclosed.
They never enter the daily report. The Worker intentionally accepts optional or older consent versions on the wire
for older clients; the current app enforces its bundled versions before activation or re-agreement.

## Tests and artifacts

Final JUnit totals: **1,663 collected = 1,653 passed + 8 skipped + 2 expected failures**;
**0 failures, 0 errors**; **379.378 seconds**. Native pytest exit code: **0**.
Seven skips are opt-in local Worker cases, all seven passed in the enabled focused run.
One skip needs Windows directory-symlink privilege. The two expected failures are existing
sample-detection limits for a bracket-bubble sheet and a phone photo. No failing test is waived.
The first whole-suite run had zero failures/errors; the full suite was restarted after the shutdown fix
so the final evidence includes the added Close-path regression and final Python implementation.

| Check | Command / result |
| --- | --- |
| Full Python | `C:\Users\Siddh\.conda\envs\omr\python.exe -m pytest -q --junitxml=phase4_review_full_TEST.xml` — **1,653 passed, 8 skipped, 2 xfailed; 0 failures/errors; exit 0**. |
| All focused privacy/acceptance attacks, including real Worker | `CRATOR_E2E_WORKER=1 python -m pytest tests/test_phase4_review.py tests/test_privacy_acceptance.py tests/test_usage.py tests/test_licence_worker_e2e.py -q -o addopts= --junitxml=phase4_review_attacks_TEST.xml` — **96 passed**, zero skips/failures/errors, 66.68 seconds. |
| Worker | In `licensing/worker/`: `npm.cmd test` — **492 Vitest tests passed across 10 files**, plus **40 Node deployment/Sheet tests passed**. Includes 40 new independent Worker cases. |
| Worker types | `npm.cmd run typecheck` — passed. |
| App dependencies/build | In `web/`: `npm.cmd ci --offline --no-audit --no-fund`, `npm.cmd run build` — passed. No npm test script exists in this package. Dist rebuilt; not copied into docs. |
| Website offline-link compatibility | In `website/`: `npm.cmd test` — **10 passed**. |
| Guide checker | `node tools/guide/check_content.mjs` — **16 chapters, 630 ids, 71 Guide screenshots**, no problems. |
| Readability lint | `python -m pytest -q tests/test_demo_review.py::test_licensing_code_lines_are_readable -o addopts= --junitxml=phase4_review_readability_TEST.xml` — **1 passed**. |
| Whitespace/CRLF | `git -c core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol diff --check` plus byte-level comparison of changed tracked files against HEAD — no violations. `agent/app.py` retains CRLF; new source files are LF. |
| App browser | `node tools/licensing/browser_phase4_TEST.cjs <p4_review>` — four light/dark and size combinations; **48 screenshots**, zero page errors. |
| Admin browser | `node tools/licensing/browser_phase4_admin_TEST.cjs <p4_review>` — **156 checked assertions/boundaries**, **12 screenshots**, zero page errors. |

Screenshots and copies of machine-readable evidence:
`C:\Users\Siddh\AppData\Local\Temp\claude\d--AI-Models-OMR-CRATOR-GENERIC-MODE-OMR\c5a55591-4a37-4fb2-b911-35d9d12f0e9a\scratchpad\codex\p4_review\`.
There are **60 PNG screenshots**, at **1440×900** and **1280×720**, in both **light** and **dark**.
Scenes include activation, offline QR, privacy, statistics JSON, all four legal pages, demo privacy,
re-agreement, updates on/off and locked IT policy, admin consent history, old clients and export.
Representative screenshots were also visually inspected for readable content and fitting controls.

Final fake request SHA-256: `bf453c658a7d12d68b125cc3802d75e3e860d145212034bc7ca8ba5f19a7f4f6`.
Final Worker request SHA-256: `ffe1e5fc3f1ee77bbf611c0a4d0c2f613d327fa0f390dd7c3bd58fa0195e7d05`.

## File inventory

- `agent/app.py`: flush statistics after tracked work stops on both graceful shutdown and the forced-exit Close path; preserve CRLF.
- `src/licensing/computer.py`: reject native time zones outside the shared enumeration.
- `licensing/schema/telemetry.v1.json`: add the static 555-name time-zone allowlist.
- `licensing/worker/src/acceptance.ts`: add atomic duplicate suppression for renewal agreements.
- `licensing/worker/src/public.ts`: enable duplicate suppression for renewal only.
- `licensing/worker/test/phase4.test.ts`: give the distinct renewal agreement its own acceptance time.
- `licensing/worker/test/phase4_review.test.ts`: path/extra-field injections and concurrent renewal-retry regressions.
- `licensing/CONTRACT.md`: document enumerated time zones and renewal retry semantics.
- `web/src/components/Updater.tsx`: accessible updates checkbox/switch and forced IT policy state/text.
- `web/src/components/Privacy.tsx`: bold local-data assurance and six short bullets.
- `web/src/components/Licence.tsx`: remove duplicate activation policy button.
- `web/src/guide/content/15-privacy.md`: mirror plain wording in the Guide.
- `tests/test_phase4_review.py`: synthetic full batches, actual HTTP capture/forwarding, API attacks, choices, consent and exit tests.
- `tools/licensing/browser_phase4_TEST.cjs`: activation/QR, privacy wording and updates-switch/browser regressions and screenshots.
- `tools/licensing/browser_phase4_admin_TEST.cjs`: render actual admin UI with synthetic replies and verify old clients/exports.
- `web/dist/index.html`: reference the rebuilt application bundle.
- `web/dist/assets/index-DE3vLiuw.js`: rebuilt application with the fixed screens.
- `web/dist/assets/GuidePage-KKCsBq0b.js`: rebuilt Guide content and its application imports.
- `web/dist/assets/index-BPVQqEE9.js`: remove the superseded application bundle.
- `web/dist/assets/GuidePage-DPW9lmYA.js`: remove the superseded Guide bundle.
- `licensing/PHASE4_REVIEW.md`: this review, attack matrix, proof and final validation counts.

## Deviations and remaining limits

- Windows forbids double quotes in filenames. Filesystem attacks use spaces, apostrophes and emoji; template names,
  edited values and exception messages also include literal double quotes.
- The new agreement retry guarantee deliberately improves on the previous report/contract, which allowed duplicate
  history rows after a lost response. Repeat activations still record history, as required.
- The time-zone enumeration was generated offline from the already installed `tzdata 2025.2`, filtered by the existing
  schema's IANA syntax. A newly introduced zone falls back to UTC until the bundled allowlist is updated.
- Browser API responses are synthetic. Server storage/acceptance behavior is separately checked in real local Worker/D1
  and Worker tests. Registry policy is simulated through explicit response/seam data; the machine's registry is untouched.
- Build reports the existing large-chunk warning. Existing OpenCV missing-file tests and openpyxl extension warnings
  are visible in the full-suite log. The final full command ran through cmd.exe to retain pytest's native exit code;
  PowerShell had marked redirected native warning output as an error despite a complete passing JUnit report.
- No performance benchmark was requested in this tester brief; no startup or per-sheet performance claim is made.
- All owned servers are stopped before completion. No unresolved privacy or acceptance defect was observed in these attacks.
- Final status also contains an unrelated untracked `Knowledge/CRATOR/03_Architecture/Release Build.md`, created during
  the review. It is outside this change inventory and was left untouched.
