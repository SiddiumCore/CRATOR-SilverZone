"""CRATOR sheet designer: design document -> print-ready PDF + matching OMR template.

Modules
-------
model       design-document schema, defaults, normalisation, bounds, lint
layout      the single source of truth for every printed mark (mm geometry)
symbols     barcode / QR encoders (bar intervals, module matrices, validation)
compile     design -> engine template (fields, zones, processing size)
render      vector PDF (static Form XObject + per-page variable content), PNG previews
print_jobs  mail-merge data loading, print planning, background print jobs
presets     polished starter designs
"""

from src.design.model import (  # noqa: F401
    DesignError,
    element_bounds,
    lint,
    marker_frame,
    normalize_design,
    page_size,
    schema,
)
