---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-17
tags: [crator, decision/adr, accuracy, omr]
---

# ADR-034 — A filled one- or two-bubble question is read from its centre, and flagged

- Status: accepted (owner, 17 October 2026: "approved as proposed ... flag the extra answers for checking")
- Date: 2026-10-17
- Platforms: shared (Mac checks in [[mac_updates]])
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-027 - Ink Inside the Printed Ring|ADR-027]] (the printed ring's
  inside) and [[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019]] (a later look only fills blanks)
- Source: `macos/FINDINGS.md` F23; built by Codex to Claude's brief, reviewed by Claude (`d910ae6`)

## Context

Most questions are decided by comparing their options: the filled bubble is much darker than the others. A
question with only one or two bubbles (Absent, a two-choice stream) has nothing to compare with. In
`src/engine/marks.py` the darkness look then falls back to the page-wide threshold, the centre-ink look needs a
cleaner option, and Light marks needs at least two options. The Drawer makes reading boxes about 1.44x the printed
bubble on purpose (shift tolerance), and in such a box a solid fill is diluted with white paper. The owner's
`RBSR0180511` Absent, solidly filled in blue pen, read blank with status OK and no reason; a 26 px box read it.

## Decision

A last look, after every existing one including Second mark, for a question with one or two options that is still
blank:

- It measures the centre of each bubble: the printed ring's clear inside when the block's ring was found, else an
  ellipse of 17% of the box (at least 6.25 px), declined when a 3 px shift could bring the printed outline into it.
- A bubble counts only when at least 95% of that centre is dark (below `DARK_PIXEL_THRESHOLD`, 180). Two passing
  bubbles are multiple marks (Second mark "Ignore it" cannot resolve them).
- Every answer read this way carries the review issue `centre_mark` ("Read from the bubble's centre"; Results
  filter **Read from centre**), also for templates without a `crator` block.
- Every question an existing look reads, and every question with three or more options, reads exactly as before.

## Evidence

- 34,680 sheet × setting comparisons: the owner's EBSR002, EBSR125, RBSR018, EBJR002 and Mix OMR test batches,
  every repository design and the Guide sets; given, tight, 1.44x and 1.44x + 3 px boxes; Standard, Sensitive and Very
  sensitive. Zero changes except two questions that gain a flagged answer (`RBSR0180511` and `EBJR0020122` Absent),
  both visibly filled.
- 29,160 printed letters and digits (A–Z, 0–9; 5 font sizes, 2 weights; boxes 20–46 px; ±3 px) never pass (highest
  94.2% dark); harsh synthetic fills (shadow, JPEG 60, rotation, pencil grey 150) at least 96.7%.
- Speed: measured old against new on the idle PC (owner's rule: at most 2%); numbers in [[Current_Progress]].

## Consequences

- An Absent or stream bubble filled solidly in an oversized box is now read and shown for checking. A light or
  partial fill in such a box can still read blank: the bar is deliberately high. Drawing one- and two-bubble fields
  tight around the printed bubble lets the usual look read them.
- `tests/test_centre_marks.py` (523 cases) holds the rule.
