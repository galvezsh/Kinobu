"""What the system's sound is at: whether the microphone and the speakers are muted, and whether there is a microphone at all. PipeWire
tells when something changes, and only then it is asked: three programs each half second were what Willow spent most on, at rest."""

import re
import subprocess
import threading
import time
from collections.abc import Callable
from contextlib import suppress

from gi.repository import GLib

from kinobu.tools.do import A_MICROPHONE
from kinobu.willow import process

MICROPHONE, SPEAKERS = "@DEFAULT_AUDIO_SOURCE@", "@DEFAULT_AUDIO_SINK@"     # the system's, for wpctl
WPCTL = 2                                      # seconds that it has to answer
AGAIN = 5                                      # seconds until who tells is started again, if it ended


class Stuck(Exception):
    """The system's sound does not answer. It is not asked anything else then: who waits is the window."""


def wpctl(*args: str) -> str | None:
    """What it says of the system's sound, or None without it. Stuck if it says nothing in time."""
    try:
        return subprocess.run(["wpctl", *args], capture_output=True, text=True, errors="replace", timeout=WPCTL, check=False).stdout
    except subprocess.TimeoutExpired as late:
        raise Stuck from late
    except OSError:
        return None


def muted(target: str) -> bool:
    """True when the system has this microphone or speaker muted."""
    return "[MUTED]" in (wpctl("get-volume", target) or "")


def microphone() -> bool | None:
    """True when it is muted, False when it is not, None when there is none. PipeWire then gives what sounds in the
    speakers in its place, and that is never the person."""
    about = wpctl("inspect", MICROPHONE)
    if about is not None and not re.search(A_MICROPHONE, about):
        return None
    return muted(MICROPHONE)


def now() -> tuple[bool | None, bool]:
    """What `microphone` says, and whether the speakers are muted. Neither, when nobody answers."""
    try:
        return microphone(), muted(SPEAKERS)
    except Stuck:
        return False, False


class Watch(threading.Thread):
    """Listens to PipeWire: all that there is when it begins, and then each change. Another default device is a change of the
    metadata, which `pw-mon` does not tell. Whoever only asks is there for a moment as a client, and that does not count."""

    COUNTS = (b"Interface:Node", b"Interface:Device", b"Interface:Metadata")

    def __init__(self):
        """Nothing is known yet."""
        super().__init__(daemon=True)
        self.changed, self.running, self.proc = True, True, None

    def run(self) -> None:
        """Until it is stopped, or PipeWire goes."""
        try:
            self.proc = process.start(["pw-dump", "--monitor", "--no-colors"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            return
        if not self.running:                   # stopped while it started
            process.end(self.proc)
        with self.proc.stdout as said:
            for line in said:
                if any(kind in line for kind in self.COUNTS):
                    self.changed = True
        process.bury(self.proc)

    def stop(self) -> None:
        """Nobody wants to know any more."""
        self.running = False
        process.end(self.proc)


class Sound:
    """What was said last of it, good until something changes. All in the window's thread but the asking of `tick`."""

    def __init__(self, looked: Callable[[bool | None, bool], object]):
        """`looked` gets what `microphone` says and whether the speakers are muted, at each look."""
        self.looked = looked
        self.known: tuple[bool | None, bool] = (False, False)
        self.looks, self.asking = 0, False     # how many times `look` has been; whether somebody is asking apart
        self.watch: Watch | None = None
        self.since = 0.0                       # when `watch` began

    def open(self) -> None:
        """Somebody wants to know from now on."""
        self.watch, self.since = Watch(), time.monotonic()
        self.watch.start()

    def close(self) -> None:
        """Nobody does: nothing is left of it, and what was being asked does not count."""
        self.looks += 1
        if self.watch:
            self.watch.stop()
            self.watch = None

    def look(self) -> None:
        """Asks now, and waits for it."""
        self.looks += 1
        self.known = now()
        self.looked(*self.known)

    def tick(self) -> None:
        """From time to time. What is known counts if nobody told a change; if not, it is asked on a thread, for it takes 0.06 s and the
        orb would stop. One at a time, and what it brings does not count if `look` came meanwhile."""
        if self.asking:
            return
        if not self.stale():
            self.looked(*self.known)
            return
        self.asking, looks = True, self.looks

        def work() -> None:
            """From a thread of its own."""
            GLib.idle_add(came, *now())

        def came(*known: bool | None) -> None:
            """In the window's thread."""
            self.asking = False
            if looks == self.looks:
                self.known = known
                self.looked(*known)
        threading.Thread(target=work, daemon=True).start()

    def stale(self) -> bool:
        """Whether it has to be asked again: something changed, or there is nobody to tell it."""
        if not self.watch or not self.watch.is_alive():
            if self.watch and time.monotonic() - self.since > AGAIN:
                self.open()
            return True
        changed, self.watch.changed = self.watch.changed, False
        return changed

    def mute(self, off: bool) -> None:
        """The system's microphone, so that nothing hears. With none, it would be the speakers."""
        with suppress(Stuck):
            if microphone() is not None:
                wpctl("set-mute", MICROPHONE, "1" if off else "0")
            self.look()
