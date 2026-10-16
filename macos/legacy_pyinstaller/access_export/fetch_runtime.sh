#!/usr/bin/env bash
set -euo pipefail

# Pinned for reproducible CRATOR macOS packages. Update URLs and SHA-256 values
# together, then run the real Jackcess integration test on both architectures.
temurin_version="17.0.20.1_1"
temurin_tag="jdk-17.0.20.1%2B1"
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
target="$script_dir/runtime"

case "$(uname -m)" in
  arm64)
    archive_name="OpenJDK17U-jre_aarch64_mac_hotspot_${temurin_version}.tar.gz"
    expected_sha256="190480874ccceb358cbc840393207f77ac3e63a4c5f8129d0e23e9518b96ad05"
    ;;
  x86_64)
    archive_name="OpenJDK17U-jre_x64_mac_hotspot_${temurin_version}.tar.gz"
    expected_sha256="333cb81123c36568586646c73c8fa2326dab8badc43f5ea388a90fff59c9df27"
    ;;
  *)
    echo "Unsupported macOS architecture: $(uname -m)" >&2
    exit 1
    ;;
esac

if [[ -e "$target" ]]; then
  echo "Refusing to replace existing runtime: $target" >&2
  exit 1
fi

runtime_tmp="$(mktemp -d "${TMPDIR:-/tmp}/crator-jre.XXXXXX")"
trap 'rm -rf -- "$runtime_tmp"' EXIT
archive="$runtime_tmp/$archive_name"
url="https://github.com/adoptium/temurin17-binaries/releases/download/${temurin_tag}/${archive_name}"

curl --fail --location --proto '=https' --tlsv1.2 --output "$archive" "$url"
actual_sha256="$(shasum -a 256 "$archive" | awk '{print $1}')"
if [[ "$actual_sha256" != "$expected_sha256" ]]; then
  echo "Temurin archive SHA-256 mismatch" >&2
  exit 1
fi

mkdir "$runtime_tmp/unpacked"
tar -xzf "$archive" -C "$runtime_tmp/unpacked"
shopt -s nullglob dotglob
runtime_entries=("$runtime_tmp/unpacked"/*)
if [[ ${#runtime_entries[@]} -ne 1 || ! -d "${runtime_entries[0]}/Contents/Home" ]]; then
  echo "Unexpected Temurin archive layout" >&2
  exit 1
fi

mv -- "${runtime_entries[0]}" "$target"
"$target/Contents/Home/bin/java" -version
echo "Installed pinned Java runtime at $target"

