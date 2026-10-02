#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"
REPOSITORY_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
CONDA_BIN="${CRATOR_CONDA:-$(command -v conda || true)}"
CONDA_ENV_NAME="${CRATOR_CONDA_ENV:-omr}"
if [[ -n "$CONDA_BIN" && -x "$CONDA_BIN" ]]; then
  CONDA_ENV_PREFIX="$($CONDA_BIN run --no-capture-output -n "$CONDA_ENV_NAME" python -c 'import sys; print(sys.prefix)' 2>/dev/null || true)"
else
  CONDA_ENV_PREFIX=""
fi
PYTHON_BIN="${CRATOR_PYTHON:-$CONDA_ENV_PREFIX/bin/python}"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This launcher is for macOS only." >&2
  exit 1
fi
if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Conda environment '$CONDA_ENV_NAME' was not found." >&2
  echo "Run $SCRIPT_DIR/setup.sh first." >&2
  exit 1
fi

if command -v brew >/dev/null 2>&1; then
  ZBAR_PREFIX="$(brew --prefix zbar 2>/dev/null || true)"
  if [[ -n "$ZBAR_PREFIX" ]]; then
    export DYLD_FALLBACK_LIBRARY_PATH="$ZBAR_PREFIX/lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
  fi
  JAVA_PREFIX="$(brew --prefix openjdk@17 2>/dev/null || true)"
  if [[ -n "$JAVA_PREFIX" ]]; then
    export CRATOR_JAVA_HOME="${CRATOR_JAVA_HOME:-$JAVA_PREFIX/libexec/openjdk.jdk/Contents/Home}"
  fi
fi

ACCESS_JAR="$SCRIPT_DIR/access_export/java/target/crator-access-export.jar"
if [[ -f "$ACCESS_JAR" ]]; then
  export CRATOR_ACCESS_EXPORT_JAR="${CRATOR_ACCESS_EXPORT_JAR:-$ACCESS_JAR}"
fi

export PYTHONNOUSERSITE=1
cd "$REPOSITORY_ROOT"
exec "$PYTHON_BIN" -m macos.launcher "$@"
