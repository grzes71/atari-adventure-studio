"""Turns key presses into a joystick."""

KEYS = ("left", "right", "up", "down", "fire")
MIN_FRAMES = 2  # the game looks at the joystick once a frame, so a quick press must last


class Keys:
    def __init__(self):
        self._held: set[str] = set()
        self._frames = dict.fromkeys(KEYS, 0)

    def press(self, name: str) -> None:
        self._held.add(name)
        self._frames[name] = MIN_FRAMES

    def release(self, name: str) -> None:
        self._held.discard(name)

    def release_all(self) -> None:
        self._held.clear()
        self._frames = dict.fromkeys(KEYS, 0)

    def next_frame(self) -> tuple[int, int, bool]:
        """(dx, dy, fire) for one frame."""
        down = {name: name in self._held or self._frames[name] > 0 for name in KEYS}
        self._frames = {name: max(0, frames - 1) for name, frames in self._frames.items()}
        return down["right"] - down["left"], down["down"] - down["up"], down["fire"]
