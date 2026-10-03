---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-03
tags: [crator, decision/adr, designer, printing]
---

# ADR-017 — Sheet designer and printing

- Status: accepted
- Date: 2026-10-03
- Platforms: shared

## Context

Schools without an existing sheet need to design one (markers, logo, barcode,
roll/name grids, questions), print it — optionally personalised from a list of
roll numbers/names/QR values or with unique serials — and read it back exactly.

## Decision

- A **design document in millimetres** (`crator.design`, `src/design/model.py`):
  page (A4/A5/Letter/Legal/custom, orientation, margin), markers (size, inset),
  theme (ink, accent, font, bubble labels) and elements: `mcq`, `truefalse`,
  `integer`, `matrix`, `numeric`, `id`, `alpha`, `date`, `choice`, `barcode`,
  `qr`, `icr`, `handwriting`, `signature`, `photo`, `text`, `instructions`,
  `image`, `line`, `box`. `schema()` publishes every default to the UI.
- **One geometry source**: `src/design/layout.py` lays out every printed mark;
  lint, compile, PDF render, the UI canvas (`layout_json`) and the round-trip
  tests all use it, so what is drawn is what is read.
- **Compile** (`compile.compile_design`) produces a normal v2 template
  (`source: "designer"`): frame = rectangle between marker centres,
  `pageDimensions = round(frame_mm × 6.5)`, exact scale compensating the
  engine's half-pixel marker-centre offset, processing width from the smallest
  bubble. Saved via the library like any template (marker image, reference
  image and logos copied).
- **Render** (`render.py`, reportlab): static content drawn once as a PDF form
  XObject, variable content per page (barcodes Code128/Code39/EAN-13 with bar
  width reduction, QR, prefilled grids, `{Column}`, `{page}`, `{pages}`,
  `{copy}`, `{serial}` text). `page_offset`/`total_pages` render page N of a job
  for previews.
- **Printing** (`print_jobs.py`): CSV/XLSX lists (leading zeros kept), one page
  per row × copies, or N blank pages; serial overrides (prefix/start/digits/
  step); `plan_print` reports missing columns, invalid/too-long codes and
  duplicates before printing; `PrintJob` writes to a temp file then
  `os.replace` (a cancelled job leaves no partial PDF).
- Templates drawn on a scanned sheet have no artwork and cannot be printed.

## Accuracy and speed

Round trip (compile → PDF with data → 200 dpi raster → simulated filling and
scan distortion → real engine): 18,000 checks, 0 errors at 200 dpi. Bubbles land
within 0.3 px on average. 2,000 pages render in 0.7 s (6.7 s with a unique QR
per page). Scan at 200 dpi or more when a sheet has barcodes.

## Validation

`tests/test_design_*.py` (93 tests), `tests/test_eval_design_api.py::test_designer_save_and_print`
(save, re-open, update, print with a CSV, rasterise, read the barcode back).

## Related code and notes

`src/design/*`, `agent/api_design.py`, `web/src/designer/*`,
`templates/library/designer-*` (four built-in starters; rebuild with
`python -m src.design.build_presets`).
