#!/usr/bin/env bash
# Puts together dist/atari-adventure-studio-win64.zip on Linux: Python, libraries, tools and the
# example games, ready to run on Windows without installing anything.
# Needs curl, unzip, zip, Python 3 with pip and the files made by build_windows_tools.sh.
set -euo pipefail
python_version=3.13.17
python_sha256=dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
name=atari-adventure-studio
app=$work/$name
mkdir -p "$app/app/.tools" "$app/lib" "$root/dist"

curl -sSfL -o "$work/python.nupkg" \
    "https://api.nuget.org/v3-flatcontainer/python/$python_version/python.$python_version.nupkg"
echo "$python_sha256  $work/python.nupkg" | sha256sum -c --quiet
unzip -q "$work/python.nupkg" 'tools/*' -d "$work/python"
mv "$work/python/tools" "$app/python"
rm -rf "$app/python/"{include,libs,Scripts} "$app/python/Lib/"{site-packages,ensurepip,idlelib,tkinter,turtledemo,venv,test,__pycache__}

python3 -m pip download -q --require-hashes --no-deps --only-binary=:all: --platform win_amd64 \
    --python-version 3.13 -r "$root/tools/windows-requirements.txt" -d "$work/wheels"
for wheel in "$work/wheels/"*.whl; do
    unzip -qo "$wheel" -d "$app/lib"
done
# Of PortAudio only the library for this processor; the ASIO ones hold code that is not free.
find "$app/lib/_sounddevice_data/portaudio-binaries" -mindepth 1 ! -name libportaudio64bit.dll ! -name README.md -delete
# Of Qt only the window system, the widgets and their plugins are needed.
cd "$app/lib/PySide6"
find . -maxdepth 1 -type f \( -name '*.dll' -o -name '*.pyd' -o -name '*.exe' -o -name '*.pyi' \) \
    ! -name 'Qt6Core.dll' ! -name 'Qt6Gui.dll' ! -name 'Qt6Widgets.dll' \
    ! -name 'QtCore.pyd' ! -name 'QtGui.pyd' ! -name 'QtWidgets.pyd' \
    ! -name "pyside6.abi3.dll" ! -name 'msvcp*.dll' ! -name 'vcruntime*.dll' ! -name 'concrt*.dll' -delete
rm -rf qml metatypes translations typesystems include glue resources scripts support/generate_pyi* lib
find plugins -mindepth 1 -maxdepth 1 ! -name platforms ! -name styles -exec rm -rf {} +

cd "$root"
git archive HEAD src engine examples templates README.md docs/images docs/proba-na-atari.md | tar x -C "$app/app"
cp .tools/windows/{mads.exe,atari800.dll} "$app/app/.tools/"
cp LICENSE "$app/LICENSE.txt"
cp /usr/share/common-licenses/LGPL-3 "$app/LICENSE-Qt-LGPL.txt"
cat > "$app/LICENCJE.txt" <<'TEXT'
Atari Adventure Studio: GNU GPL v3 (LICENSE.txt), https://github.com/grzes71/atari-adventure-studio
atari800.dll: emulator Atari800 5.2.0, GNU GPL v2 lub nowsza, https://github.com/atari800/atari800
    Wersja źródeł, jedyna zmiana i sposób kompilacji: tools/build_windows_tools.sh w repozytorium.
mads.exe: MADS, licencja MIT, https://github.com/tebe6502/mad-assembler
Qt i PySide6: GNU LGPL v3 (LICENSE-Qt-LGPL.txt), https://www.qt.io ; pozostałe biblioteki: katalogi lib/*.dist-info/licenses
sounddevice: licencja MIT; PortAudio (libportaudio64bit.dll): licencja MIT, http://www.portaudio.com
Python: python/LICENSE.txt
TEXT

batch() {   # NAME COMMAND...: %GRA% is the folder dropped on the file, or the example
    {
        echo '@echo off'
        echo 'setlocal'
        echo 'set "PYTHONPATH=%~dp0lib;%~dp0app\src"'
        echo 'set "PYTHONUTF8=1"'
        echo 'set "GRA=%~1"'
        echo 'if not defined GRA set "GRA=%~dp0app\examples\wieza"'
        printf '%s\n' "${@:2}"
    } | sed 's/$/\r/' > "$app/$1"
}
{
    echo '@echo off'
    echo 'setlocal'
    echo 'set "PYTHONPATH=%~dp0lib;%~dp0app\src"'
    echo 'set "PYTHONUTF8=1"'
    echo 'set GRA='
    echo 'if not "%~1"=="" set GRA="%~1"'
    echo 'start "" "%~dp0python\pythonw.exe" -m adventure_studio edit %GRA%'
} | sed 's/$/\r/' > "$app/Edytor.bat"     # without a folder it shows the list of games
batch Podglad.bat 'start "" "%~dp0python\pythonw.exe" -m adventure_studio preview "%GRA%"'
batch Zbuduj.bat '"%~dp0python\python.exe" -m adventure_studio build "%GRA%"' 'pause'

cd "$work"
rm -f "$root/dist/$name-win64.zip"
zip -qr -9 "$root/dist/$name-win64.zip" "$name"
du -h "$root/dist/$name-win64.zip"
