#!/bin/bash
# Run CRATOR's test suites on a Mac without touching the real login Keychain.
#
#   ./macos/run_tests.sh                 # shared tests/ + macos/tests
#   ./macos/run_tests.sh tests/test_x.py # any pytest arguments
#
# Uses the crator_mac_test conda environment (macos/release/make_build_env.sh) unless CRATOR_PYTHON is set.
# The mac_guard plugin swaps the Keychain for a temporary folder (see macos/tests/mac_guard.py);
# afterwards this script checks that the number of CRATOR items in the login Keychain did not change.
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python="${CRATOR_PYTHON:-}"
if [ -z "$python" ]; then
  conda_base="$(conda info --base 2>/dev/null || echo /opt/miniconda3)"
  python="$conda_base/envs/${CRATOR_CONDA_ENV:-crator_mac_test}/bin/python"
fi
[ -x "$python" ] || { echo "Python not found: $python (run macos/release/make_build_env.sh)" >&2; exit 1; }

count_items() {
  /usr/bin/security dump-keychain 2>/dev/null | grep -c '"svce"<blob>="CRATOR' || true
}
before="$(count_items)"
cd "$repo"
args=("$@")
[ ${#args[@]} -gt 0 ] || args=(tests macos/tests)
# A short temporary root, like Windows' (the default macOS one is ~95 characters before a test's own
# folders, which trips the Windows updater's path budgets that some shared tests exercise).
# pytest empties this dedicated folder at the start of every run.
basetemp="$HOME/Library/Caches/CRATOR-tests/run"
# The real Access (.accdb) round trip needs Java + the Jackcess helper: use the ones the release build made.
java="$HOME/Library/Caches/CRATOR-nuitka/java/jlink-runtime/bin/java"
jar="$repo/macos/access_export/java/target/crator-access-export.jar"
if [ -z "${CRATOR_JAVA:-}" ] && [ -x "$java" ] && [ -f "$jar" ]; then
  export CRATOR_JAVA="$java" CRATOR_ACCESS_EXPORT_JAR="$jar"
fi
mkdir -p "$(dirname "$basetemp")"
set +e
PYTHONNOUSERSITE=1 PYTHONPATH="$repo" "$python" -m pytest -p no:cacheprovider -o addopts="" \
  -p macos.tests.mac_guard --basetemp "$basetemp" "${args[@]}"
status=$?
set -e
after="$(count_items)"
if [ "$before" != "$after" ]; then
  echo "WARNING: the login Keychain's CRATOR items changed during the tests ($before -> $after)." >&2
  exit 3
fi
exit $status
