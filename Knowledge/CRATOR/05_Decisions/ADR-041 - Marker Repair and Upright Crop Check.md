---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-02
tags: [crator, decision/adr, marker-alignment, engine, accuracy, edition]
---

# ADR-041: A corner matched on a filled bubble is repaired; upright sheets with many vertical lines pass the crop check

- Status: built and validated in source on 1 November 2026 (in-house edition, owner's item 11: "sometimes its not
  detecting the markers even when there are markers ... The fixes should not be made to design to solve a problem in
  this dataset only, but it should solve in all"). Since 2 November 2026 the repairs reuse the sheet's one marker
  search ("One marker search per sheet" below; ported from the main CRATOR).
- Date: 2026-11-01 (one marker search per sheet: 2026-11-02)
- Platforms: shared engine
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]],
  [[Knowledge/CRATOR/05_Decisions/ADR-035 - Wrong Marker Frames Refused or Flagged|ADR-035]],
  [[Knowledge/CRATOR/05_Decisions/ADR-038 - Marker Size Hint per Batch|ADR-038]]

## Context

The owner's MBDL001 batch (2,727 sheets, `Downloads\Test\MBDL001`) read with the built-in olympiad-50 template
ended with 386 error sheets, and with a template drawn on one of its sheets with 65. Two different causes:

1. **The legacy crop check refused upright sheets** (olympiad-50 only, `"validation": "legacy"`,
   `src/generic/crop_check.py` check 8). It measured line angles in -90..90 degrees and refused a page when their
   standard deviation passed 35: a straight sheet with many vertical lines (box edges, the marker strip, long pen
   strokes) has angles near both 0 and 90, so 374 sheets were refused although their lines turned at most 13.6 degrees
   from the nearest axis (99% at most 1.9).
2. **A corner matched on a filled bubble.** The corner regions are the top fifth and the bottom 3/10 of the page; on
   MBDL sheets the last answer rows lie inside the bottom regions, and a dark filled bubble there can correlate with the
   marker better than the marker itself. The frame check (ADR-035) then refused or flagged the sheet: 12 sheets with
   olympiad-50, 62 with the drawn template (its processing height reaches further down).

## Decision

- **Crop check:** each line's turn away from its nearest axis (folded into -45..45 degrees) replaces the raw angle; a
  page is refused when the median turn passes 15 degrees or the turns' standard deviation passes 20 (evenly spread
  directions measure about 26).
- **Repair** (`MarkerCrop.repairs`, `src/engine/steps.py`; `straighten_checked`, `src/generic/runner.py`, used by bubble
  reading and the handwriting reader alike): when the frame found fails the crop check or the frame check refuses or
  flags it, each corner in turn is taken as the suspect. The other three corners put it where a parallelogram's
  fourth corner lies; the best marker match within 5% of the page's larger side (at least two marker sizes) of that
  point replaces it when it scores at least the threshold plus 0.10 and 60% of the weakest other corner, and the four
  corners still pass the size test. Repairs are tried best first (sum of the four scores), at most four. A repair is
  kept only when the repaired sheet passes the crop check, the frame check says "ok", **and** its print lines up with
  the template's picture (`frame_check.confirms`: print support at least the flag limit, 0.59). Without a repair a
  flagged frame stays flagged and a refused one stays refused, as before.
- The print test is essential: without it a template that does not fit the batch (olympiad-50 on the junior EBJR002
  sheets, the Mix sheets) was "repaired" into a square but misaligned frame. A template without a reference picture
  gets no repairs.

## Measurements (1 November 2026, `main.py --generic`, old code `1aaa88e` against new, counts only)

- MBDL001 with olympiad-50: 386 error sheets to 1 (a back page); with the drawn template: 65 to 3 (a back page, a sheet
  with two wrong corners, and one whose real marker scores 0.39, under the threshold).
- Real markers found by a repair score 0.44-0.66 and at least 0.71 of the weakest other corner; the bubbles they replace
  0.44-0.68. Repaired frames' print support 0.60-0.89, against 0.18-0.42 before.
- Every other batch and template (EBSR002, EBSR125, RBSR018, EBJR002, Mix, `inputs/`, samples 1 and 5, UmarFarootAPS;
  15 groups): no sheet that read before reads differently.
- `tests/test_marker_repair.py`: a page with many vertical lines passes and a 25-degree page is refused; a decoy marker
  pasted on a bottom corner is repaired to the clean frame with the same answers; no repair without a reference
  picture; ordinary sheets are never repaired; asking a clean frame for repairs gives none.

## One marker search per sheet (2 November 2026)

The main CRATOR's old-against-new check of its port of this change (`Update_this.md` item 11) found it slow on sheets
a template does not fit. `straighten_checked` called `template.straighten(..., repair=k)` for each repair, and every
call repeated the whole straightening, including the marker step's search over every marker size (about 54 ms). It
did so even for a sheet with no repair to try, which takes 0.7 ms to find out. A batch whose every sheet is refused
(EBSR002 with olympiad-50) read 29-32% slower than before this change (CRATOR: 31,346 to 22,172 sheets a minute with
8 workers). Templates that fit were within 0.6%, so the ordinary benchmarks did not show it. Fixed there (CRATOR
`eae8f1e`, `eb6ae00`) and ported here unchanged (`ac79c86`):

- `MarkerCrop.apply(page, source, repair=0, memo=None)`: a sheet's first call keeps its search image and the frame it
  found in `memo`; a repair reuses both instead of searching again. `repair_options(memo)` works out that frame's
  repairs once. `best_size` and `repairs` take the search image (`search=`) instead of making it again.
- `SheetTemplate.straighten(..., memo=None)` gives the marker step its part of the memo (`memo.setdefault(id(step),
  {})`). A repair number past the repairs available returns None at once, without straightening again.
- `straighten_checked` makes one memo per sheet (nothing is shared between threads). It tests a repaired frame
  cheapest first: the frame check, the print test, then the crop check (the legacy one takes about 17 ms). The three
  are pure tests joined by "and", so the answer cannot change.
- The same page gives the same search, so no frame changes: a repaired frame is byte for byte the one a fresh search
  gives. `tests/test_marker_repair.py` has two new tests that count one search for a refused sheet and one for a
  repaired sheet; both fail on the old code, which searches twice.

Validation here (2 November 2026; scratch scripts, the owner's scans only read, outputs deleted). Old (`29b2303`)
against new (`ac79c86`): `main.py --generic` with 8 workers, plus the offline handwriting reader (which straightens
every sheet itself) for the templates with handwriting boxes. That covers 22 batch/template groups: MBDL001, EBSR002,
EBSR125, RBSR018, EBJR002 and Mix with `ebsr0021278-2`, `ebsr0021273` and olympiad-50, MBDL001 with `mbdl0012332`,
and the samples. All 13,569 sheet records are equal field for field (status, answers, issues, the Decide layer, the
straightening matrix), and so are all 5,429 handwriting rows.

Reading speed on an idle PC, in sheets a minute with 8 / 18 / 24 workers (best of 2 per worker count, 3 rounds in
turn):

| Batch and template | Before item 11 (`1aaa88e`) | Before the fix (`29b2303`) | Fix (`ac79c86`) |
|---|---|---|---|
| EBSR002 with olympiad-50, every sheet refused | 31,087 / 43,283 / 44,508 | 22,191 / 30,224 / 30,931 | 31,100 / 43,119 / 44,618 |
| EBSR002 with `ebsr0021278-2` (fits) | 12,238 / 18,200 / 18,890 | 11,617 / 17,512 / 18,341 | 11,637 / 17,628 / 18,442 |
| MBDL001 with olympiad-50 (repairs) | - | 8,636 / 13,682 / 14,857 | 8,614 / 13,682 / 14,930 |

- The refused batch is back to its speed before item 11 (within 0.4%; 40-44% faster than the code just before the
  fix).
- The other two batches are unchanged by the fix (-0.25% to +0.66%).
- The fitting template reads 2.4-4.9% slower than `1aaa88e`, but not because of this change. A bisect of the same batch
  (8 / 24 workers) put item 11 at +0.16% / +0.05%, every list of 1 November before the Intelligence switch at -0.12% /
  -0.25%, and the switch (`463b070`) at -4.86% / -2.34%
  ([[Knowledge/CRATOR/05_Decisions/ADR-044 - Intelligence Switch|ADR-044]]).

## Consequences

- A sheet whose first frame fails a check is not searched again: up to four repaired frames are cut and checked from
  the same search, and a sheet without a repair to try costs nothing more (about 0.5% of sheets on MBDL; every sheet
  when the template does not fit the batch).
- A sheet whose real marker is weaker than the threshold is still an error (the repair needs a strong match).
- Item 12 of the same request (auto-detect draws circles a little larger than print) was measured and left as it is:
  the reading box is 1.44 times the printed ring on purpose (`BOX_MARGIN`), and a tighter box (0.10) read worse on the
  owner's sheets. Owner: "I cannot afford to lose accuracy, if the circles are bigger then leave it as is".

## Related code and notes

`src/engine/steps.py` (`MarkerCrop.repairs`, `repair_options`, `apply(repair=, memo=)`), `src/engine/sheet.py`
(`straighten(repair=, memo=)`),
`src/generic/runner.py` (`straighten_checked`), `src/generic/frame_check.py` (`confirms`), `src/generic/crop_check.py`,
`src/generic/handwriting.py` (`align`), `tests/test_marker_repair.py`.
