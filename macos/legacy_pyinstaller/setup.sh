#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"
CONDA_BIN="${CRATOR_CONDA:-$(command -v conda || true)}"
CONDA_ENV_NAME="${CRATOR_CONDA_ENV:-omr}"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This setup is for macOS only." >&2
  exit 1
fi

if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew is required for the build toolchain. Install it from https://brew.sh and run this script again." >&2
  exit 1
fi
if [[ -z "$CONDA_BIN" || ! -x "$CONDA_BIN" ]]; then
  echo "Conda is required. Install Miniconda/Anaconda and run this script again." >&2
  exit 1
fi
if [[ ! "$CONDA_ENV_NAME" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "CRATOR_CONDA_ENV must be a named Conda environment: $CONDA_ENV_NAME" >&2
  exit 1
fi

for formula in zbar openjdk@17 maven; do
  if ! brew list --versions "$formula" >/dev/null 2>&1; then
    echo "Installing $formula..."
    brew install "$formula"
  fi
done

JAVA_PREFIX="$(brew --prefix openjdk@17)"
export JAVA_HOME="$JAVA_PREFIX/libexec/openjdk.jdk/Contents/Home"
export PATH="$JAVA_HOME/bin:$(brew --prefix maven)/bin:$PATH"

if ! "$CONDA_BIN" run --no-capture-output -n "$CONDA_ENV_NAME" \
  python -c 'import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 11) else 1)' \
  >/dev/null 2>&1; then
  echo "Creating Conda environment '$CONDA_ENV_NAME' with Python 3.11..."
  "$CONDA_BIN" create --yes --name "$CONDA_ENV_NAME" python=3.11 pip
fi

CONDA_ENV_PREFIX="$($CONDA_BIN run --no-capture-output -n "$CONDA_ENV_NAME" python -c 'import sys; print(sys.prefix)')"
PYTHON_BIN="$CONDA_ENV_PREFIX/bin/python"

validate_conda_environment() {
  "$PYTHON_BIN" - "$CONDA_ENV_PREFIX" "$CONDA_ENV_NAME" "$(uname -m)" <<'PY'
import platform
import ssl
import sys
from pathlib import Path

expected_prefix = Path(sys.argv[1]).resolve()
expected_name = sys.argv[2]
expected_arch = sys.argv[3]
valid = (
    sys.version_info[:2] == (3, 11)
    and platform.machine() == expected_arch
    and Path(sys.prefix).resolve() == expected_prefix
    and expected_prefix.name == expected_name
    and bool(ssl.OPENSSL_VERSION)
)
raise SystemExit(0 if valid else 1)
PY
}

if ! validate_conda_environment; then
  echo "Conda environment '$CONDA_ENV_NAME' failed its Python 3.11/$(uname -m) provenance check." >&2
  exit 1
fi

export PYTHONNOUSERSITE=1
"$PYTHON_BIN" -m pip install --upgrade pip
"$PYTHON_BIN" -m pip install --requirement "$SCRIPT_DIR/requirements-macos.txt"
"$PYTHON_BIN" -c 'import PyInstaller, certifi, cv2, fastapi, flake8, freezegun, matplotlib, pandas, pre_commit, pytest_mock, pyzbar, ssl, syrupy, uvicorn; assert ssl.create_default_context().get_ca_certs()'

echo "Building the macOS Access export helper..."
"$SCRIPT_DIR/access_export/build_helper.sh"

echo
echo "macOS Conda environment is ready: $CONDA_ENV_NAME ($CONDA_ENV_PREFIX)"
echo "Activate it with: conda activate $CONDA_ENV_NAME"
echo "Run $SCRIPT_DIR/run_source.command for a source launch."
echo "Run $SCRIPT_DIR/build_app.sh to create the self-contained application."
