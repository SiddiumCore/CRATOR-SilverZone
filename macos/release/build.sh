#!/bin/bash
# Build OMR CRATOR.app. Examples:
#   macos/release/build.sh --mode test --entitlement paid                  # TEST keys: NEVER PUBLISH
#   macos/release/build.sh --mode production --entitlement paid --unsigned # then macos/release/sign_release.sh
# Uses the crator_mac conda environment (macos/release/make_build_env.sh). See macos/PACKAGING.md.
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
python="${CRATOR_PYTHON:-$(conda info --base 2>/dev/null || echo /opt/miniconda3)/envs/${CRATOR_CONDA_ENV:-crator_mac}/bin/python}"
[ -x "$python" ] || { echo "Python not found: $python (run macos/release/make_build_env.sh)" >&2; exit 1; }
cd "$repo"
exec env PYTHONNOUSERSITE=1 PYTHONPATH="$repo" "$python" -m macos.release.build_release_mac "$@"
