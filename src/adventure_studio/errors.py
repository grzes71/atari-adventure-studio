class ProjectError(Exception):
    """A mistake in the game project, located by file and element name."""

    def __init__(self, file: str, item: str, message: str, rule: int | None = None):
        """`rule` is the number of a hotspot's rule, from 1, or 0 when any of them may be to blame."""
        super().__init__(f"{file}: {item}: {message}" if item else f"{file}: {message}")
        self.file = file
        self.item = item
        self.message = message
        self.rule = rule
