#!/usr/bin/env bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p dist
python3 packaging/windows/build.py native "$tmp"
python3 packaging/windows/build.py materials "$tmp"
cp -r "$tmp/native" "$tmp/Sareo-sources.zip" dist/
python3 packaging/windows/fixtures.py dist/fixtures
