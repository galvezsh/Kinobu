"""Hearing: the microphone cut into sentences and these into pieces, and Handy that writes them down."""

import contextlib
import functools
import json
import math
import os
import shutil
import subprocess
import threading
import time
import wave
from array import array
from collections import deque
from collections.abc import Callable, Iterator

from gi.repository import GLib

from kinobu.willow import process

SLOTS = threading.Semaphore(2)                 # how many recordings are written down at once
AGAIN = 10.0                                   # seconds after the end of a sentence: a piece that failed later than that is not tried again


def remove(path: str) -> None:
    """A recording is never kept; nor is it written down any more."""
    if writing := WRITING.pop(path, None):
        writing.leave()
    try:
        os.remove(path)
    except OSError:
        pass


def installed() -> bool:
    """Whether there is who writes down what is said."""
    return shutil.which("handy") is not None


def transcribe(path: str, begun: Callable[[subprocess.Popen], object]) -> str | None:
    """Handy turns the recording into text with the model and device chosen in Handy. "": no words; None: it failed, or
    took 20 s more than what it lasts. `begun` gets who writes it, to stop it."""
    try:
        with process.start(["handy", "-f", path, "--json"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as proc:
            begun(proc)
            try:
                out, _ = proc.communicate(timeout=20 + os.path.getsize(path) / 32000)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                return None
    except OSError:
        return None
    for line in reversed(out.splitlines()):
        if line.startswith("{"):
            try:
                return (json.loads(line).get("text") or "").strip()
            except (ValueError, AttributeError):       # not what was asked for
                pass
    return None


class Writing:
    """A recording that Handy writes down. That of a piece begins before it is sure that it has ended: if they go on speaking, or nobody
    wants it any more, it is left, and Handy with it."""

    def __init__(self, path: str):
        """It begins at once, if there is room."""
        self.path, self.text, self.left, self.over = path, None, False, False
        self.proc: subprocess.Popen | None = None
        self.told: Callable[[str | None], object] | None = None
        WRITING[path] = self
        threading.Thread(target=self.run, daemon=True).start()

    def run(self) -> None:
        """On a thread of its own."""
        text = None
        try:
            with SLOTS:
                if not self.left:
                    text = transcribe(self.path, self.begun)
        finally:                               # somebody waits for it
            GLib.idle_add(self.wrote, text)

    def begun(self, proc: subprocess.Popen) -> None:
        """Who writes it."""
        self.proc = proc
        if self.left:                          # left while it started
            proc.kill()

    def leave(self) -> None:
        """Nobody wants it any more."""
        self.left = True
        if self.proc:
            self.proc.kill()

    def wrote(self, text: str | None) -> None:
        """In the window's thread: its text, as `transcribe` gives it."""
        self.text, self.over = text, True
        if self.told:
            self.told(text)

    def then(self, told: Callable[[str | None], object]) -> None:
        """Who waits for its text, which may be there already."""
        self.told = told
        if self.over:
            GLib.idle_add(told, self.text)


WRITING: dict[str, Writing] = {}               # by the recording that each one writes


class Sentence:
    """What is being said, written down by pieces while it goes on. All of it runs in the window's thread."""

    def __init__(self, changed: Callable[[str], object], done: Callable[[str | None], object]):
        """`changed`: the text so far, each time that it grows. `done`: the text of the sentence, once, when it has
        ended; "" if it had no words, None if it could not be written down."""
        self.changed, self.done = changed, done
        self.paths: list[str] = []
        self.texts: dict[int, str | None] = {}      # what is written already, by its place
        self.text, self.left = "", False
        self.over, self.exact, self.since = False, False, 0.0        # whether it has ended, and when

    def add(self, path: str) -> None:
        """One more piece."""
        self.paths.append(path)
        self.start(path, len(self.paths) - 1)

    def start(self, path: str, place: int) -> None:
        """Handy writes it down, if it is not already at it."""
        (WRITING.get(path) or Writing(path)).then(functools.partial(self.wrote, place))

    def wrote(self, place: int, text: str | None) -> None:
        """A piece, in its place; or the whole, which is the one that counts."""
        if self.left:
            return
        if place < 0:
            self.finish(text)
            return
        self.texts[place] = text
        ready = []
        while len(ready) in self.texts:        # up to the first one that is not written yet
            ready.append(self.texts[len(ready)])
        text = " ".join(filter(None, ready))
        if text != self.text:
            self.text = text
            self.changed(text)
        self.check()

    def end(self, exact: bool = False) -> None:
        """Nothing more is said. `exact`: made of several pieces, it is written down again whole."""
        self.over, self.exact, self.since = True, exact, time.monotonic()
        self.check()

    def check(self) -> None:
        """Whether it is complete. With a piece that could not be written down, the whole is tried (an order that lacks a part may say
        something else); not with a Handy that has been too long to answer: nobody waits for it twice."""
        if not self.over or len(self.texts) < len(self.paths):
            return
        failed = None in self.texts.values()
        if len(self.paths) > 1 and (time.monotonic() - self.since < AGAIN if failed else self.exact):
            self.over = False                  # only once
            try:
                path = self.join()
            except (OSError, wave.Error):
                self.finish(None)
                return
            self.start(path, -1)
        else:
            self.finish(None if failed else self.text)

    def join(self) -> str:
        """One recording with all the pieces, which follow one another without a gap."""
        pcm = []
        for path in self.paths:
            with wave.open(path) as w:
                pcm.append(w.readframes(w.getnframes()))
        path = f"{self.paths[0]}.whole.wav"
        record(path, b"".join(pcm))
        self.paths.append(path)
        return path

    def finish(self, text: str | None) -> None:
        """It is written."""
        self.leave()
        self.done(text)

    def leave(self) -> None:
        """Nobody waits for it any more, and its recordings go."""
        self.left = True
        for path in self.paths:
            remove(path)


def record(path: str, pcm: bytes) -> None:
    """Sound as it comes from the microphone, to a file: whole, or nothing of it stays."""
    try:
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(path)
        raise


class Cutter:
    """Cuts what is heard, frame by frame, into sentences and these into pieces. It has no microphone, no files and no threads.

    A sentence is speech that rises above the room's noise, and ends after a silence, or when it is told to send it. Each pause of it ends a
    piece, which goes ahead: the rest of the silence is for who reads it to go on, or to erase it."""

    FRAME = 480                                               # 30 ms
    PAUSE, SHORT, OVER, LONGEST = 17, 30, 97, 4000            # frames: 0.5 s, 0.9 s, 2.9 s (Handy needs one of them) and 2 minutes
    EARLY = 8                                                 # 0.24 s: what may be a pause begins to be written down
    LEAST, MORE = 5, 3                                        # from its first sound to its last, or it is a noise;
                                                              # after the first piece, where it may be a short word
    TAIL, STILL = 5, 3                                        # the last of Willow's own voice, 0.15 s, is not somebody speaking
    ROOM, EVEN = 100, 2                                       # 3 s in which the loud frames are not twice as loud as the soft ones: a fan.
                                                              # In a voice, with its stops, they are more than ten times as loud

    def __init__(self):
        """A room that it does not know."""
        self.floor = 200.0                                    # its noise
        self.recent: deque[float] = deque(maxlen=self.ROOM)   # how loud the last frames were
        self.again()

    def again(self) -> None:
        """Its ears were closed, and what was half said is of nobody."""
        self.speech: list[bytes] | None = None                # the piece that is being said
        self.before: list[bytes] = []                         # 0.3 s before the voice
        self.voiced, self.quiet, self.lead = 0, 0, 0          # lead: the frames of the piece before its first sound
        self.gap = False                                      # after a piece, and nobody has gone on yet
        self.length, self.pieces = 0, 0                       # of the sentence, with the pieces that went ahead
        self.opened, self.loud, self.still = False, 0, 0      # since its ears opened: what sounded, and the silence after it

    def hear(self, chunk: bytes, rms: float, after: bool = False, send: bool = False) -> Iterator[tuple[str, bytes]]:
        """One more frame, as loud as `rms`. What happens with it: "begins", somebody speaks; "goes on", it was not a pause; "early", what
        there is if this is one; "piece", what was said up to a pause; "ends", nothing more is said; "nothing", it was told to `send` and there
        is nothing; "noise", it was not speech. `after`, for a card: what was already being said when its ears opened is not heard until its
        end, and the answer, which is a word, ends after a short silence."""
        self.know(rms)
        start = max(self.floor * 3.0, 350)
        if after and not self.opened:
            self.wait(rms > start)
            if not send:
                return
        if self.speech is None:
            began = self.begin(chunk, rms, start)
            if began:
                yield "begins", b""
            elif send:
                yield "nothing", b""
            if not began:
                return
        elif self.more(chunk, rms >= start * 0.7):
            yield "goes on", b""
        silence = self.OVER if self.pieces and not after else self.SHORT
        over = send or self.quiet >= silence or self.length >= self.LONGEST
        enough = len(self.speech) - min(self.quiet, len(self.speech)) - self.lead >= (self.MORE if self.pieces else self.LEAST)
        if enough and self.quiet == self.EARLY and not over:
            # With the silence that it will have if it is a pause, so that it is written the same
            yield "early", b"".join((*self.speech, *(self.speech[-self.quiet:] * 3)[:self.PAUSE - self.quiet]))
        if enough and (over or self.quiet == self.PAUSE):
            yield "piece", b"".join(self.speech)
            self.speech, self.lead, self.voiced, self.gap, self.pieces = [], 0, 0, True, self.pieces + 1
        if over:
            yield "ends" if self.pieces else "nothing" if send else "noise", b""
            self.speech, self.before, self.voiced, self.gap = None, [], 0, False

    def know(self, rms: float) -> None:
        """A noise that begins after a quiet moment, and is even, is the room's too: if not, it would be somebody speaking for ever."""
        self.recent.append(rms)
        if len(self.recent) == self.ROOM and rms > self.floor:
            soft, loud = (sorted(self.recent)[at] for at in (self.ROOM // 10, self.ROOM * 9 // 10))
            if self.floor < soft and loud < self.EVEN * soft:
                self.floor = soft

    def wait(self, sounds: bool) -> None:
        """Until what was being said when its ears opened has ended."""
        self.loud, self.still = (self.loud + 1, 0) if sounds else (self.loud, self.still + 1)
        self.opened = self.still >= (self.STILL if self.loud <= self.TAIL else self.SHORT)

    def begin(self, chunk: bytes, rms: float, start: float) -> bool:
        """Whether somebody begins to speak. If not, the room's noise is learnt."""
        if rms < start:
            self.floor = self.floor * 0.97 + rms * 0.03
        self.before = (self.before + [chunk])[-10:]
        self.voiced = self.voiced + 1 if rms > start else 0
        if self.voiced < 3:
            return False
        self.speech, self.lead, self.quiet = self.before, len(self.before) - self.voiced, 0
        self.length, self.pieces = len(self.before), 0
        return True

    def more(self, chunk: bytes, sounds: bool) -> bool:
        """One more frame of a sentence. Whether they are speaking in it."""
        self.speech.append(chunk)
        self.length += 1
        if self.gap:                                          # a key of the keyboard is not somebody who goes on
            self.voiced = self.voiced + 1 if sounds else 0
            self.speech = self.speech[-10:]                   # 0.3 s before the voice
            sounds = self.voiced == self.MORE
            self.gap, self.lead = not sounds, len(self.speech) - self.voiced
        self.quiet = 0 if sounds else self.quiet + 1
        return sounds


class Listener(threading.Thread):
    """The microphone (16 kHz mono), on a thread of its own: what `Cutter` hears in it goes to files, and to the window's thread."""

    def __init__(self, on_piece: Callable[[str], object], on_end: Callable[[bool], object], folder: str):
        """Both in the window's thread. on_piece gets the recording of each piece, whose it is from then on; on_end comes
        after the last one of a sentence, with True, or with False if it was sent with nothing in it."""
        super().__init__(daemon=True)
        self.on_piece, self.on_end, self.folder = on_piece, on_end, folder
        self.running, self.proc, self.level = True, None, 0.0
        self.lock = threading.Lock()
        self.mode = "off"           # "on"; "send": what there is goes now, with no silence after it
        self.batch = 0              # another one each time that what was being said is thrown away
        self.talking = False        # somebody is speaking, or what they said is on its way to the window
        self.after = False          # it hears only what begins once it is open
        self.awaited = False        # it was told to send what there is: that comes, though its ears close
        self.unwritten = False      # it ended because a recording could not be written
        self.early: str | None = None       # the recording that is being written down ahead

    def listen(self, on: bool, after: bool = False) -> None:
        """Opens or closes its ears. What was said, and has not come yet, is thrown away when they close, unless it was told to be sent.
        `after`: what was already being said when they open is not heard until its end (0.9 s of silence)."""
        with self.lock:
            if on:
                self.mode, self.after = "on", after
            elif not self.awaited:
                self.forget("off")

    def drop(self) -> None:
        """Throws away what was being said, and goes on listening."""
        with self.lock:
            self.forget("on")

    def forget(self, mode: str) -> None:
        """What was said up to now is of nobody."""
        self.batch += 1
        self.mode, self.talking, self.awaited = mode, False, False

    def send(self) -> None:
        """What was said so far goes as it is. `on_end` always comes, even if there was nothing."""
        with self.lock:
            self.awaited = True
            if self.mode == "on":                             # "off": its silence came first, and it is on its way
                self.mode = "send"
        if not self.is_alive():                               # no microphone
            GLib.idle_add(self.ended, False, self.batch)

    @property
    def lost(self) -> bool:
        """True when the microphone went away by itself."""
        return self.running and self.ident is not None and not self.is_alive()

    def run(self) -> None:
        """Reads until it is stopped. If a recording cannot be written (no room, or its folder went with Willow), it ends, and says so."""
        try:
            self.proc = process.start(["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", "-"],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            return
        if not self.running:                                  # stopped while it started
            process.end(self.proc)
        try:
            self.read()
        except OSError:
            self.unwritten = True
        self.go_on()
        process.bury(self.proc)

    def read(self) -> None:
        """Frame by frame, while there are."""
        cutter, batch = Cutter(), self.batch
        while self.running and (chunk := self.proc.stdout.read(cutter.FRAME * 2)):
            frame = array("h", chunk)
            rms = math.sqrt(math.sumprod(frame, frame) / max(len(frame), 1))
            mode = self.mode
            self.level = min(rms / 3000, 1.0) if mode == "on" else 0.0
            if mode == "off" or batch != self.batch:
                self.go_on()
                cutter.again()
                batch = self.batch
                continue
            for what, pcm in cutter.hear(chunk, rms, self.after, mode == "send"):
                self.happens(what, pcm, batch)

    def happens(self, what: str, pcm: bytes, batch: int) -> None:
        """What `Cutter` says."""
        if what == "begins":
            self.talking = True
        elif what == "goes on":
            self.go_on()
        elif what == "early":
            self.early = self.save(pcm)
            Writing(self.early)
        elif what == "piece":
            self.piece(pcm, batch)
        elif what == "noise":
            self.talking = False
        else:
            self.post(what == "ends", batch)

    def save(self, pcm: bytes) -> str:
        """A recording, in a file of its own."""
        path = os.path.join(self.folder, f"heard-{time.monotonic_ns()}.wav")
        record(path, pcm)
        return path

    def go_on(self) -> None:
        """It was not a pause: what was being written down ahead is thrown away."""
        if self.early:
            remove(self.early)
            self.early = None

    def piece(self, pcm: bytes, batch: int) -> None:
        """What was said up to this pause, to a file and to the window."""
        path, self.early = self.early or self.save(pcm), None
        GLib.idle_add(self.give, path, batch)

    def give(self, path: str, batch: int) -> None:
        """In the window's thread: what was thrown away meanwhile goes nowhere."""
        if batch == self.batch:
            self.on_piece(path)
        else:
            remove(path)

    def post(self, spoke: bool, batch: int) -> None:
        """The end of the sentence, to the window's thread; deaf while it is answered."""
        with self.lock:
            if batch == self.batch:
                self.mode = "off"
        GLib.idle_add(self.ended, spoke, batch)

    def ended(self, spoke: bool, batch: int) -> None:
        """In the window's thread."""
        if batch == self.batch:
            self.talking = self.awaited = False
            self.on_end(spoke)

    def stop(self) -> None:
        """Lets the microphone go, and throws away all that was said and has not come yet."""
        self.running = False
        with self.lock:
            self.forget("off")
        process.end(self.proc)
