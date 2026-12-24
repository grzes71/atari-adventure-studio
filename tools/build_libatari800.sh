#!/usr/bin/env bash
# Builds .tools/libatari800.so. Needs git, a C compiler, autoconf, automake and make.
set -euo pipefail
tag=ATARI800_5_2_0
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$root/.tools"
git clone -q --depth 1 --branch "$tag" https://github.com/atari800/atari800 "$work/src"
cd "$work/src"
./autogen.sh
CFLAGS="-O2 -fPIC" ./configure --target=libatari800
make -j"$(nproc)"
# sound.o is archived twice, hence muldefs.
gcc -shared -o "$root/.tools/libatari800.so" -Wl,-z,muldefs \
    -Wl,--whole-archive src/libatari800.a -Wl,--no-whole-archive -lm
echo "built $root/.tools/libatari800.so"
