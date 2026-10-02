#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"
REPOSITORY_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
SOURCE_ICON="${CRATOR_ICON_SOURCE:-$REPOSITORY_ROOT/web/public/icon.png}"
OUTPUT_ICON="${CRATOR_APP_ICON:-$SCRIPT_DIR/build/CRATOR.icns}"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "CRATOR icon generation requires macOS (sips and iconutil)." >&2
  exit 1
fi
if [[ ! -f "$SOURCE_ICON" ]]; then
  echo "Icon source not found: $SOURCE_ICON" >&2
  exit 1
fi

mkdir -p "$(dirname "$OUTPUT_ICON")"
TEMP_ROOT="$(mktemp -d "$SCRIPT_DIR/build/.crator-icon.XXXXXX")"
trap 'rm -rf -- "$TEMP_ROOT"' EXIT
ICONSET="$TEMP_ROOT/CRATOR.iconset"
mkdir -p "$ICONSET"

make_icon() {
  local size="$1"
  local filename="$2"
  /usr/bin/sips -s format png -z "$size" "$size" "$SOURCE_ICON" \
    --out "$ICONSET/$filename" >/dev/null
}

make_icon 16 icon_16x16.png
make_icon 32 icon_16x16@2x.png
make_icon 32 icon_32x32.png
make_icon 64 icon_32x32@2x.png
make_icon 128 icon_128x128.png
make_icon 256 icon_128x128@2x.png
make_icon 256 icon_256x256.png
make_icon 512 icon_256x256@2x.png
make_icon 512 icon_512x512.png
make_icon 1024 icon_512x512@2x.png

/usr/bin/iconutil --convert icns --output "$OUTPUT_ICON" "$ICONSET"
echo "Created $OUTPUT_ICON"
