"""The window's thread: what is done there, at once or in a while, and the time."""

import time
from collections.abc import Callable

from gi.repository import GLib


def now() -> float:
    """Seconds, those that the computer slept too."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def post(func: Callable[..., object], *args: object) -> None:
    """From any thread to the window's, in its order."""
    GLib.idle_add(lambda: func(*args) and False)


class Clock:
    """What has to be done in a while, each thing by its name: another one with the same name takes its place."""

    def __init__(self):
        """Nothing."""
        self.timers: dict[str, int] = {}

    def later(self, name: str, seconds: float, func: Callable[[], object], again: bool = False) -> None:
        """Calls it then, once or each time."""
        def due() -> bool:
            """The timer's own end."""
            if not again:
                self.timers.pop(name, None)
            func()
            return again and name in self.timers
        self.cancel(name)
        self.timers[name] = GLib.timeout_add(int(seconds * 1000), due)

    def cancel(self, name: str) -> None:
        """That call does not come."""
        if timer := self.timers.pop(name, None):
            GLib.source_remove(timer)

    def close(self) -> None:
        """None of them does."""
        for name in tuple(self.timers):
            self.cancel(name)
