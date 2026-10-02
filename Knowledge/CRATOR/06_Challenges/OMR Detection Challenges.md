---
type: challenge
status: resolved
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, challenge/omr]
---

# OMR detection challenges

## Valid markers reported as Default

`Input_2.jpeg` aligned correctly in layout diagnostics but normal processing fell back. The problem was crop acceptance rejecting a valid marker crop because of page brightness/content, not marker ratio `18`. Acceptance was corrected. Do not restore brightness-based rejection or require users to run `setLayout`.

## Light/two-stroke marks disappeared

Global sensitivity would create false answers from stray lines. The solution is a thin-stroke fallback bounded to the printed center of the bubble currently evaluated. It cannot transfer a line to another answer or inspect arbitrary sheet regions.

## Barcode concurrency risk

Native barcode decoding was not assumed thread-safe with shared image buffers. Image data is read once, copied at the boundary where required, and decoder access is synchronized. Preserve path normalization and exclude the marker image from sheet discovery.

## Regression evidence

Both baseline sheets must select `Main` and populate all 50 answer fields at one and multiple workers with deterministic rows. See [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].

