#!/bin/bash
# Create (or recreate with --force) the two Mac environments, both from conda-forge Python 3.10.22:
#   crator_mac       release builds: the pinned runtime packages + Nuitka (requirements-mac-build.txt)
#   crator_mac_test  the same pins + test tools (requirements-mac-test.txt), for macos/run_tests.sh
# Runtime versions equal the Windows release environment (build/nuitka/requirements-build.txt).
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
base="$(conda info --base)"
source "$base/etc/profile.d/conda.sh"
force=0; [ "${1:-}" = "--force" ] && force=1
make_env() {
  local name="$1" requirements="$2"
  if conda env list | awk '{print $1}' | grep -qx "$name"; then
    if [ "$force" = 1 ]; then conda env remove -y -n "$name" >/dev/null; else
      echo "$name exists; checking it"; conda activate "$name"
      PYTHONNOUSERSITE=1 python -m pip install --no-cache-dir -q -r "$requirements"
      install_opencv; python -m pip check; conda deactivate; return; fi
  fi
  conda create -y -q -n "$name" -c conda-forge --override-channels python=3.10.22 pip >/dev/null
  conda activate "$name"
  PYTHONNOUSERSITE=1 python -m pip install --no-cache-dir -q -r "$requirements"
  install_opencv
  python -m pip check
  conda deactivate
  echo "$name ready"
}
install_opencv() {
  # OpenCV 4.12.0.88 built here without FFmpeg (build_opencv.sh); same version as Windows.
  local wheel
  wheel="$(CRATOR_PYTHON="$(command -v python)" "$here/build_opencv.sh" | tail -1)"
  PYTHONNOUSERSITE=1 python -m pip install --no-cache-dir -q --no-deps --force-reinstall "$wheel"
  python - <<'PY'
import cv2
info = cv2.getBuildInformation()
assert cv2.__version__ == "4.12.0" and "FFMPEG" not in info and "AVIF" not in info.split("Video I/O")[0].split("Media I/O")[1], "wrong OpenCV"
PY
}
make_env crator_mac "$here/requirements-mac-build.txt"
make_env crator_mac_test "$here/requirements-mac-test.txt"
# Browsers for the `ui` release gate (WebKit = Safari's engine), kept in ~/Library/Caches/ms-playwright.
"$base/envs/crator_mac_test/bin/python" -m playwright install webkit chromium
# The release build compiles with clang (Xcode Command Line Tools); ccache makes rebuilds fast.
xcode-select -p >/dev/null || { echo "Install the Xcode Command Line Tools: xcode-select --install" >&2; exit 1; }
command -v ccache >/dev/null || echo "Optional: brew install ccache (much faster rebuilds)"
command -v mvn >/dev/null || echo "Required for the Access helper: brew install maven"
command -v node >/dev/null || echo "Required for the UI build: brew install node"
