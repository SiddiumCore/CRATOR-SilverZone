#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"
REPOSITORY_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
APP_PATH="${1:-$SCRIPT_DIR/dist/CRATOR.app}"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Bundle verification requires macOS." >&2
  exit 1
fi
if [[ ! -d "$APP_PATH" ]]; then
  echo "Application bundle not found: $APP_PATH" >&2
  exit 1
fi
APP_PATH="$(cd "$(dirname "$APP_PATH")" && pwd -P)/$(basename "$APP_PATH")"

CONTENTS="$APP_PATH/Contents"
EXECUTABLE="$CONTENTS/MacOS/CRATOR"
RESOURCE_ROOT="$CONTENTS/Resources"
FRAMEWORK_ROOT="$CONTENTS/Frameworks"
EXPECTED_ARCH="${CRATOR_TARGET_ARCH:-$(uname -m)}"
EXPECTED_BUNDLE_IDENTIFIER="org.crator.omr"
VERIFY_ROOT="${TMPDIR:-/tmp}"
VERIFY_ROOT="${VERIFY_ROOT%/}"
VERIFY_HOME="$(/usr/bin/mktemp -d "$VERIFY_ROOT/crator-bundle-verify.XXXXXX")"

cleanup_verify_home() {
  case "$VERIFY_HOME" in
    "$VERIFY_ROOT"/crator-bundle-verify.*) /bin/rm -rf -- "$VERIFY_HOME" ;;
    *) echo "Refusing to clean unexpected verification directory: $VERIFY_HOME" >&2 ;;
  esac
}
trap cleanup_verify_home EXIT

case "$EXPECTED_ARCH" in
  arm64|x86_64) ;;
  *)
    echo "Unsupported verification architecture: $EXPECTED_ARCH" >&2
    exit 1
    ;;
esac

require_file() {
  if [[ ! -f "$1" ]]; then
    echo "Required bundle file is missing: $1" >&2
    exit 1
  fi
}

require_file "$EXECUTABLE"
require_file "$RESOURCE_ROOT/ui/index.html"
require_file "$RESOURCE_ROOT/gemini_config.json"
require_file "$RESOURCE_ROOT/lib/crator-access-export.jar"
require_file "$RESOURCE_ROOT/licenses/access-export/LICENSE-APACHE-2.0.txt"
require_file "$RESOURCE_ROOT/licenses/access-export/THIRD_PARTY_NOTICES.md"
require_file "$RESOURCE_ROOT/certificates/cacert.pem"

JAVA_BIN="$FRAMEWORK_ROOT/runtime/bin/java"
if [[ ! -x "$JAVA_BIN" ]]; then
  JAVA_BIN="$RESOURCE_ROOT/runtime/bin/java"
fi
if [[ ! -x "$JAVA_BIN" ]]; then
  echo "Bundled Java executable is missing or not executable." >&2
  exit 1
fi

ZBAR_DYLIB=""
for candidate in \
  "$FRAMEWORK_ROOT/native/libzbar.dylib" \
  "$FRAMEWORK_ROOT/native/libzbar.0.dylib"; do
  if [[ -f "$candidate" ]]; then
    ZBAR_DYLIB="$candidate"
    break
  fi
done
if [[ -z "$ZBAR_DYLIB" ]]; then
  echo "Bundled zbar dylib is missing." >&2
  exit 1
fi

CONDA_BIN="${CRATOR_CONDA:-$(command -v conda || true)}"
CONDA_ENV_NAME="${CRATOR_CONDA_ENV:-omr}"
if [[ -n "$CONDA_BIN" && -x "$CONDA_BIN" ]]; then
  CONDA_ENV_PREFIX="$($CONDA_BIN run --no-capture-output -n "$CONDA_ENV_NAME" python -c 'import sys; print(sys.prefix)' 2>/dev/null || true)"
else
  CONDA_ENV_PREFIX=""
fi
CRATOR_VERIFY_PYTHON="${CRATOR_PYTHON:-$CONDA_ENV_PREFIX/bin/python}"
if [[ ! -x "$CRATOR_VERIFY_PYTHON" ]]; then
  echo "Verification Python not found: $CRATOR_VERIFY_PYTHON" >&2
  exit 1
fi
EXPECTED_APP_VERSION="$(
  cd "$REPOSITORY_ROOT"
  "$CRATOR_VERIFY_PYTHON" -c 'from agent.version import APP_VERSION; print(APP_VERSION)'
)"

"$CRATOR_VERIFY_PYTHON" - "$RESOURCE_ROOT/gemini_config.json" <<'PY'
import json
import sys
from pathlib import Path

try:
    payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
except (OSError, ValueError) as exc:
    raise SystemExit(f"The bundled Gemini seed is missing or invalid: {exc}") from None
expected = {"gemini_api_key": ""}
if payload != expected:
    raise SystemExit(
        "The bundled Gemini seed must contain exactly one blank gemini_api_key"
    )
PY

if ! BUNDLE_IDENTIFIER="$(/usr/bin/plutil -extract CFBundleIdentifier raw -o - "$CONTENTS/Info.plist" 2>/dev/null)"; then
  echo "Info.plist does not declare CFBundleIdentifier." >&2
  exit 1
fi
if [[ "$BUNDLE_IDENTIFIER" != "$EXPECTED_BUNDLE_IDENTIFIER" ]]; then
  echo "Unexpected bundle identifier: $BUNDLE_IDENTIFIER (expected $EXPECTED_BUNDLE_IDENTIFIER)" >&2
  exit 1
fi
if ! BUNDLE_SHORT_VERSION="$(/usr/bin/plutil -extract CFBundleShortVersionString raw -o - "$CONTENTS/Info.plist" 2>/dev/null)"; then
  echo "Info.plist does not declare CFBundleShortVersionString." >&2
  exit 1
fi
if ! BUNDLE_BUILD_VERSION="$(/usr/bin/plutil -extract CFBundleVersion raw -o - "$CONTENTS/Info.plist" 2>/dev/null)"; then
  echo "Info.plist does not declare CFBundleVersion." >&2
  exit 1
fi
if [[ "$BUNDLE_SHORT_VERSION" != "$EXPECTED_APP_VERSION" || "$BUNDLE_BUILD_VERSION" != "$EXPECTED_APP_VERSION" ]]; then
  echo "Bundle version mismatch: short=$BUNDLE_SHORT_VERSION build=$BUNDLE_BUILD_VERSION expected=$EXPECTED_APP_VERSION" >&2
  exit 1
fi

if ! MINIMUM_MACOS="$(/usr/bin/plutil -extract LSMinimumSystemVersion raw -o - "$CONTENTS/Info.plist" 2>/dev/null)"; then
  echo "Info.plist does not declare LSMinimumSystemVersion." >&2
  exit 1
fi
if [[ ! "$MINIMUM_MACOS" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]]; then
  echo "Info.plist has an invalid LSMinimumSystemVersion: $MINIMUM_MACOS" >&2
  exit 1
fi

version_greater_than() {
  /usr/bin/awk -v left="$1" -v right="$2" 'BEGIN {
    left_count = split(left, left_parts, ".")
    right_count = split(right, right_parts, ".")
    for (part_index = 1; part_index <= 3; part_index++) {
      left_value = part_index <= left_count ? left_parts[part_index] + 0 : 0
      right_value = part_index <= right_count ? right_parts[part_index] + 0 : 0
      if (left_value > right_value) exit 0
      if (left_value < right_value) exit 1
    }
    exit 1
  }'
}

audit_embedded_reference() {
  local owner="$1"
  local kind="$2"
  local reference="$3"
  case "$reference" in
    @loader_path|@loader_path/*|@rpath|@rpath/*|@executable_path|@executable_path/*)
      return
      ;;
    /usr/lib/*|/System/Library/*)
      return
      ;;
    *)
      echo "Mach-O $kind escapes the application/system boundary: $owner -> $reference" >&2
      exit 1
      ;;
  esac
}

MACHO_COUNT=0
while IFS= read -r -d '' candidate; do
  description="$(/usr/bin/file -b "$candidate")"
  case "$description" in
    Mach-O*) ;;
    *) continue ;;
  esac

  MACHO_COUNT=$((MACHO_COUNT + 1))
  architectures="$(/usr/bin/lipo -archs "$candidate")"
  case " $architectures " in
    *" $EXPECTED_ARCH "*) ;;
    *)
      echo "Mach-O file does not contain the expected $EXPECTED_ARCH slice: $candidate ($architectures)" >&2
      exit 1
      ;;
  esac

  while IFS= read -r deployment_target; do
    if [[ -n "$deployment_target" ]] && version_greater_than "$deployment_target" "$MINIMUM_MACOS"; then
      echo "Mach-O deployment target exceeds LSMinimumSystemVersion: $candidate requires macOS $deployment_target, bundle declares $MINIMUM_MACOS" >&2
      exit 1
    fi
  done < <(/usr/bin/vtool -show-build "$candidate" 2>/dev/null | /usr/bin/awk '/^[[:space:]]*minos / {print $2}')

  if ! dependency_output="$(/usr/bin/otool -L "$candidate" 2>&1)"; then
    echo "Could not inspect Mach-O dependencies: $candidate" >&2
    echo "$dependency_output" >&2
    exit 1
  fi
  while IFS= read -r dependency; do
    [[ -z "$dependency" ]] && continue
    audit_embedded_reference "$candidate" "dependency" "$dependency"
  done < <(printf '%s\n' "$dependency_output" | /usr/bin/awk 'NR > 1 {print $1}')

  if ! load_commands="$(/usr/bin/otool -l "$candidate" 2>&1)"; then
    echo "Could not inspect Mach-O load commands: $candidate" >&2
    echo "$load_commands" >&2
    exit 1
  fi
  while IFS= read -r runtime_path; do
    [[ -z "$runtime_path" ]] && continue
    audit_embedded_reference "$candidate" "rpath" "$runtime_path"
  done < <(printf '%s\n' "$load_commands" | /usr/bin/awk '
    $1 == "cmd" && $2 == "LC_RPATH" { want_path = 1; next }
    want_path && $1 == "path" { print $2; want_path = 0 }
  ')
done < <(/usr/bin/find "$CONTENTS" -type f -print0)

if [[ "$MACHO_COUNT" -eq 0 ]]; then
  echo "Bundle does not contain any Mach-O files." >&2
  exit 1
fi

if ! CODESIGN_VERIFY_OUTPUT="$(/usr/bin/codesign --verify --deep --strict --verbose=2 "$APP_PATH" 2>&1)"; then
  echo "$CODESIGN_VERIFY_OUTPUT" >&2
  exit 1
fi
if ! SIGNATURE_DETAILS="$(/usr/bin/codesign -dv --verbose=4 "$APP_PATH" 2>&1)"; then
  echo "Could not classify the application signature." >&2
  exit 1
fi
if printf '%s\n' "$SIGNATURE_DETAILS" | /usr/bin/grep -q '^Signature=adhoc$'; then
  SIGNATURE_CLASS="ad-hoc"
elif printf '%s\n' "$SIGNATURE_DETAILS" | /usr/bin/grep -q '^Authority=Developer ID Application:'; then
  SIGNATURE_CLASS="Developer ID Application"
else
  SIGNATURE_CLASS="identified (non-ad-hoc, non-Developer-ID)"
fi

STAPLING_STATE="not checked (stapler unavailable)"
if command -v xcrun >/dev/null 2>&1 && /usr/bin/xcrun --find stapler >/dev/null 2>&1; then
  if /usr/bin/xcrun stapler validate "$APP_PATH" >/dev/null 2>&1; then
    STAPLING_STATE="stapled notarization ticket present"
  else
    STAPLING_STATE="no stapled notarization ticket"
  fi
fi

/usr/bin/plutil -lint "$CONTENTS/Info.plist" >/dev/null

VERIFY_WORKSPACE_UI="${CRATOR_VERIFY_WORKSPACE_UI:-auto}"
if [[ "$VERIFY_WORKSPACE_UI" == "auto" ]]; then
  case "$APP_PATH" in
    "$SCRIPT_DIR/dist/CRATOR.app"|"$SCRIPT_DIR/build/"*) VERIFY_WORKSPACE_UI=1 ;;
    *) VERIFY_WORKSPACE_UI=0 ;;
  esac
fi
case "$VERIFY_WORKSPACE_UI" in
  0|1) ;;
  *) echo "CRATOR_VERIFY_WORKSPACE_UI must be 0, 1, or unset." >&2; exit 1 ;;
esac

UI_PARITY_STATE="not requested for an external bundle"
if [[ "$VERIFY_WORKSPACE_UI" -eq 1 ]]; then
  "$CRATOR_VERIFY_PYTHON" - \
    "$REPOSITORY_ROOT/web/dist" \
    "$REPOSITORY_ROOT/docs" \
    "$RESOURCE_ROOT/ui" <<'PY'
import hashlib
import os
import stat
import sys
from pathlib import Path


def file_digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def manifest(root: Path):
    if not root.is_dir():
        raise SystemExit(f"UI directory is missing: {root}")
    records = {}

    def visit(directory: Path, relative: Path) -> None:
        with os.scandir(directory) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                path = Path(entry.path)
                child = relative / entry.name
                key = child.as_posix()
                metadata = entry.stat(follow_symlinks=False)
                if stat.S_ISLNK(metadata.st_mode):
                    records[key] = ("symlink", os.readlink(path))
                elif stat.S_ISDIR(metadata.st_mode):
                    records[key] = ("directory",)
                    visit(path, child)
                elif stat.S_ISREG(metadata.st_mode):
                    records[key] = ("file", metadata.st_size, file_digest(path))
                else:
                    records[key] = ("other", stat.S_IFMT(metadata.st_mode))

    visit(root, Path())
    return records


web_root, docs_root, bundle_root = map(Path, sys.argv[1:])
web = manifest(web_root)
bundle = manifest(bundle_root)
if web != bundle:
    missing = sorted(set(web) - set(bundle))
    extra = sorted(set(bundle) - set(web))
    changed = sorted(key for key in set(web) & set(bundle) if web[key] != bundle[key])
    raise SystemExit(
        "Bundled UI differs from web/dist: "
        f"missing={missing[:10]}, extra={extra[:10]}, changed={changed[:10]}"
    )

docs = manifest(docs_root)
missing = sorted(set(web) - set(docs))
changed = sorted(key for key in set(web) & set(docs) if web[key] != docs[key])
extra = sorted(set(docs) - set(web))
unexpected_extra = [
    key
    for key in extra
    if docs[key][0] != "directory" and Path(key).suffix.lower() != ".md"
]
if missing or changed or unexpected_extra:
    raise SystemExit(
        "docs does not mirror the production UI: "
        f"missing={missing[:10]}, changed={changed[:10]}, "
        f"unexpected_extra={unexpected_extra[:10]}"
    )
PY
  UI_PARITY_STATE="bundle, web/dist, and docs production files match"
fi

"$JAVA_BIN" -version >/dev/null 2>&1
EXPECTED_OPENSSL_VERSION="$("$CRATOR_VERIFY_PYTHON" -c 'import ssl; print(ssl.OPENSSL_VERSION)')"
env -u SSL_CERT_FILE -u SSL_CERT_DIR -u REQUESTS_CA_BUNDLE \
  HOME="$VERIFY_HOME" \
  CRATOR_EXPECTED_OPENSSL_VERSION="$EXPECTED_OPENSSL_VERSION" \
  "$EXECUTABLE" --crator-bundle-self-test >/dev/null 2>&1
# A normal worker import must not initialize Matplotlib.  This isolated HOME
# starts without a font cache, so either the warning or a generated font list
# would prove that an eager pyplot import has returned.
WORKER_HELP_LOG="$VERIFY_HOME/worker-help.log"
HOME="$VERIFY_HOME" "$EXECUTABLE" --crator-worker --help >"$WORKER_HELP_LOG" 2>&1
if /usr/bin/grep -q "Matplotlib is building the font cache" "$WORKER_HELP_LOG"; then
  echo "Worker startup unexpectedly rebuilt the Matplotlib font cache." >&2
  exit 1
fi
MATPLOTLIB_CACHE="$VERIFY_HOME/Library/Caches/org.crator.omr/matplotlib"
if [[ -d "$MATPLOTLIB_CACHE" ]] && \
   /usr/bin/find "$MATPLOTLIB_CACHE" -type f -name 'fontlist-*.json' -print -quit | /usr/bin/grep -q .; then
  echo "Worker startup unexpectedly generated a Matplotlib font list." >&2
  exit 1
fi

echo "Bundle verification passed: $APP_PATH"
echo "  Identity: $BUNDLE_IDENTIFIER $BUNDLE_SHORT_VERSION"
echo "  Architecture: $EXPECTED_ARCH ($MACHO_COUNT Mach-O files checked)"
echo "  Minimum macOS: $MINIMUM_MACOS"
echo "  Signature: $SIGNATURE_CLASS"
echo "  Notarization: $STAPLING_STATE"
echo "  UI parity: $UI_PARITY_STATE"
