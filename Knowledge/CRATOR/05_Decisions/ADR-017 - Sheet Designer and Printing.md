---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-04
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
- **Marker area** (owner review, round 3): in the editor, elements the scanner
  reads keep their whole outline inside the frame (0.5 mm in, like the lint);
  other elements stay inside the markers' outer edges; nothing enters the 3 mm
  clear squares. Enforced for drag (slides along keep-outs), resize, nudge, add,
  paste, duplicate, typed values and align/distribute, from limits computed once
  per gesture (`web/src/designer/model.ts`). Page or marker changes never move
  elements: the lint flags them and "Move inside the markers" fixes them.
- **Markers at least 6 mm** (`model.MIN_MARKER_SIZE`, published to the UI as
  `markerMinSize`): the lint error `code: "marker_size"` blocks saving; older
  designs with smaller markers still open, and `plan_print` turns it into the
  warning "Corner markers are smaller than 6 mm; they may be hard to find on
  poor scans" so sheets already in use still print.
- Images without a picture print nothing (the dashed "LOGO" box is editor-only);
  pre-filled dates must be real calendar dates.
- **Lock in place** (round 2): an element may carry `locked: true`; the model
  stores it only when set and the editor keeps the element in place (clicks
  pass through it). Printing and compiling ignore it.
- **Numeric inputs** (round 3, `NumField` in `web/src/designer/controls.tsx`):
  up/down step arrows (press and hold repeats, Shift = ×10), arrow-key stepping
  and a scrubbable label; clicks closer than 1.2 s apart are one undo step.
- **Preview and print details**: `POST /api/design/pdf` names the preview PDF
  with an ASCII `filename` plus RFC 6266 `filename*` (any sheet name, e.g.
  Hindi); `POST /api/print/preview` with `blank: true` shows blank sheets
  exactly as they print (list-fed codes and fields stay empty) instead of
  sample values.

## Accuracy and speed

Round trip (compile → PDF with data → 200 dpi raster → simulated filling and
scan distortion → real engine): 18,000 checks, 0 errors at 200 dpi. Bubbles land
within 0.3 px on average. 2,000 pages render in 0.7 s (6.7 s with a unique QR
per page). Scan at 200 dpi or more when a sheet has barcodes.

## Validation

`tests/test_design_*.py` (134 collected, all passed in the round-3 full run;
round 3 added `test_design_round3.py` (6 mm minimum, old small-marker designs
still load, marker-area lint, presets follow the rules, save refuses small
markers), `test_design_round3_print.py` (no printed LOGO placeholder, real
dates, blank preview matches the print, old small-marker designs still print
with a warning) and
`test_design_pdf_name.py` (Hindi PDF name)),
`tests/test_eval_design_api.py::test_designer_save_and_print`
(save, re-open, update, print with a CSV, rasterise, read the barcode back).

## Related code and notes

`src/design/*`, `agent/api_design.py`, `web/src/designer/*`,
`templates/library/designer-*` (four built-in starters; rebuild with
`python -m src.design.build_presets`).
