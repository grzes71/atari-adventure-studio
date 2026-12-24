"""Notices that the project's files have changed."""

from __future__ import annotations

from pathlib import Path

from ..model import project_files


class Watcher:
    def __init__(self, root: Path):
        self.root = Path(root)
        self._known = self._last = self._snapshot()

    def _snapshot(self) -> dict[Path, tuple[int, int]]:
        files = {}
        for path in project_files(self.root):
            try:
                info = path.stat()
            except OSError:
                continue  # missing or just removed
            files[path] = info.st_mtime_ns, info.st_size
        return files

    def mark(self) -> None:
        """Take the files as they are now for known."""
        self._known = self._last = self._snapshot()

    def changed(self) -> bool:
        """True once after a change, when the files were the same in two calls in a row."""
        now = self._snapshot()
        settled, self._last = now == self._last, now
        if not settled or now == self._known:
            return False
        self._known = now
        return True
