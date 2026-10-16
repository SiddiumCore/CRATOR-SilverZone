#!/bin/bash
# Run CRATOR from source on a Mac (development): double-click in Finder or run in Terminal.
# Uses the crator_mac environment (macos/release/make_build_env.sh). Licensing is off in source runs
# unless CRATOR_LICENSING=enforce is set. The browser opens on http://127.0.0.1:5757.
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python="${CRATOR_PYTHON:-$(conda info --base 2>/dev/null || echo /opt/miniconda3)/envs/${CRATOR_CONDA_ENV:-crator_mac}/bin/python}"
[ -x "$python" ] || { echo "Python not found: $python (run macos/release/make_build_env.sh)"; exit 1; }
cd "$repo"
exec env PYTHONNOUSERSITE=1 PYTHONPATH="$repo" "$python" -m macos.launcher "$@"
