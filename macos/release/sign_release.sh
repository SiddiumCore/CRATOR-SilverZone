#!/bin/bash
# The owner's step after an --unsigned production build: asks for the release-key passphrase once,
# signs the tamper-check inventory and the release feed, Apple-signs the app, verifies everything,
# and writes the ZIPs and UPLOAD-STEPS.txt.
#   macos/release/sign_release.sh macos/dist/<build>/pending-signature.json [path/to/rel-2026a.pem] [--notarize]
set -euo pipefail
pending="${1:?usage: sign_release.sh <pending-signature.json> [rel-2026a.pem] [--notarize]}"
shift
key="$HOME/Documents/CRATOR-secrets/release-keys/rel-2026a.pem"
if [ $# -gt 0 ] && [[ "$1" != --* ]]; then
    key="$1"
    shift
fi
[ -f "$key" ] || { echo "Release key not found: $key" >&2; exit 1; }
exec "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/build.sh" --sign "$pending" --release-key "$key" "$@"
