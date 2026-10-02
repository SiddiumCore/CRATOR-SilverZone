#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
java_project="$script_dir/java"
output_dir="$script_dir/lib"

if ! command -v mvn >/dev/null 2>&1; then
  echo "Maven is required to build the Access helper (Maven 3.9.x recommended)." >&2
  exit 1
fi

mvn --file "$java_project/pom.xml" clean package
mkdir -p "$output_dir"
install -m 0644 \
  "$java_project/target/crator-access-export.jar" \
  "$output_dir/crator-access-export.jar"

echo "Built $output_dir/crator-access-export.jar"

