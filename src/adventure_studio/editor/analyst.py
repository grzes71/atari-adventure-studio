"""Looks through the game in another process."""

from __future__ import annotations

from ..analysis import MAX_STATES, SECONDS, analyse
from ..model import Project
from .background import Background


class Analyst(Background):
    """Finishes with an Analysis."""

    def start(self, project: Project, seconds: float = SECONDS, max_states: int = MAX_STATES) -> None:
        self.run(analyse, project, seconds, max_states)
