---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-03
tags: [crator, decision/adr, drawer, vision]
---

# ADR-015 — Template drawer vision

- Status: accepted
- Date: 2026-10-03
- Platforms: shared

## Context

Users must turn an existing sheet (PDF, JPG, PNG, TIFF, phone photo) into a
template by drawing rough boxes, not by typing coordinates. Every proposal must
be exact enough for the engine and must keep working on other scans of the
same sheet.

## Decision

- **Documents** (`src/drawer/documents.py`): images and PDFs (pypdfium2) up to
  20 pages, 80 MB / 80 MP; large PDFs render at a lower dpi instead of failing.
- **Alignment** (`align.py`, `markers.py`): modes `markers`, `page+markers`
  (photo of a sheet on a table), `page`, `none`. Markers are found as concentric
  targets, solid circles or squares inside the windows the runtime
  CropOnMarkers searches, chosen by shape, corner proximity, enclosed area and
  similarity; the real engine is then run to confirm it finds the same four
  marks. The frame keeps the marker rectangle's true aspect (1240 px wide).
- **Runtime marker image**: the drawer hands the engine a **clean synthetic
  marker** of the detected style (designer concentric target / disc / square),
  not a crop of the uploaded scan. A crop carries one scan's blur and scale:
  a template drawn from Silverzone Input_1 with a crop misread 45/50 answers on
  Input_2; with a clean marker both scans read exactly. The crop is kept only
  when the engine cannot verify the clean marker, or the user picked a marker.
- **Bubble grids** (`bubbles.py`, `_grid.py`, `_detect.py`): rings must have a
  constant stroke (rejects digits, letters, the pink "Q" boxes); grids are
  built from rings first, filled marks accepted only with ring shape; no empty
  rows/columns inside a grid. The proposed `bubble` is the engine reading box
  (printed bubble grown into blank paper by up to 22%, never reaching a
  neighbour or a printed label); the printed size is returned too.
- **Auto-detect** finds every regular bubble grid plus barcode/QR zones
  (zxing-cpp safe formats), numbers questions left to right, and in the UI
  skips anything already covered by the user's fields.
- **Zone snapping** decodes barcodes from the full-resolution original scan via
  the stored page→original transform; ICR snapping finds the box comb.
- The alignment record (`align.json`) is authoritative on save: preprocessors,
  page size and processing size come from it, never from the browser.

## Accuracy

- 810/810 sloppy rectangles (5 blocks × 2 scans × 81 margins) give exactly
  10×4 MCQ; 400 random rectangles, 0 failures; gaps within ±0.9 px.
- A template built purely from auto-detect reads the same 50 answers and 5
  choice fields as the production template on both scans
  (`tests/test_drawer_api.py`, both directions).
- Public sample sheets: exact rows/cols on 15 of 16 sample families; median
  centre error 0.15–0.9 px on most. Known gaps: bracket-style "[A]" bubbles,
  sample1 (markers outside the engine's search bands).

## Performance

`autodetect_page` 230–270 ms on 1240×1760; `propose_field` median 28 ms;
`align_document` 0.1–0.5 s.

## Validation

`tests/test_drawer_*.py` (96 passed, 2 documented xfails), `tests/test_drawer_api.py`.

## Related code and notes

`src/drawer/*`, `agent/api_drawer.py`, `web/src/editor/*`.
