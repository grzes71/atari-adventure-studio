#!/usr/bin/env bash
# Builds the MADS assembler into .tools/mads. Needs git and Free Pascal (fpc).
set -euo pipefail
commit=b54b2f504b6c77962ea7cb2fc65ca291347500e3
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$root/.tools"
git init -q "$work/src"
cd "$work/src"
git fetch -q --depth 1 https://github.com/tebe6502/mad-assembler "$commit"
git checkout -q FETCH_HEAD
mkdir "$work/out"
fpc -Mdelphi -O3 "-FE$work/out" mads.pas
mv "$work/out/mads" "$root/.tools/mads"
{ "$root/.tools/mads" || true; } | head -1          # without arguments it shows its version and fails
