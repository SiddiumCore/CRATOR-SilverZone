---
type: challenge
status: resolved
platforms: [shared]
last_verified: 2026-10-12
tags: [crator, challenge/omr]
---

# OMR detection challenges

## Valid markers reported as Default

`Input_2.jpeg` aligned correctly in layout diagnostics but normal processing fell back. The problem was crop acceptance rejecting a valid marker crop because of page brightness/content, not marker ratio `18`. Acceptance was corrected. Do not restore brightness-based rejection or require users to run `setLayout`.

## Light/two-stroke marks disappeared

Global sensitivity would create false answers from stray lines. The solution is a thin-stroke fallback bounded to the printed center of the bubble currently evaluated. It cannot transfer a line to another answer or inspect arbitrary sheet regions.

## Printed outlines read as marks (October 2026)

Drawn templates use reading boxes about 1.44x the printed circle so a slightly misplaced template still reads. The
ink looks counted a square that then reached the printed ring: pale or pink outlines were read as light marks, and a
template a few pixels off was read even at Standard. The fix finds the ring per block and page and counts only the
clear paper inside it ([[Knowledge/CRATOR/05_Decisions/ADR-025 - Ink Inside the Printed Ring|ADR-025]]). Do not
shrink the drawer's boxes to fix outline reads; they are what tolerates a shift.

Lesson from the generalisation check: validate reading changes on several sheet designs, not the batch that showed
the problem. The first finder passed the owner's sheets and the synthetic harness but, on a dense name grid with large
boxes, took the next row's outline for the bubble's own (the darkest point is not the nearest one). The finder now
takes the innermost strong peak, requires clear paper inside and declines when unsure: declining only means the old
square is read.

## Barcode concurrency risk

Native barcode decoding was not assumed thread-safe with shared image buffers. Image data is read once, copied at the boundary where required, and decoder access is synchronized. Preserve path normalization and exclude the marker image from sheet discovery.

## Regression evidence

Both baseline sheets must select `Main` and populate all 50 answer fields at one and multiple workers with deterministic rows. See [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].

