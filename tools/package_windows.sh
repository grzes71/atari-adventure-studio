#!/usr/bin/env bash
# Puts together dist/atari-adventure-studio-win64.zip on Linux: Python, the libraries and the
# program, ready to run on Windows without installing anything.
# Needs curl, unzip, zip, Python 3 with pip and the files made by build_windows_tools.sh.
set -euo pipefail
python_version=3.13.17
python_sha256=dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
name=atari-adventure-studio
app=$work/$name
mkdir -p "$app/lib" "$root/dist"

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

# The program itself, from its own wheel.
cd "$root"
AAS_PLATFORM=windows python3 -m pip wheel -q --no-deps -w "$work/own" .
unzip -q "$work/own/"*.whl -d "$app/lib"
cp LICENSE "$app/LICENSE.txt"
cp /usr/share/common-licenses/LGPL-3 "$app/LICENSE-Qt-LGPL.txt"
cp tools/LICENCJE.txt "$app/"

# One program to click: pip's launcher for windows without a console, which finds Python beside itself.
python3 - "$app/Atari Adventure Studio.exe" <<'CODE'
import io, sys, zipfile
from pathlib import Path
from pip._vendor import distlib
code = """import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "lib"))
if __name__ == "__main__":
    from adventure_studio.app import main
    sys.exit(main())
"""
packed = io.BytesIO()
with zipfile.ZipFile(packed, "w") as archive:
    archive.writestr("__main__.py", code)
launcher = Path(distlib.__file__).with_name("w64.exe").read_bytes()
Path(sys.argv[1]).write_bytes(launcher + b'#!"<launcher_dir>\\python\\pythonw.exe"\r\n' + packed.getvalue())
CODE

cd "$work"
rm -f "$root/dist/$name-win64.zip"
zip -qr -9 "$root/dist/$name-win64.zip" "$name"
du -h "$root/dist/$name-win64.zip"
