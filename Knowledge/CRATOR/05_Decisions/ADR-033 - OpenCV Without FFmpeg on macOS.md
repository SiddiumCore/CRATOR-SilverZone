---
type: decision
status: accepted
platforms: [macos]
last_verified: 2026-10-15
tags: [crator, decision/adr, macos, licensing/open-source, opencv]
---

# ADR-033 — The Mac app uses OpenCV built without FFmpeg

- Status: accepted
- Date: 2026-10-15
- Platforms: macOS. Windows already leaves out `opencv_videoio_ffmpeg*.dll` (keep that rule).

## Context

The PyPI macOS wheel of `opencv-python 4.12.0.88` links a Homebrew FFmpeg configured with `--enable-gpl
--enable-version3` and x264/x265 (`libavutil` reports "GPL version 3 or later"). CRATOR is a closed-source
paid app and must not ship GPL-3 libraries. CRATOR never reads video.

## Decision

Build the **same OpenCV version from its official source package** (SHA-256 pinned) with only
`WITH_FFMPEG=OFF` and `WITH_AVIF=OFF` (`macos/release/build_opencv.sh`, cached wheel); every other option
equals the official wheel's build information (bundled libjpeg-turbo, libpng, libtiff, WebP, OpenJPEG,
OpenEXR, zlib; NEON, Accelerate, Carotene, GCD). Both Mac environments install that wheel
(`make_build_env.sh`). The payload check refuses any GPL video library by name.

## Alternatives considered

- *`opencv-python-headless`:* its macOS wheel links the same FFmpeg.
- *Older OpenCV without FFmpeg:* would differ from Windows and the reading results.
- *Ship it and comply with GPL-3:* not possible for a closed-source product.

## Consequences and risks

- About 20 minutes of OpenCV compilation once per machine (cached).
- A new OpenCV version means rebuilding and re-running the equivalence check before any release.

## Invariants

The Mac OpenCV must decode and encode like the official wheel and give identical reading results.

## Validation

`macos/release/check_opencv_equivalence.py`: 2,059 images decode bit-identically in 7 read modes, JPEG/PNG/WebP
encoders byte-identical on 83 images; 20 sample sets / 1,023 sheets give identical records, CSV and Excel
with either build ([[macos/Mac_Progress|Mac Progress]] section 2).

## Related code and notes

[[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]], `macos/FINDINGS.md` F9,
[[Knowledge/CRATOR/06_Challenges/macOS Portability Challenges|macOS Portability Challenges]].
