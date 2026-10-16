#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"
REPOSITORY_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
WEB_ROOT="$REPOSITORY_ROOT/web"
CONDA_BIN="${CRATOR_CONDA:-$(command -v conda || true)}"
CONDA_ENV_NAME="${CRATOR_CONDA_ENV:-omr}"
if [[ -n "$CONDA_BIN" && -x "$CONDA_BIN" ]]; then
  CONDA_ENV_PREFIX="$($CONDA_BIN run --no-capture-output -n "$CONDA_ENV_NAME" python -c 'import sys; print(sys.prefix)' 2>/dev/null || true)"
else
  CONDA_ENV_PREFIX=""
fi
PYTHON_BIN="${CRATOR_PYTHON:-$CONDA_ENV_PREFIX/bin/python}"
BUILD_ROOT="$SCRIPT_DIR/build"
DIST_ROOT="$SCRIPT_DIR/dist"
JAVA_PROJECT="$SCRIPT_DIR/access_export/java"
ACCESS_JAR="$SCRIPT_DIR/access_export/lib/crator-access-export.jar"
JAVA_RUNTIME="$BUILD_ROOT/runtime"
PUBLISHED_APP_PATH="$DIST_ROOT/CRATOR.app"
CANDIDATE_ROOT=""
PUBLISH_ACTIVE=0
PUBLISH_ORIGINAL=()

cleanup_candidate_root() {
  if [[ -z "$CANDIDATE_ROOT" ]]; then
    return
  fi
  case "$CANDIDATE_ROOT" in
    "$BUILD_ROOT"/.release-candidate.*) /bin/rm -rf -- "$CANDIDATE_ROOT" ;;
    *) echo "Refusing to clean unexpected candidate path: $CANDIDATE_ROOT" >&2 ;;
  esac
}

cleanup_on_exit() {
  local exit_status=$?
  # Disable the EXIT trap before doing recovery so an explicit exit below
  # cannot invoke this function recursively.
  trap - EXIT
  set +e
  if [[ "${PUBLISH_ACTIVE:-0}" -eq 1 ]]; then
    rollback_published_artifacts
  fi
  cleanup_candidate_root
  exit "$exit_status"
}
trap cleanup_on_exit EXIT

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "CRATOR.app can only be built on macOS." >&2
  exit 1
fi
if [[ ! -x "$PYTHON_BIN" ]]; then
	echo "Conda environment '$CONDA_ENV_NAME' was not found." >&2
	echo "Run $SCRIPT_DIR/setup.sh first." >&2
	exit 1
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "npm is required to compile the current CRATOR UI." >&2
  exit 1
fi
if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew is needed by the macOS build. Run macos/setup.sh first." >&2
  exit 1
fi

ZBAR_PREFIX="$(brew --prefix zbar)"
JAVA_PREFIX="$(brew --prefix openjdk@17)"
MAVEN_BIN="$(brew --prefix maven)/bin/mvn"
JAVA_HOME="${CRATOR_JAVA_HOME:-$JAVA_PREFIX/libexec/openjdk.jdk/Contents/Home}"
export JAVA_HOME
export PATH="$JAVA_HOME/bin:$(dirname "$MAVEN_BIN"):$PATH"
export PYTHONNOUSERSITE=1
export CRATOR_TARGET_ARCH="${CRATOR_TARGET_ARCH:-$(uname -m)}"

for executable in "$JAVA_HOME/bin/java" "$JAVA_HOME/bin/jdeps" "$JAVA_HOME/bin/jlink" "$MAVEN_BIN"; do
  if [[ ! -x "$executable" ]]; then
    echo "Required build tool is missing: $executable" >&2
    exit 1
  fi
done

# Fail before generating UI or application artifacts if the dedicated Mac seed
# is malformed or contains a credential.  The post-build verifier repeats this
# check against the bundled copy as a defense-in-depth release gate.
MAC_GEMINI_SEED="$SCRIPT_DIR/resources/gemini_config.json"
"$PYTHON_BIN" - "$MAC_GEMINI_SEED" <<'PY'
import json
import sys
from pathlib import Path

seed_path = Path(sys.argv[1])
try:
    payload = json.loads(seed_path.read_text(encoding="utf-8"))
except (OSError, ValueError) as exc:
    raise SystemExit(f"The macOS Gemini seed is missing or invalid: {exc}") from None
expected = {"gemini_api_key": ""}
if payload != expected:
    raise SystemExit(
        "The macOS Gemini seed must contain exactly one blank gemini_api_key"
    )
PY

if [[ ! -d "$WEB_ROOT/node_modules" ]]; then
  (cd "$WEB_ROOT" && npm ci)
fi
echo "Building the current React UI..."
(cd "$WEB_ROOT" && npm run build)
if [[ ! -f "$WEB_ROOT/dist/index.html" ]]; then
  echo "The React build did not produce web/dist/index.html." >&2
  exit 1
fi
# GitHub Pages intentionally mirrors the production UI while retaining any
# documentation-only files already present under docs/.
DOCS_ASSETS="$REPOSITORY_ROOT/docs/assets"
case "$DOCS_ASSETS" in
  "$REPOSITORY_ROOT/docs/assets") /bin/rm -rf -- "$DOCS_ASSETS" ;;
  *) echo "Refusing to clean unexpected docs asset path: $DOCS_ASSETS" >&2; exit 1 ;;
esac
/bin/cp -R "$WEB_ROOT/dist/." "$REPOSITORY_ROOT/docs/"

"$PYTHON_BIN" - "$CONDA_ENV_PREFIX" "$CONDA_ENV_NAME" "$CRATOR_TARGET_ARCH" <<'PY'
import platform
import ssl
import sys
from pathlib import Path

expected_prefix = Path(sys.argv[1]).resolve()
expected_name = sys.argv[2]
expected_arch = sys.argv[3]
errors = []
if sys.version_info[:2] != (3, 11):
    errors.append(f"expected Python 3.11, found {sys.version.split()[0]}")
if platform.machine() != expected_arch:
    errors.append(f"expected {expected_arch}, found {platform.machine()}")
if Path(sys.prefix).resolve() != expected_prefix or expected_prefix.name != expected_name:
    errors.append(f"interpreter prefix is {Path(sys.prefix).resolve()}, expected Conda environment {expected_prefix}")
try:
    if not ssl.create_default_context().get_ca_certs():
        errors.append("Python SSL trust store is empty")
except Exception as exc:
    errors.append(f"Python SSL initialization failed: {exc}")
if errors:
    raise SystemExit("Invalid CRATOR Conda build interpreter:\n- " + "\n- ".join(errors) + "\nRun macos/setup.sh.")
PY

"$PYTHON_BIN" -c 'import PyInstaller, certifi, cv2, fastapi, matplotlib, pandas, pyzbar, ssl, uvicorn'

echo "Building the shaded Jackcess helper..."
"$SCRIPT_DIR/access_export/build_helper.sh"
if [[ ! -f "$ACCESS_JAR" ]]; then
  echo "Maven did not produce $ACCESS_JAR" >&2
  exit 1
fi

mkdir -p "$BUILD_ROOT" "$DIST_ROOT"
CANDIDATE_ROOT="$(/usr/bin/mktemp -d "$BUILD_ROOT/.release-candidate.XXXXXX")"
CANDIDATE_DIST="$CANDIDATE_ROOT/dist"
APP_PATH="$CANDIDATE_DIST/CRATOR.app"
mkdir -p "$CANDIDATE_DIST"
MODULES="$($JAVA_HOME/bin/jdeps \
  --ignore-missing-deps \
  --multi-release 17 \
  --print-module-deps \
  "$ACCESS_JAR")"
if [[ -z "$MODULES" ]]; then
  MODULES="java.base,java.logging"
fi

# Only this generated runtime is removed. Source files and Windows artifacts are
# outside the validated macos/build path and can never match this guard.
case "$JAVA_RUNTIME" in
  "$SCRIPT_DIR/build/"*) rm -rf -- "$JAVA_RUNTIME" ;;
  *) echo "Refusing to clean unexpected runtime path: $JAVA_RUNTIME" >&2; exit 1 ;;
esac

echo "Creating the trimmed Java runtime ($MODULES)..."
"$JAVA_HOME/bin/jlink" \
  --add-modules "$MODULES" \
  --bind-services \
  --compress=2 \
  --no-header-files \
  --no-man-pages \
  --strip-debug \
  --output "$JAVA_RUNTIME"

if [[ ! -d "$JAVA_RUNTIME/legal" ]]; then
  echo "The generated Java runtime is missing its required legal notices." >&2
  exit 1
fi

"$SCRIPT_DIR/create_icon.sh"

export CRATOR_ACCESS_EXPORT_JAR="$ACCESS_JAR"
export CRATOR_JAVA_RUNTIME_DIR="$JAVA_RUNTIME"
export CRATOR_ZBAR_LIBRARY="$ZBAR_PREFIX/lib/libzbar.dylib"
export CRATOR_APP_ICON="$BUILD_ROOT/CRATOR.icns"
export CRATOR_HOMEBREW="$(command -v brew)"
export CRATOR_MINIMUM_MACOS="${CRATOR_MINIMUM_MACOS:-26.0}"

if [[ ! "$CRATOR_MINIMUM_MACOS" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]]; then
  echo "CRATOR_MINIMUM_MACOS must be a version such as 26.0: $CRATOR_MINIMUM_MACOS" >&2
  exit 1
fi

echo "Packaging CRATOR.app for $CRATOR_TARGET_ARCH (macOS $CRATOR_MINIMUM_MACOS+)..."
"$PYTHON_BIN" -m PyInstaller \
  --noconfirm \
  --clean \
  --workpath "$BUILD_ROOT/pyinstaller" \
  --distpath "$CANDIDATE_DIST" \
  "$SCRIPT_DIR/CRATOR-macOS.spec"

if [[ ! -x "$APP_PATH/Contents/MacOS/CRATOR" ]]; then
  echo "PyInstaller did not produce a runnable CRATOR.app." >&2
  exit 1
fi

# PyInstaller sees two OpenSSL 3 providers: Conda's Python runtime and the
# private copies shipped inside the OpenCV wheel.  Keep OpenCV's copies in its
# own directory, but make the top-level libraries used by Python's `_ssl`
# extension come from the validated `omr` Conda environment.
for ssl_library_name in libssl.3.dylib libcrypto.3.dylib; do
  ssl_source="$CONDA_ENV_PREFIX/lib/$ssl_library_name"
  ssl_destination="$APP_PATH/Contents/Frameworks/$ssl_library_name"
  if [[ ! -f "$ssl_source" ]]; then
    echo "Conda SSL library is missing: $ssl_source" >&2
    exit 1
  fi
  /bin/cp -f "$ssl_source" "$ssl_destination"
done

# PyInstaller rewrites the Java launcher's search path so libjli is loaded from
# Contents/Frameworks.  libjli then infers the wrong Java home and the embedded
# VM crashes during startup.  Restore the jlink launcher's native search paths;
# the complete runtime is preserved under Frameworks/runtime (with Resources
# cross-links for its data files).
JAVA_LAUNCHER="$APP_PATH/Contents/Frameworks/runtime/bin/java"
if [[ ! -x "$JAVA_LAUNCHER" ]]; then
  echo "Packaged Java launcher is missing: $JAVA_LAUNCHER" >&2
  exit 1
fi
if /usr/bin/otool -l "$JAVA_LAUNCHER" | /usr/bin/grep -q '@loader_path/../..'; then
  /usr/bin/install_name_tool -delete_rpath '@loader_path/../..' "$JAVA_LAUNCHER"
fi
for runtime_rpath in '@loader_path/server' '@loader_path/.' '@loader_path/../lib'; do
  if ! /usr/bin/otool -l "$JAVA_LAUNCHER" | /usr/bin/grep -q "path $runtime_rpath "; then
    /usr/bin/install_name_tool -add_rpath "$runtime_rpath" "$JAVA_LAUNCHER"
  fi
done

SIGNING_IDENTITY="${CRATOR_CODESIGN_IDENTITY:--}"
if [[ "$SIGNING_IDENTITY" == "-" ]]; then
  /usr/bin/codesign --force --deep --sign - "$APP_PATH"
else
	JAVA_ENTITLEMENTS="${CRATOR_JAVA_ENTITLEMENTS:-$SCRIPT_DIR/java_runtime.entitlements.plist}"
	if [[ ! -f "$JAVA_ENTITLEMENTS" ]]; then
	  echo "Java runtime entitlements are missing: $JAVA_ENTITLEMENTS" >&2
	  exit 1
	fi
	while IFS= read -r -d '' nested_code; do
	  case "$(/usr/bin/file -b "$nested_code")" in
	    Mach-O*)
	      /usr/bin/codesign --force --options runtime --timestamp \
	        --entitlements "$JAVA_ENTITLEMENTS" --sign "$SIGNING_IDENTITY" "$nested_code"
	      ;;
	  esac
	done < <(/usr/bin/find "$APP_PATH/Contents/Frameworks/runtime" -type f -print0)
	for ssl_library_name in libssl.3.dylib libcrypto.3.dylib; do
	  /usr/bin/codesign --force --options runtime --timestamp --sign "$SIGNING_IDENTITY" \
	    "$APP_PATH/Contents/Frameworks/$ssl_library_name"
	done
  # PyInstaller has already signed the remaining nested Mach-O files with this
  # identity. Sign the outer bundle last without --deep so the Java-specific
  # JIT entitlements above are preserved.
  SIGN_ARGUMENTS=(--force --options runtime --timestamp --sign "$SIGNING_IDENTITY")
  if [[ -n "${CRATOR_ENTITLEMENTS:-}" ]]; then
    SIGN_ARGUMENTS+=(--entitlements "$CRATOR_ENTITLEMENTS")
  fi
  /usr/bin/codesign "${SIGN_ARGUMENTS[@]}" "$APP_PATH"
fi

CRATOR_VERIFY_WORKSPACE_UI=1 "$SCRIPT_DIR/verify_bundle.sh" "$APP_PATH"

APP_VERSION="$(cd "$REPOSITORY_ROOT" && "$PYTHON_BIN" -c 'from agent.version import APP_VERSION; print(APP_VERSION)')"
ARCHIVE_NAME="CRATOR-macOS-$APP_VERSION-$CRATOR_TARGET_ARCH.zip"
STABLE_ARCHIVE_NAME="CRATOR-macOS-$CRATOR_TARGET_ARCH.zip"
CANDIDATE_ARCHIVE_PATH="$CANDIDATE_ROOT/$ARCHIVE_NAME"
CANDIDATE_STABLE_ARCHIVE_PATH="$CANDIDATE_ROOT/$STABLE_ARCHIVE_NAME"
ARCHIVE_PATH="$DIST_ROOT/$ARCHIVE_NAME"
STABLE_ARCHIVE_PATH="$DIST_ROOT/$STABLE_ARCHIVE_NAME"

/usr/bin/ditto -c -k --sequesterRsrc --keepParent \
  "$APP_PATH" "$CANDIDATE_ARCHIVE_PATH"
/bin/cp -f "$CANDIDATE_ARCHIVE_PATH" "$CANDIDATE_STABLE_ARCHIVE_PATH"

validate_candidate_archive() {
  local archive_path="$1"
  /usr/bin/unzip -tq "$archive_path" >/dev/null
  "$PYTHON_BIN" - "$archive_path" <<'PY'
import sys
import zipfile
from pathlib import PurePosixPath

archive_path = sys.argv[1]
with zipfile.ZipFile(archive_path) as archive:
    names = [entry.filename.replace("\\", "/") for entry in archive.infolist()]
if not names:
    raise SystemExit(f"Archive is empty: {archive_path}")
roots = set()
for raw in names:
    path = PurePosixPath(raw)
    if not raw or raw.startswith("/") or any(part in {"", ".", ".."} for part in path.parts):
        raise SystemExit(f"Archive contains an unsafe path: {raw!r}")
    roots.add(path.parts[0])
if "CRATOR.app" not in roots or not roots.issubset({"CRATOR.app", "__MACOSX"}):
    raise SystemExit(f"Archive has unexpected roots: {sorted(roots)}")
PY
}

validate_candidate_archive "$CANDIDATE_ARCHIVE_PATH"
validate_candidate_archive "$CANDIDATE_STABLE_ARCHIVE_PATH"
if ! /usr/bin/cmp -s "$CANDIDATE_ARCHIVE_PATH" "$CANDIDATE_STABLE_ARCHIVE_PATH"; then
  echo "Versioned and stable-name macOS archives are not byte-identical." >&2
  exit 1
fi

EXTRACT_ROOT="$CANDIDATE_ROOT/extracted"
mkdir -p "$EXTRACT_ROOT"
/usr/bin/ditto -x -k "$CANDIDATE_ARCHIVE_PATH" "$EXTRACT_ROOT"
EXTRACTED_APP_PATH="$EXTRACT_ROOT/CRATOR.app"
if [[ ! -x "$EXTRACTED_APP_PATH/Contents/MacOS/CRATOR" ]]; then
  echo "The candidate ZIP did not extract a runnable CRATOR.app." >&2
  exit 1
fi

# Compare every regular-file digest and symlink target. `ditto` normalizes some
# permission bits during ZIP extraction; the verifier separately checks that
# required launchers remain executable and that the extracted signature seals.
"$PYTHON_BIN" - "$APP_PATH" "$EXTRACTED_APP_PATH" <<'PY'
import hashlib
import os
import stat
import sys
from pathlib import Path


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def payload(root: Path):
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
                    records[key] = (
                        "file",
                        metadata.st_size,
                        digest(path),
                    )
                else:
                    records[key] = ("other", stat.S_IFMT(metadata.st_mode))

    visit(root, Path())
    return records


source = payload(Path(sys.argv[1]))
extracted = payload(Path(sys.argv[2]))
if source != extracted:
    missing = sorted(set(source) - set(extracted))
    extra = sorted(set(extracted) - set(source))
    changed = sorted(key for key in set(source) & set(extracted) if source[key] != extracted[key])
    raise SystemExit(
        "Extracted app payload differs from the signed candidate: "
        f"missing={missing[:10]}, extra={extra[:10]}, changed={changed[:10]}"
    )
PY

CRATOR_VERIFY_WORKSPACE_UI=1 "$SCRIPT_DIR/verify_bundle.sh" "$EXTRACTED_APP_PATH"

# Publication is a bounded three-file transaction. Existing artifacts stay in
# place until every candidate check above has passed. Each target is renamed on
# the same filesystem; if a later rename fails, earlier targets are rolled back.
PUBLISH_TOKEN="$$.$RANDOM"
# Publish the app last so an interrupted transaction keeps the currently
# launchable application in place for as long as possible.
PUBLISH_SOURCES=("$CANDIDATE_ARCHIVE_PATH" "$CANDIDATE_STABLE_ARCHIVE_PATH" "$APP_PATH")
PUBLISH_TARGETS=("$ARCHIVE_PATH" "$STABLE_ARCHIVE_PATH" "$PUBLISHED_APP_PATH")
PUBLISH_BACKUPS=()

remove_exact_published_candidate() {
  local path="$1"
  case "$path" in
    "$PUBLISHED_APP_PATH") /bin/rm -rf -- "$path" ;;
    "$ARCHIVE_PATH"|"$STABLE_ARCHIVE_PATH") /bin/rm -f -- "$path" ;;
    *) echo "Refusing to remove unexpected release path during rollback: $path" >&2; return 1 ;;
  esac
}

rollback_published_artifacts() {
  local rollback_index rollback_target rollback_backup rollback_original
  local rollback_failed=0
  for ((rollback_index = ${#PUBLISH_TARGETS[@]} - 1; rollback_index >= 0; rollback_index--)); do
    rollback_target="${PUBLISH_TARGETS[$rollback_index]}"
    rollback_backup="${PUBLISH_BACKUPS[$rollback_index]}"
    rollback_original="${PUBLISH_ORIGINAL[$rollback_index]:-0}"
    if [[ -e "$rollback_backup" || -L "$rollback_backup" ]]; then
      if ! remove_exact_published_candidate "$rollback_target"; then
        rollback_failed=1
      fi
      if ! /bin/mv -- "$rollback_backup" "$rollback_target"; then
        echo "Manual recovery required from $rollback_backup" >&2
        rollback_failed=1
      fi
    elif [[ "$rollback_original" -eq 0 ]]; then
      # No previous artifact existed. If a rename completed just before an
      # interruption, remove the newly visible candidate even if Bash did not
      # get as far as recording the completed stage.
      if ! remove_exact_published_candidate "$rollback_target"; then
        rollback_failed=1
      fi
    fi
  done
  return "$rollback_failed"
}

for index in "${!PUBLISH_TARGETS[@]}"; do
  target="${PUBLISH_TARGETS[$index]}"
  backup="$DIST_ROOT/.$(/usr/bin/basename "$target").$PUBLISH_TOKEN.previous"
  case "$backup" in
    "$DIST_ROOT"/.*."$PUBLISH_TOKEN".previous) ;;
    *) echo "Refusing unexpected release backup path: $backup" >&2; exit 1 ;;
  esac
  if [[ -e "$backup" || -L "$backup" ]]; then
    echo "Release backup path already exists: $backup" >&2
    exit 1
  fi
  PUBLISH_BACKUPS[$index]="$backup"
  if [[ -e "$target" || -L "$target" ]]; then
    PUBLISH_ORIGINAL[$index]=1
  else
    PUBLISH_ORIGINAL[$index]=0
  fi
done

PUBLISH_ACTIVE=1
for index in "${!PUBLISH_TARGETS[@]}"; do
  source_path="${PUBLISH_SOURCES[$index]}"
  target="${PUBLISH_TARGETS[$index]}"
  backup="${PUBLISH_BACKUPS[$index]}"
  if [[ -e "$target" || -L "$target" ]]; then
    if ! /bin/mv -- "$target" "$backup"; then
      echo "Could not stage the existing artifact for replacement: $target" >&2
      exit 1
    fi
  fi
  if ! /bin/mv -- "$source_path" "$target"; then
    echo "Could not publish candidate artifact: $target" >&2
    exit 1
  fi
done

# Commit only after the names visible to users retain the same integrity
# properties that were proved in the private candidate directory. Until this
# point the EXIT trap can restore every previous artifact.
validate_candidate_archive "$ARCHIVE_PATH"
validate_candidate_archive "$STABLE_ARCHIVE_PATH"
if ! /usr/bin/cmp -s "$ARCHIVE_PATH" "$STABLE_ARCHIVE_PATH"; then
  echo "Published versioned and stable-name archives are not byte-identical." >&2
  exit 1
fi
if [[ ! -x "$PUBLISHED_APP_PATH/Contents/MacOS/CRATOR" ]]; then
  echo "Published application launcher is missing or not executable." >&2
  exit 1
fi
PUBLISH_ACTIVE=0

for index in "${!PUBLISH_TARGETS[@]}"; do
  backup="${PUBLISH_BACKUPS[$index]}"
  if [[ ! -e "$backup" && ! -L "$backup" ]]; then
    continue
  fi
  case "$backup" in
    "$DIST_ROOT"/.*."$PUBLISH_TOKEN".previous)
      if [[ -d "$backup" && ! -L "$backup" ]]; then
        /bin/rm -rf -- "$backup"
      else
        /bin/rm -f -- "$backup"
      fi
      ;;
    *) echo "Refusing to clean unexpected release backup path: $backup" >&2; exit 1 ;;
  esac
done

echo
echo "Published verified app: $PUBLISHED_APP_PATH"
echo "Published verified archive: $ARCHIVE_PATH"
echo "Published byte-identical release asset: $STABLE_ARCHIVE_PATH"
echo "The verifier output above records the signature and stapling state."
