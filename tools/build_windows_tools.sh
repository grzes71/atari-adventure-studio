#!/usr/bin/env bash
# Cross-compiles .tools/windows/{atari800.dll,mads.exe} on Linux. Needs git, autoconf, automake, make,
# gcc-mingw-w64-x86-64, fp-compiler, fp-units-win-rtl-3.2.2 and fp-units-win-base-3.2.2.
set -euo pipefail
atari800=fefb7d4ae07d0662990ea4a26b0eecb407c7afaf       # as in build_libatari800.sh
mads=b54b2f504b6c77962ea7cb2fc65ca291347500e3           # as in build_mads.sh
root=$(cd "$(dirname "$0")/.." && pwd)
out=$root/.tools/windows
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$out"

git init -q "$work/atari800"
cd "$work/atari800"
git fetch -q --depth 1 https://github.com/atari800/atari800 "$atari800"
git checkout -q FETCH_HEAD
# The Windows headers already define ULONG.
sed -i 's/^#ifndef ULONG/#if !defined(ULONG) \&\& !defined(HAVE_WINDOWS_H)/' src/libatari800/libatari800.h
./autogen.sh
# Without NEW_CYCLE_EXACT, which configure forgets for this target, registers change between lines only.
CPPFLAGS=-DNEW_CYCLE_EXACT CFLAGS=-O2 ./configure --host=x86_64-w64-mingw32 --target=libatari800
make -j"$(nproc)"
# sound.o is archived twice, hence allow-multiple-definition.
x86_64-w64-mingw32-gcc -shared -static -s -o "$out/atari800.dll" \
    -Wl,--allow-multiple-definition -Wl,--export-all-symbols \
    -Wl,--whole-archive src/libatari800.a -Wl,--no-whole-archive -lws2_32 -lm

git init -q "$work/mads"
cd "$work/mads"
git fetch -q --depth 1 https://github.com/tebe6502/mad-assembler "$mads"
git checkout -q FETCH_HEAD
units=$(dirname "$(find /usr/lib -path '*x86_64-win64/rtl*' -name system.ppu | head -1)")
mkdir "$work/out"
fpc -Twin64 -Px86_64 -Mdelphi -O3 "-Fu$units/../*" "-FE$work/out" mads.pas
mv "$work/out/mads.exe" "$out/mads.exe"
echo "built $out"
