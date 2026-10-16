#!/bin/bash
# Run the macOS release gates against a built app (see mac_gates.py for the modes):
#   macos/release/gates/run_gates.sh --app "macos/dist/<build>/OMR CRATOR.app" --mode all [--owner-scans <folder>]
# Licensing/updates/samples need a TEST build and: macos/release/gates/test_licence_server.sh start
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)"
python="${CRATOR_TEST_PYTHON:-$(conda info --base 2>/dev/null || echo /opt/miniconda3)/envs/crator_mac_test/bin/python}"
cd "$repo"
exec env PYTHONNOUSERSITE=1 PYTHONPATH="$repo" CRATOR_TEST_PYTHON="$python" "$python" -m macos.release.gates.mac_gates "$@"
