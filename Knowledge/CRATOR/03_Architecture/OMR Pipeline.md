---
type: architecture
status: current
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, architecture/omr]
---

# OMR pipeline

```text
discover supported images
  -> ignore only known platform metadata
  -> load Main template and marker
  -> detect four markers and align/crop
  -> evaluate printed bubble regions
  -> apply bounded thin-stroke fallback when needed
  -> decode identifiers/barcodes safely
  -> retain deterministic row order
  -> write CSV
  -> export/atomically replace Access output
```

## Invariants

- Production template is `templates/main/template.json`; marker is `templates/main/omr_marker.jpg`.
- `sheetToMarkerWidthRatio` is `18`, calibrated to the physical marker. It was not the cause of the former `Input_2.jpeg` fallback.
- A valid marker crop must not be rejected merely because page content/brightness differs.
- `setLayout` is read-only diagnostic calibration; normal processing cannot depend on it and it must not mutate input or output data.
- Light/two-stroke fallback is limited to the center of the bubble currently being evaluated. Arbitrary faint lines elsewhere cannot become answers.
- Barcode operations remain thread-safe and must not share unsafe mutable image buffers.
- Matplotlib is imported only when level-6 diagnostic plots are requested; normal import/startup cannot build its font cache.

See [[Knowledge/CRATOR/06_Challenges/OMR Detection Challenges|OMR Detection Challenges]] and [[Knowledge/CRATOR/05_Decisions/ADR-002 - Single Main OMR Template|ADR-002]].

