# Claude fairness decisions applied

9 October 2026. Work stayed in **OMR_launch_web / launch-web**; only `legal/` and `website/` changed. No commit, deployment, package installation or external service request. The four customer texts now have version **2026-10-2**, retain the effective date and keep `review: lawyer-pending`.

The table covers every changed customer sentence, using a summary where a paragraph was replaced or added. Unchanged sentences within those paragraphs retain their meaning.

| Location | Old → new, or summary of the larger edit |
| --- | --- |
| Terms §4, moves | “Deactivation uses that allowance. Contact support if a damaged PC prevents the normal move.” → Same-PC Windows/CRATOR reinstalls never use a move and CRATOR recognises the same PC. Two rolling-year self-service moves cover planned changes only. Fault-related support moves are free within two working days of the school's request, after simple confirmation, without using a self-service move. Support contacts are supplied. The backup reminder stays. |
| Terms §5, opening | Added the compulsory-statistics notice as the first demo paragraph: no off switch, activation-screen notice before activation, no student data, only a random installation ID and a contact route to ask for a short trial without the demo. |
| Terms §5, interrupted batches | “Unused reserved scans are returned on completion; an uncompleted batch keeps its reserved scans used.” and the 30-day receipt qualification → Every batch, including stopped/failed batches, reports actual usage; reports queue offline and unused scans return automatically at the next connection. Support restores scans lost to a CRATOR outage/bug on request. Offline evaluation conditions stay. |
| Terms §5, final sentence | Removed the late “Daily usage statistics are a disclosed condition of the demo.” sentence because the stronger notice now opens the section. |
| Terms §12, statistics | “Demo users cannot disable statistics.” → Compulsory statistics are explained before activation; no student data and only a random install ID, with licence association/non-anonymity explained. Added the alternative-trial contact link and lawyer-review requirement. Paid opt-out and licence checks stay. |
| Terms §13, delivery | Delivery when “made available” → Actual school receipt by email, WhatsApp or another agreed channel; activation remains later. The placeholder calendar-day refund window starts on that receipt date; bounced/undelivered keys do not start it. |
| Terms §14, updates | “Installing an uncovered paid version can put that version into read-only mode” → No automatic download/install of uncovered paid versions; explain requirements first; keep covered versions downloadable. Only a manually installed uncovered version stops new-sheet reading and explains recovery; the licence remains valid. |
| Terms §16, cap explanation | Same cap, shorter wording: greater of the previous 12 months' affected-licence fees or original price. The original-price floor prevents a zero cap for older perpetual licences. School review failures count only to the extent they caused the loss; exam losses are not all excluded. The existing fraud, misconduct, gross-negligence, injury and mandatory-rights exceptions are unchanged. |
| Terms §18, suspension | “Normally” 15 days and “urgent fraud or security abuse” → Immediate suspension only for excess-PC key use, fraud/payment reversal or server attacks. Tell the reason, review within two working days of suspension and restore at once if wrong. Mistaken PC/clock blocks get the same review/restoration. Other material breaches receive notice and 15 days to cure before suspension or termination. Local-file protections stay. |
| Terms §20, courts | Same court choice, clearer protection: city courts act only with lawful jurisdiction; mandatory jurisdiction and consumer-body rights still apply. Regulator/consumer complaints remain available. |
| Terms §21, assignment | Split the sentence: harmful transfers need the other party's consent; the existing lawful-business-transfer exception preserves obligations and requires notice to the other party. |
| Privacy, moves connection row | All moves recorded indiscriminately → Planned self-service changes count; same-PC reinstalls and free fault-related support moves use no self-service move. |
| Privacy, completion connection row | “After reading… An accepted receipt returns unused scans.” → Report every batch, including stopped/failed batches; queue offline and return unused scans automatically at next connection. Existing payload and evaluation details stay. |
| Privacy, statistics connection row | “Installation ID” → Only a random installation ID identifies the report; no student data. Added compulsory-demo and pre-activation notice wording. Server licence association and paid opt-out stay. |
| Privacy, updates connection row | Unqualified chosen release downloads → Covered release downloads only; no automatic uncovered paid download/install, explain requirements first and keep covered downloads available. Existing hosting/network disclosure stays. |
| Privacy, statistics heading/opening | “Every daily usage group” → “Daily usage statistics”, immediately followed by the compulsory condition, activation-screen notice, no student data, random-ID-only identity, licence association, alternative-trial contact route and lawyer review. |
| Privacy, report identity row | “The request also identifies the installation.” → “Only the random installation ID identifies the report.” Server licence association stays. |
| Privacy, legal grounds statistics row | “Disclosed consent with activation… you can decline the demo or stop using it.” → State the compulsory condition on the activation screen before activation and offer the contact route to ask for a short trial without the demo. Paid opt-out and the DPDP lawyer-review note stay. |
| Privacy, choices | “The demo's statistics switch is unavailable.” → Explicit compulsory condition and notice before activation, plus an alternative-trial contact link. |
| Refund, before buying | “Try the demo and check suitability” → Check suitability, with the compulsory-statistics/no-student-data/random-ID disclosure and the alternative-trial contact link. |
| Refund, electronic delivery | “Delivered when it is made available” → Delivered only on actual school receipt through email, WhatsApp or another agreed channel. Added that bounced/undelivered keys do not start the window; resend wording now covers non-arrival or inability to retrieve the key. |
| Refund, window and request details | “Calendar days after key delivery” → Calendar days from actual school receipt. Ask for the key receipt date instead of delivery date. |
| Refund, after the window | Unqualified “after {{REFUND_DAYS}} days” → More than that many calendar days after actual school receipt. “Key delivered is not a blanket waiver” → Receiving the key does not waive the existing defect/non-delivery/mandatory remedies. |
| Contact, statistics | Added compulsory statistics, activation-screen notice before activation, no student data, random install ID and email/phone/WhatsApp route for an alternative short trial. |
| Contact, licence/demo help | Added a section repeating the same reinstall/planned/fault move rules; every-batch scan returns and support restoration; limited suspension grounds, reason/review/restoration/cure rules; covered-update protections; and receipt-based refunds/resending. Specific move/suspension deadlines are separate from the ordinary reply target. |
| Website shared data notice | Added one shared compulsory-demo-statistics paragraph: notice before activation, no student data, random install ID and alternative-trial contact link. Home and Features render it with the existing paid opt-out disclosure. |
| Website Demo / Pricing | Put the same shared statistics paragraph before the demo request form and before the pricing page's demo offer. |
| Website Download | Added an updates section repeating the automatic-download/install restriction, prior explanation, covered-version availability, manual-install-only reading block/recovery and valid licence. |
| All four legal metadata blocks | `version: 2026-10-1` → `version: 2026-10-2`; effective date and pending lawyer review remain. |

Claims-register edits: corrected C09/C10/C13/C31/C35/C52 and the suspension/refund operating-choice summaries; added C59–C77 below; marked the original fairness review as historical. `REVIEW.md` now links this follow-up without rewriting its original evidence or test results.

| New ID | Promise | Status |
| --- | --- | --- |
| C59 | Same-PC Windows/CRATOR reinstalls use no move; recognise the PC. | pending: operations |
| C60 | Fault-related support move: free, within two working days of request, simple confirmation, no allowance debit. | pending: operations |
| C61 | Two rolling-year self-service moves cover planned changes. | pending: operations |
| C62 | Report every demo batch, including stopped/failed batches; queue offline. | pending: phase 3 |
| C63 | Return unused scans automatically at the next connection. | pending: phase 3 |
| C64 | Restore scans lost to CRATOR outages/bugs on request. | pending: operations |
| C65 | Never automatically download/install an uncovered paid version. | pending: phase 5 |
| C66 | Explain an uncovered update's requirements first. | pending: phase 5 |
| C67 | Keep covered versions available to download. | pending: operations |
| C68 | Only manual uncovered installs block new reading; explain recovery and preserve the licence. | pending: phase 5 |
| C69 | Immediate suspension only for the three specified grounds. | pending: operations |
| C70 | Tell the school the suspension reason. | pending: operations |
| C71 | Review within two working days, including mistaken PC/clock blocks. | pending: operations |
| C72 | Restore at once if CRATOR was wrong. | pending: operations |
| C73 | Other material breaches get notice and 15 days to cure. | pending: operations |
| C74 | Refund window starts on actual key receipt; no start for bounced/undelivered keys. | pending: operations |
| C75 | Compulsory demo statistics stated early and on the screen before activation; lawyer review retained. | pending: operations |
| C76 | Statistics contain no student data; random installation ID is their only identifier. | pending: operations |
| C77 | Contact route to ask for a short trial without the demo. | pending: operations |

`LEGAL_CLAIMS.md` records evidence and remaining work for each row. For the phase-4 statistics collector/activation notice and same-PC recognition, the operations status includes the owner's app verification before release. Applied wording does not establish those app features or a staffed support process. The current server's 30-day receipt deadline still needs recovery work to fulfil C63. Covered-release archiving remains operational work.

Validation:

- `node website/build.mjs`: **13 pages**, stock preview restored; placeholders remain visibly unfilled.
- `node website/check-links.mjs`, rerun after website tests: **275 internal references, 0 broken**.
- `npm --prefix website test`: **9 passed, 0 failed, 0 skipped**; production-placeholder, escaping, CSP, forms and provenance checks pass.
- Supplied Playwright Python with `-B website/.test-runtime/check_fairness_browser.py`: Terms, Privacy and Refund at **390×844 and 1440×900**, light/dark: **12 layout checks**, **24 screenshots**. Assertions checked the new wording, early statistics disclosure, draft metadata, contact links, heading order, overflow, images, navigation and absence of cookies/browser storage. **0 console/JavaScript errors or external requests**. Three pages also work without JavaScript; six additional Home/Features/Demo/Pricing/Contact/Download copy checks pass. Inspected the Terms demo, Privacy statistics and Refund delivery screenshots.
- Preview used free port **18840**. The first browser run exposed a Windows child-process shutdown assertion; the helper now stops the process tree. The rerun passed and the port was checked closed. Artifacts are in ignored `website/.test-runtime/fairness-browser/`.
- CRLF-aware `git diff --check` passes; all edited tracked text keeps its original LF. Final status is confined to `legal/` and `website/`.

The explicit `launch-web` worktree instruction overrides the older rules' `OMR_launch` path. Claude's decisions override the conflicting original plan text. App/server work was left for the recorded pending phases and operations. The older whole-app pytest gate was not run: `tests/test_updater.py` creates/reads/copies `gemini_config.json` fixtures, conflicting with the same launch rules' prohibition on handling **any** such file. All requested website checks were completed.
