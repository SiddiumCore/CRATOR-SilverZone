---
type: map
status: current
platforms: [shared, windows, macos]
last_verified: 2026-12-22
tags: [crator, map/home]
---

# CRATOR knowledge home

> [!IMPORTANT] In-house (SilverZone) edition
> This folder, `D:\AI_Models\OMR_SILVERZONE\OMR_launch`, is a separate project since 27 October 2026: the owner's
> in-house edition of CRATOR for SilverZone, backed up to the private `SiddiumCore/CRATOR-SilverZone` and never pushed
> to the product repository, feed or website ([[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]). Every bubble answer is decided by the team's marking policy
> (Second mark **Decide**, [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]], its rules as of 22 December 2026 in [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]); only error sheets go to people, with `Error` 1 and blank answers in the result
> files. Notes below that describe the product's releases, shop, website and Mac app are history for this edition.

This is the durable knowledge map for CRATOR. For the latest version, artifacts, active work, and release state, begin with [[Current_Progress]]. Source code and tests override documentation when they disagree; record and correct any disagreement.

## Start here

- [[Current_Progress]] — compact current handoff.
- [[Knowledge/CRATOR/01_Current/Status Dashboard|Status Dashboard]] — current cross-platform state.
- [[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules and Definition of Done]].
- [[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]]: unverified facts and decisions only the owner can make.
- [[Knowledge/CRATOR/01_Current/Platform Parity Matrix|Platform Parity Matrix]].
- [[mac_updates]] — Mac parity queue: every item through CHG-20261013-06 was verified on the Mac 2.0.0 app (15 October 2026) and awaits the owner's acceptance; new Windows changes go below.
- [[macos/Mac_Progress|Mac Progress]] — actual-Mac build and validation evidence (latest: OMR CRATOR 2.0.0, 15–16 October 2026).
- [[Knowledge/CRATOR/07_Reference/Workspace and Local Files|Workspace and Local Files]] — the one project folder, local-only files that GitHub does not carry, and the sibling film and tutorial projects.

## Understand the product

- [[Knowledge/CRATOR/02_Product/Product Scope and User Workflows|Product Scope and User Workflows]]
- [[Knowledge/CRATOR/02_Product/Output Data Contract|Output Data Contract]]
- [[Knowledge/CRATOR/03_Architecture/System Architecture|System Architecture]]
- [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]] — screens, agent routers, engine pipeline and data locations of the template-driven platform.
- [[Knowledge/CRATOR/03_Architecture/OMR Pipeline|OMR Pipeline]]
- [[Knowledge/CRATOR/03_Architecture/Gemini Contact Pipeline|Gemini Contact Pipeline]]
- [[Knowledge/CRATOR/03_Architecture/Platform Integration|Platform Integration]]

## Change, test, and ship

- [[Knowledge/CRATOR/04_Runbooks/Test and Release Gates|Test and Release Gates]]
- [[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]] — chapter format, screenshots and the `tools/guide` scripts.
- [[Knowledge/CRATOR/04_Runbooks/Safe Cleanup|Safe Cleanup]]
- [[Knowledge/CRATOR/04_Runbooks/Windows Development and Release|Windows Development and Release]]
- [[Knowledge/CRATOR/04_Runbooks/macOS Development and Release|macOS Development and Release]]
- [[Knowledge/CRATOR/04_Runbooks/GitHub Releases and Pages|GitHub Releases and Pages]]
- [[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]]: opening the Cashfree checkout and the GST invoices, step by step.
- [[Knowledge/CRATOR/04_Runbooks/Recreate CRATOR from Scratch|Recreate CRATOR from Scratch]]: tools, conda environments, services and data needed to rebuild the setup on a new PC.
- [[Knowledge/CRATOR/05_Decisions/Decision Index|Decision Index]]
- In-house edition: [[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]] (separate project, no licence, own update feed, Error column) [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]] (Decide) and [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]] (Decide's current marking rules).

## Diagnose and learn

- [[Knowledge/CRATOR/06_Challenges/Challenge Index|Challenge Index]]
- [[Knowledge/CRATOR/04_Runbooks/Update Test Rollback and Recovery|Update, Rollback, and Recovery]]
- [[Knowledge/CRATOR/07_Reference/Source Map|Source Map]]
- [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]]
- [[Knowledge/CRATOR/08_History/Reusable Lessons|Reusable Lessons]]
- [[Full_History_progress_Do_Not_delete]] — read-only historical archive.

## Knowledge precedence

1. Executable source and current tests.
2. [[Current_Progress]] and [[macos/Mac_Progress|Mac Progress]] for verified release facts.
3. This vault for durable design, rules, decisions, and runbooks.
4. [[mac_updates]] for pending future parity work; accepted evidence belongs in Mac Progress and the durable notes.
5. [[Full_History_progress_Do_Not_delete]] for historical investigation only.
