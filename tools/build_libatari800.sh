#!/usr/bin/env bash
# Builds .tools/libatari800.so. Needs git, a C compiler, autoconf, automake and make.
set -euo pipefail
commit=fefb7d4ae07d0662990ea4a26b0eecb407c7afaf           # the tag ATARI800_5_2_0
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$root/.tools"
git init -q "$work/src"
cd "$work/src"
git fetch -q --depth 1 https://github.com/atari800/atari800 "$commit"
git checkout -q FETCH_HEAD
./autogen.sh
# Without NEW_CYCLE_EXACT, which configure forgets for this target, registers change between lines only.
CPPFLAGS=-DNEW_CYCLE_EXACT CFLAGS="-O2 -fPIC" ./configure --target=libatari800
make -j"$(nproc)"
# sound.o is archived twice, hence muldefs.
gcc -shared -o "$root/.tools/libatari800.so" -Wl,-z,muldefs \
    -Wl,--whole-archive src/libatari800.a -Wl,--no-whole-archive -lm
echo "built $root/.tools/libatari800.so"
