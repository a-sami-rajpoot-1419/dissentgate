#!/usr/bin/env bash
# Collects exactly what the service needs in an empty folder, so nothing else can be uploaded.
#   service/stage.sh <commit> <folder>
set -euo pipefail
cd "$(dirname "$0")/.."
commit="$1" folder="$2"
mkdir "$folder" "$folder/files"
cp service/app.py service/vercel.json LICENSE "$folder"
cp -r src/dissentgate "$folder/dissentgate"
find "$folder" -name __pycache__ -prune -exec rm -r {} +
echo "$commit" > "$folder/dissentgate/commit.txt"
echo 3.12 > "$folder/.python-version"
# Only what the live service needs, each package fixed to the fingerprint in uv.lock.
uv export --quiet --locked --no-default-groups --no-emit-project --output-file "$folder/requirements.txt"
# The Dockerfile names the released model files and their fingerprints. Any other file is refused.
sed -nE 's/^ADD --checksum=sha256:([0-9a-f]{64}) (https:\S+) \/$/\1 \2/p' Dockerfile |
  while read -r fingerprint address; do
    curl -sSfL --retry 3 -o "$folder/files/${address##*/}" "$address"
    echo "$fingerprint  $folder/files/${address##*/}" | sha256sum --check --quiet
  done
test "$(find "$folder/files" -type f | wc -l)" -eq 4
