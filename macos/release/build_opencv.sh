#!/bin/bash
# Build OpenCV 4.12.0.88 (opencv-python) for Apple silicon WITHOUT FFmpeg, from the official source package.
#
# Why: the PyPI macOS wheel links a Homebrew FFmpeg configured with --enable-gpl --enable-version3
# (libavutil: "GPL version 3 or later") plus x264/x265. A closed-source paid app must not ship that.
# Windows avoids it by leaving out opencv_videoio_ffmpeg; on macOS FFmpeg is linked into cv2 itself,
# so the only clean way is this build. CRATOR reads and writes still images only (JPEG/PNG/TIFF/WebP).
#
# Everything else matches the official macOS wheel (cv2.getBuildInformation() of 4.12.0.88): the same
# version, OpenCV's own bundled image codecs (libjpeg-turbo, libpng, libtiff, libwebp, OpenJPEG, zlib,
# OpenEXR), NEON baseline, Accelerate LAPACK, Carotene HAL, GCD threads, macOS 13 deployment target.
# Only WITH_FFMPEG and WITH_AVIF (an external library CRATOR never uses) are switched off.
#
#   macos/release/build_opencv.sh          # writes the wheel to $CRATOR_WHEELS (default below)
set -euo pipefail
version="4.12.0.88"
# The official source package on PyPI and the SHA-256 PyPI publishes for it.
sdist_url="https://files.pythonhosted.org/packages/ac/71/25c98e634b6bdeca4727c7f6d6927b056080668c5008ad3c8fc9e7f8f6ec/opencv-python-4.12.0.88.tar.gz"
sdist_sha256="8b738389cede219405f6f3880b851efa3415ccd674752219377353f017d2994d"
wheels="${CRATOR_WHEELS:-$HOME/Library/Caches/CRATOR-build/wheels}"
work="$HOME/Library/Caches/CRATOR-build/opencv-$version"
base="$(conda info --base)"
python="${CRATOR_PYTHON:-$base/envs/${CRATOR_CONDA_ENV:-crator_mac}/bin/python}"
mkdir -p "$wheels" "$work"
existing="$(ls "$wheels"/opencv_python-$version-*.whl 2>/dev/null | head -1 || true)"
if [ -n "$existing" ] && [ "${1:-}" != "--force" ]; then
  echo "$existing"
  exit 0
fi
cd "$work"
mkdir -p sdist
archive="sdist/opencv-python-$version.tar.gz"
if [ ! -f "$archive" ] || [ "$(shasum -a 256 "$archive" | awk '{print $1}')" != "$sdist_sha256" ]; then
  curl --fail --location --proto '=https' --tlsv1.2 -s -o "$archive.part" "$sdist_url"
  mv "$archive.part" "$archive"
fi
actual="$(shasum -a 256 "$archive" | awk '{print $1}')"
if [ "$actual" != "$sdist_sha256" ]; then
  echo "opencv-python sdist SHA-256 mismatch: $actual" >&2
  exit 1
fi
echo "opencv-python $version source: $actual"
export MACOSX_DEPLOYMENT_TARGET=13.0 ENABLE_CONTRIB=0 ENABLE_HEADLESS=0 CMAKE_BUILD_PARALLEL_LEVEL="$(sysctl -n hw.ncpu)"
export CMAKE_ARGS="-DWITH_FFMPEG=OFF -DWITH_AVIF=OFF -DWITH_QT=OFF -DWITH_GSTREAMER=OFF"
rm -rf out && mkdir out
PYTHONNOUSERSITE=1 nice -n 10 "$python" -m pip wheel --no-deps --no-binary opencv-python "$archive" -w out -v > build.log 2>&1 \
  || { tail -40 build.log >&2; exit 1; }
wheel="$(ls out/opencv_python-$version-*.whl)"
cp "$wheel" "$wheels/"
echo "$wheels/$(basename "$wheel")"
