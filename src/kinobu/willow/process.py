"""The programs that Willow starts and does not wait for, all of them by here. Whoever starts one ends it: with `end` it is told to, and one that
does not listen is put down when its time is over. Nobody has to wait for it, and none is left behind, not even as a zombie."""

import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path

RUN = Path(__file__).resolve().parents[1] / "run.py"
GRACE = 2.0                                    # seconds that one has to end by itself
ending: set[subprocess.Popen] = set()          # those that were told, and go on


def ours(name: str, *args: str) -> tuple[str, ...]:
    """How one of Kinobu's own is started, by its name in run.py, with this same version."""
    return sys.executable, "-I", "-X", "utf8", str(RUN), name, *args


def start(argv: Sequence[str], **more: object) -> subprocess.Popen:
    """Another one. OSError if it cannot be."""
    return subprocess.Popen(argv, **more)


def end(proc: subprocess.Popen | None) -> None:
    """Tells it to end, and does not wait here."""
    if proc is None or proc.poll() is not None or proc in ending:
        return
    ending.add(proc)
    proc.terminate()
    threading.Thread(target=bury, args=(proc,), daemon=True).start()


def bury(proc: subprocess.Popen, seconds: float | None = None) -> None:
    """Waits for its end, on a thread of its own."""
    try:
        proc.wait(GRACE if seconds is None else seconds)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    ending.discard(proc)


def last(seconds: float = 1.0) -> None:
    """Willow itself ends: whoever is still there goes before it."""
    until = time.monotonic() + seconds
    for proc in tuple(ending):
        bury(proc, max(0.0, until - time.monotonic()))
