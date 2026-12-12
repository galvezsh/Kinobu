"""Plays one sound at a time, for the Listen buttons of Seasons and Echo."""

import os
import subprocess


class Player:
    """The sound that is playing, if any."""

    def __init__(self) -> None:
        """Nothing yet."""
        self.process: subprocess.Popen | None = None

    def play(self, path: str) -> None:
        """Play a file once (10 s at most), stopping the one still playing."""
        if self.process and self.process.poll() is None:
            self.process.terminate()
        if path and os.path.isfile(path):
            self.process = subprocess.Popen(["timeout", "10", "pw-play", path], stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL)
