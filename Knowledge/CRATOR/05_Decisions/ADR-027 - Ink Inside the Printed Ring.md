---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-12
tags: [crator, decision/adr, accuracy, omr]
---

# ADR-027 — Ink is counted only inside the printed ring

- Status: accepted
- Date: 2026-10-12
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261012-01)
- Amends: [[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019]] (its "Standard reads exactly as
  before" invariant now holds where the reading square stays inside the printed ring)
- Number: written as ADR-025 on 12 October 2026 and renumbered on 13 October, because the `launch` branch's
  licensing decision already held ADR-025 (and ADR-026 the release build). Commit messages from 12 October
  still say ADR-025.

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
  vertical profile through the centre. On each side, between 0.2 and 0.62 of the box from the centre, the outline is
  the INNERMOST strong peak (at least 0.6 of that side's darkest point), not the darkest one: a neighbouring row's
  outline can enter the window and be darker, but a bubble's own outline is always nearer its centre. Then the inner
  half-peak edge. Accepted only when both peaks are at least 12 grey levels and 1.8x the darkness between them; between
  the inner edges, away from the printed letter (0.2 of the box around the centre) and a pixel in from each edge,
  nothing is as dark as 0.4 of the peaks; the ring's middle is within 15% of the box from the centre; and the two radii,
  in the box's own proportions, agree within 15% (at least 1 px). When the radii disagree, or one axis fails its checks
  (it took a neighbour's outline), that axis is searched once more within the other's radius, with every check applied. The clear ellipse is the inner edge minus max(1.5 px, 8% of the radius).
  Anything unclear: no ring (the old square).
- **Both ink looks count the square intersected with that ellipse** (one mask per block). With no ring found, or a
  square already inside the ellipse, they count the square exactly as before. (On designer sheets with thick rings
  the square's corners reach the ring's grey edge even with the designer's exact boxes, so there the Light marks look
  counts slightly less area than before; see the trade-offs below.) The darkness look (box means, thresholds, `MIN_JUMP`) is unchanged, and so is every constant of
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
- A fill right at Sensitive's ink threshold may now need Very sensitive: its darkest pixels were where it blends into
  the ring's grey edge, which is exactly what is no longer counted (guide demo exam, 4 deliberately half-hearted
  shadings: sheet 019 Q57 sits at grey 209 against a threshold of 207; Very sensitive, threshold 217, reads it).
  Typical light shading is still read at Sensitive (synthetic 20%, 30% and 45% shading: 272 of 272).
- When the centre-ink look (Standard) reads one faint mark, the Light marks look does not run (ADR-019: it only fills
  blank questions), so a second faint mark in another bubble is not read. The rule is unchanged, but the centre-ink
  look now reads faint marks inside the bubble more often (one case in the owner's 404 EBJR sheets, with the template
  3 px off: B read, C's scribble missed). Second mark "Always flag" (ADR-026) reads it.
- Very sensitive on a page with a strong shadow can read a printed letter as a light mark (always flagged): 1-3 of 368
  blank questions on synthetic sheets with a 40-grey-level shadow, tight and drawer boxes alike. This is older than
  the ring change (up to 316 before it) and lies in the Light marks look's paper level, which this change does not
  touch.

## Invariants

- An empty printed bubble is never read, at any level, with drawer boxes shifted by up to 3 px (pytest, five
  directions, black and pink rings).
- Where no clear ring is found or the square lies inside it, both ink looks read exactly as before (pytest compares
  answers and stats with the pre-change reading).
- The run record's `stats` keep 3 values; `examples.json` (ADR-019) is unchanged.

## Generalisation check (12 October 2026, after the owner asked)

The owner asked to make sure the change is not fitted to the EBSR sheets. Claude read every sheet design available
with the pre-ring engine and the new one, each as given, with the drawer's 1.44x boxes and with those boxes 3 px off,
at the three levels, looked at every class of changed answer, and drew the finder's ellipse on each design:

- **A bug the EBSR sheets never showed**: on a designer name grid (rows packed tightly) read with large boxes, the
  window held the next row's outline, a hair darker (87) than the bubble's own (86); the finder took the darkest
  point, made a tall ellipse reaching the outline, and empty bubbles were read (blank became "CDEMNOWY"), worse than
  before. Fixed by the innermost-peak rule, the clear-interior rule and the per-box roundness check above (`c7d87d0`). On the
  owner's two-column Paper Type block the clear-interior rule then rejected one axis (the next column's outline is twice
  as dark as the faint pink ring) and nothing searched it again: one outline read came back at Very sensitive. The
  retry of a rejected axis (`8bc047a`) restored it; with it the owner's 1,289 sheets read exactly as with the
  first committed version at all three levels.
- **14 OMRChecker sample designs** (real photos and scans: answer-key sheets, community samples, coloured, xeroxed,
  samples 1-6): the finder declines where bold letters fill the bubble or there is no clean outline, so those sheets
  read exactly as before: 0 answers changed except UPSC-mock with large boxes, where 13 empty digit bubbles read by the
  old code ("56789", "689") are now blank.
- **Designer demo sets** (64-sheet exam, 40-sheet class test) with large boxes: 3,513 and 168 changes, every one an
  answer going blank: empty name-grid columns and empty bubbles whose ring prints darker on one side; plus the four
  half-hearted shadings above.
- **The owner's second format, EBJR** (404 real sheets, template made by the drawer's own Auto-detect on one sheet):
  empty bubbles in the choice blocks no longer read; a dot inside a bubble now read; the B/C case above; the rest
  faint ambiguous strokes, flagged either way.
- **Codex's harsher synthetic sheets** (4 blocks of 26 rows plus True/False, black and pink rings, shifts, a shadow,
  JPEG quality 60; blank questions read of 368 per cell):

| Engine | Standard and Sensitive, all 24 cells | Very sensitive |
|---|---|---|
| before the ring change | up to 306 (drawer boxes, shadow) | up to 316 |
| ring change as first committed (`fbe8aa8`) | up to 42 (drawer boxes 3 px off) | up to 28 |
| with the finder corrections (`c7d87d0`, `8bc047a`) | **0 in every cell** | 0, except 1-3 under the shadow (older weakness, above) |

## Validation

- Synthetic harness, 16 scans per condition, after the change (the corrected finder gives identical results): blank
  questions read 0 in every condition and level above; every "full + faint" outcome unchanged; tight-template answers and stats identical; Sensitive and Very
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
- `tests/test_ring_inside.py` (57 cases with the corrections); full suite with the corrections 1,048 collected, all
  passed except the drawer's auto-detect timing test (0.56 s against a 0.4 s budget, under load; the drawer does not
  use this code), 3 skipped or xfailed; light-mark examples check unchanged; `npm run build`; guide checker. Built by
  Codex (GPT-6.1-Sol) to Claude's brief, reviewed line by line; the drawer's drift fix and the finder corrections are
  Claude's.

## Related code and notes

`src/engine/marks.py` (`ring_inside`, `_ring_profile`, `_ink_region_mask`, `_light_marks`, `read_marks`),
`web/src/editor/Inspector.tsx` (`keepCentre`), `tests/test_ring_inside.py`, guide `06-drawer.md` (Bubble width,
Bubble height). Commits `fbe8aa8` (source), `df37942` (UI build), `c7d87d0` and `8bc047a` (finder corrections); on
`launch` `f080649` and `a8d9855`, then the corrections. Evidence scripts (scratch, not in the repo): `gen_study.py`,
`gen_ringaudit.py`, `v2_blank.py`.
