"""Puts the engine, the examples and the ready tools of one system into the wheel.

AAS_PLATFORM says for which one: "linux" takes the tools from .tools, "windows" from .tools/windows.
"""

import os
import shutil
import sys
from pathlib import Path

from setuptools import Distribution, setup
from setuptools.command.bdist_wheel import bdist_wheel
from setuptools.command.build_py import build_py

ROOT = Path(__file__).resolve().parent
PLATFORM = os.environ.get("AAS_PLATFORM") or ("windows" if sys.platform == "win32" else "linux")
TAG, TOOLS = {
    "linux": ("linux_x86_64", [".tools/mads", ".tools/libatari800.so"]),
    "windows": ("win_amd64", [".tools/windows/mads.exe", ".tools/windows/atari800.dll"]),
}[PLATFORM]


class BuildWithData(build_py):
    def run(self):
        super().run()
        if self.editable_mode:
            return  # the package finds the files in the repository
        data = Path(self.build_lib) / "adventure_studio/data"
        shutil.rmtree(data, ignore_errors=True)  # it may hold the tools of the other system
        for folder in ("engine", "examples", "templates"):
            shutil.copytree(ROOT / folder, data / folder, ignore=shutil.ignore_patterns("build", "__pycache__"))
        (data / ".tools").mkdir()
        for tool in TOOLS:
            shutil.copy(ROOT / tool, data / ".tools")
        shutil.copy(ROOT / "tools/LICENCJE.txt", data)


class PlatformWheel(bdist_wheel):
    def get_tag(self):
        return "py3", "none", TAG


class WithTools(Distribution):
    def has_ext_modules(self):
        return True  # the wheel is for one system


setup(distclass=WithTools, cmdclass={"build_py": BuildWithData, "bdist_wheel": PlatformWheel})
