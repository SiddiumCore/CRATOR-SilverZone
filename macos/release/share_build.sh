#!/bin/bash
# Share a finished Mac build with the other computer through the private source repository, as release files
# (builds are never committed to git):
#   macos/release/share_build.sh macos/dist/<build>
# On any computer (gh logged in):
#   gh release list --repo SiddiumCore/OMR
#   gh release download mac-build-<build> --repo SiddiumCore/OMR --dir <folder>
# Uploads the ZIP (+ .sha256) and the build's small evidence files as a pre-release tagged mac-build-<build> on
# the commit it was built from. TEST builds are titled "TEST, NEVER PUBLISH". Public releases are separate
# (SiddiumCore/CRATOR-releases, macos/PACKAGING.md).
set -euo pipefail
build="$(cd -- "${1:?usage: share_build.sh macos/dist/<build>}" && pwd)"
repo="${CRATOR_SOURCE_REPO:-SiddiumCore/OMR}"
name="$(basename "$build")"
tag="mac-build-$name"
shopt -s nullglob
zips=("$build"/CRATOR-*-mac-arm64.zip "$build"/CRATOR-*-mac-arm64.zip.sha256)
[ ${#zips[@]} -eq 2 ] || { echo "No finished ZIP in $build: sign a production build first, or use a finished TEST build." >&2; exit 1; }
artifact="$build/artifact.json"
read -r mode version commit sha <<<"$(python3 - "$artifact" "$name" <<'PY'
import json, sys
a = json.load(open(sys.argv[1]))
print(a["mode"], a["version"], a["build"].split("-")[0].rstrip("m"), a["sha256"])
PY
)"
target="$(git -C "$(dirname "$0")" rev-parse --verify "$commit^{commit}")"
git -C "$(dirname "$0")" branch -r --contains "$target" | grep -q . || { echo "Commit $commit is not on GitHub yet: push first." >&2; exit 1; }
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
(cd "$build" && find . -maxdepth 2 \( -name "*.json" -o -name "*.txt" \) -not -path "./OMR CRATOR.app/*" -print0 \
  | xargs -0 zip -q "$work/$name-evidence.zip")
title="Mac build $name"
[ "$mode" = "test" ] && title="$title (TEST, NEVER PUBLISH)"
notes="OMR CRATOR $version for Mac, $mode build \`$name\`, from commit \`$commit\`.
ZIP SHA-256: \`$sha\`.
Download: \`gh release download $tag --repo $repo --dir <folder>\`
Evidence: the -evidence.zip (build timings, gates summary, artifact record). Not a public release."
gh release create "$tag" --repo "$repo" --target "$target" --prerelease --title "$title" --notes "$notes" \
  "${zips[@]}" "$work/$name-evidence.zip"
echo "Shared: https://github.com/$repo/releases/tag/$tag"
