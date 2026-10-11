---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-12
tags: [crator, decision/adr, accuracy, omr]
---

# ADR-025 — Ink is counted only inside the printed ring

- Status: accepted
- Date: 2026-10-12
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261012-01)
- Amends: [[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019]] (its "Standard reads exactly as
  before" invariant now holds where the reading square stays inside the printed ring)

## Context

The owner, testing a drawn EBSR template set to Very sensitive, reported two things on 11 October 2026: "the
template circles are too big than the actual circles ... when I am making the setting too sensitive then the outer
line is also getting flagged", and "when I made the program sensitive, it still did not catch two partially filled
bubbles".

Two of the engine's three looks count ink pixels (`src/engine/marks.py`): the centre-ink look (Standard) and the
Light marks look (ADR-019). Both counted every pixel of a SQUARE: the reading box minus a margin per side (22% and
20%). The drawer makes reading boxes about 1.44x the printed circle on purpose (`src/drawer/bubbles.py`,
`BOX_MARGIN = 0.22`), so a slightly misplaced template still reads. With such a box, the square's corners lie at
0.57–0.61 of the printed diameter from the centre while the printed ring lies at 0.5, so ring pixels were always
inside the square. On pale or pink rings they flickered across the Light marks threshold, and with a template a few
pixels off, one side of the square sat on the ring. The "at most half the options" rule then also rejected rows with
real faint marks.

Measured on Claude's synthetic harness (designer sheet, 60 questions, 16 scans per condition; blank questions read
as marked, out of 256):

| Case | Standard | Sensitive | Very sensitive |
|---|---|---|---|
| designer's exact boxes, any ring, shifted or not | 0 | 0 | 0 |
| drawer boxes, black rings | 0 | 0 | 7 |
| drawer boxes, pink rings (#E06C80) | 0 | 35 | 0 |
| drawer boxes, pink rings, template 3,2 px off | 0 | 63 | 15 |
| drawer boxes, black rings, template 3,2 px off | **18, unflagged** | 18 | 19 |

The drawer had a second, smaller bug: the Bubble width and height steppers changed the box size but kept its
top-left corner, so every circle slid off its printed bubble.

## Decision

- **Find the clear paper inside the printed ring, per block and page** (`ring_inside`, `RingInside`). Only when a
  question of the block reaches an ink look, and at most once per block per page: the mean window of the block's
  lightest bubbles (up to 40, padded by 15% + 2 px), its darkness against its own 90th percentile, a horizontal and a
  vertical profile through the centre, the darkest point on each side between 0.2 and 0.62 of the box from the
  centre, the inner half-peak edge. Accepted only when both peaks are at least 12 grey levels, 1.8x the darkness
  between them, the ring's middle within 15% of the box from the centre, and the two radii within 25% of each other;
  when a neighbouring row enters the window and the radii disagree, that axis is searched once more within the other
  axis's radius. The clear ellipse is the inner edge minus max(1.5 px, 8% of the radius). Anything unclear: no ring.
- **Both ink looks count the square intersected with that ellipse** (one mask per block). With no ring found, or a
  square already inside the ellipse (the designer's exact boxes, well-aligned tight boxes), they count the square
  exactly as before. The darkness look (box means, thresholds, `MIN_JUMP`) is unchanged, and so is every constant of
  ADR-019.
- **Drawer:** changing Bubble width or height keeps each bubble's centre pixel fixed (`keepCentre` in
  `web/src/editor/Inspector.tsx`): an even size is centred on it, an odd size half a pixel past it, so stepping the
  size up and down never moves the circles (rounding each step drifted them half a pixel per click).
- Ink on the printed outline itself now never counts at any of the three levels (a dot sitting on the ring, a stroke
  tracing it). Reading it is left to an explicit opt-in level that compares each bubble with the block's own printed
  pattern (ADR-026, in progress).

## Alternatives considered

- **Smaller drawer boxes.** The large box is what tolerates a template a few pixels off and slightly warped scans;
  shrinking it would trade outline false reads for misreads after a shift.
- **A fixed circle (a share of the box) instead of a measured ring.** The printed circle's share of the box differs by
  template (designer exact boxes, drawer boxes, other sheet makers) and by how the box was placed; a fixed circle is
  either too small for tight boxes or still reaches the ring in large ones.
- **Raising the Light marks thresholds.** Lost real faint marks before it stopped the outline reads (pink rings sit in
  the same grey range as light pencil).
- **Claude's prototype** (2-D radial search, 1.5–3 ms per block, Light marks look only) proved the region and was
  replaced by the 1-D profile finder (about 0.15–0.19 ms CPU per block) that also covers the centre-ink look.

## Consequences and risks

- On drawn templates whose boxes reach past the ring, Standard can now read a dot or scribble inside the bubble that
  the bigger square diluted, and no longer reads a faint mark that passed only because ring pixels added to it
  (synthetic `light30` alone with drawer boxes: 16 → 12 of 16 read at Standard; Sensitive reads all of them, flagged).
- A mark drawn on the outline (a pen dot on the ring, a stroke tracing it) is not read; the owner's real batch had a
  handful (below). The future Every dot level is meant for strict users who want them.
- One bad block on one sheet (no clear ring) falls back to the old square for that block only.

## Invariants

- An empty printed bubble is never read, at any level, with drawer boxes shifted by up to 3 px (pytest, five
  directions, black and pink rings).
- Where no clear ring is found or the square lies inside it, both ink looks read exactly as before (pytest compares
  answers and stats with the pre-change reading).
- The run record's `stats` keep 3 values; `examples.json` (ADR-019) is unchanged.

## Validation

- Synthetic harness, 16 scans per condition, after the change: blank questions read 0 in every condition and level
  above; every "full + faint" outcome unchanged; tight-template answers and stats identical; Sensitive and Very
  sensitive read all 17 faint kinds alone in every drawer condition (272 of 272).
- Repository sheets at Standard (samples, fixtures, designer references, the guide's 64 + 40 demo scans, the 13
  example perturbations): 154 files, 0 changed.
- The owner's 1,289 real EBSR sheets, read with the drawn template "Testing it now" (local, counts only; crops inspected in
  scratch and deleted):

| Level | Answers changed | What they were |
|---|---|---|
| Standard | 2 | both blank → read: a dot and a scribble inside the bubble (real marks) |
| Sensitive | 5 | 1 dot inside a bubble now read; 4 reads removed: a stray stroke beside B, two dots on the outline, a smudge above A |
| Very sensitive | 50 answers on 24 sheets | 47 reads removed (about 40 on sheets 0137–0158: empty bubbles whose printed ring is darker on one side, the owner's report), 5 "Multiple marks" removed, 2 new reads inside bubbles; ambiguous: a stroke tracing the bottom of a ring and a light shaded bubble with a tail outside it, both no longer read |

- Speed on the same real sheets (one thread, OpenCV one thread, 3 interleaved rounds of 400): CPU per sheet
  111.2 → 111.9 ms at Standard (+0.6%), 115.2 → 117.1 ms at Very sensitive (+1.6%). Guide demo scans: +2.4% / +1.4%.
- `tests/test_ring_inside.py` (55 cases); full suite 1,046 collected: 1,043 passed, 1 skipped, 2 xfailed; light-mark
  examples check unchanged; `npm run build`; guide checker. Built by Codex (GPT-6.1-Sol) to Claude's brief, reviewed
  line by line; the drawer's drift fix is Claude's.

## Related code and notes

`src/engine/marks.py` (`ring_inside`, `_ring_profile`, `_ink_region_mask`, `_light_marks`, `read_marks`),
`web/src/editor/Inspector.tsx` (`keepCentre`), `tests/test_ring_inside.py`, guide `06-drawer.md` (Bubble width,
Bubble height). Commits `fbe8aa8` (source) and `df37942` (UI build); on `launch` `f080649` and `a8d9855`.
