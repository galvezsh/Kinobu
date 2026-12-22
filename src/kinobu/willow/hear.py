"""Hearing: the microphone cut into sentences and these into pieces, and Handy that writes them down."""

import json
import math
import os
import re
import shutil
import subprocess
import threading
import time
import wave
from array import array
from collections.abc import Callable

from gi.repository import GLib

from kinobu.tools.do import A_MICROPHONE
from kinobu.willow import process

SLOTS = threading.Semaphore(2)                 # how many recordings are written down at once
MICROPHONE, SPEAKERS = "@DEFAULT_AUDIO_SOURCE@", "@DEFAULT_AUDIO_SINK@"     # the system's, for wpctl


WPCTL = 2                                      # seconds that it has to answer


def wpctl(*args: str) -> str | None:
    """What it says of the system's sound, or None if it says nothing in time."""
    try:
        return subprocess.run(["wpctl", *args], capture_output=True, text=True, timeout=WPCTL, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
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


def remove(path: str) -> None:
    """A recording is never kept; nor is it written down any more, if that had begun ahead."""
    if ahead := AHEAD.pop(path, None):
        ahead.leave()
    try:
        os.remove(path)
    except OSError:
        pass


def installed() -> bool:
    """Whether there is who writes down what is said."""
    return shutil.which("handy") is not None


def transcribe(path: str, begun: Callable[[subprocess.Popen], object] = lambda _proc: None) -> str | None:
    """Handy turns the recording into text with the model and device chosen in Handy. "": no words; None: it failed, or
    took 20 s more than what it lasts. `begun` gets who writes it, to stop it."""
    try:
        with subprocess.Popen(["handy", "-f", path, "--json"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as proc:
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


class Ahead:
    """A piece that is being written down before it is sure that it has ended. If they go on speaking, it is left."""

    def __init__(self, path: str):
        """It begins at once, if there is room."""
        self.path, self.text, self.left = path, None, False
        self.proc: subprocess.Popen | None = None
        self.ready = threading.Event()
        AHEAD[path] = self
        threading.Thread(target=self.run, daemon=True).start()

    def run(self) -> None:
        """On a thread of its own."""
        try:
            with SLOTS:
                if not self.left:
                    self.text = transcribe(self.path, self.begun)
        finally:                               # somebody waits for it
            self.ready.set()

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

    def wait(self) -> str | None:
        """Its text, as `transcribe` gives it."""
        self.ready.wait()
        return self.text


AHEAD: dict[str, Ahead] = {}                   # by the recording that each one writes


class Sentence:
    """What is being said, written down by pieces while it goes on. All of it runs in the window's thread but `write`."""

    def __init__(self, changed: Callable[[str], object], done: Callable[[str | None], object]):
        """`changed`: the text so far, each time that it grows. `done`: the text of the sentence, once, when it has
        ended; "" if it had no words, None if it could not be written down."""
        self.changed, self.done = changed, done
        self.paths: list[str] = []
        self.texts: dict[int, str | None] = {}      # what is written already, by its place
        self.text, self.left = "", False
        self.over = self.exact = False

    def add(self, path: str) -> None:
        """One more piece."""
        self.paths.append(path)
        self.start(path, len(self.paths) - 1)

    def start(self, path: str, place: int) -> None:
        """Handy writes it down, apart."""
        threading.Thread(target=self.write, args=(path, place), daemon=True).start()

    def write(self, path: str, place: int) -> None:
        """From a thread of its own, when it is its turn."""
        if ahead := AHEAD.get(path):
            text = ahead.wait()
        else:
            with SLOTS:
                text = None if self.left else transcribe(path)
        GLib.idle_add(self.wrote, place, text)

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
        self.over, self.exact = True, exact
        self.check()

    def check(self) -> None:
        """Whether it is complete. With a piece that could not be written down, the whole is tried: an order that
        lacks a part may say something else."""
        if not self.over or len(self.texts) < len(self.paths):
            return
        if len(self.paths) > 1 and (self.exact or None in self.texts.values()):
            self.over = False                  # only once
            try:
                path = self.join()
            except (OSError, wave.Error):
                self.finish(None)
                return
            self.start(path, -1)
        else:
            self.finish(None if None in self.texts.values() else self.text)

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
    """Sound as it comes from the microphone, to a file."""
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)


class Listener(threading.Thread):
    """Reads the microphone (16 kHz mono) and cuts it into sentences: speech that rises above the room's noise and ends
    after a short silence, or when it is told to send it. Each pause of it ends a piece, which goes ahead."""
    FRAME = 480                                               # 30 ms
    PAUSE, OVER, LONGEST = 17, 30, 4000                       # frames: 0.5 s, 0.9 s and 2 minutes
    EARLY = 8                                                 # 0.24 s: what may be a pause begins to be written down
    LEAST, MORE = 5, 3                                        # from its first sound to its last, or it is a noise;
                                                              # after the first piece, where it may be a short word
    TAIL, STILL = 5, 3                                        # see `listen`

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
        self.early: str | None = None       # the recording that is being written down ahead

    def listen(self, on: bool, after: bool = False) -> None:
        """Opens or closes its ears. What was half said is thrown away when they close, unless it is being sent.
        `after`: what was already being said when they open is not heard until its end (0.9 s of silence). The last
        of Willow's own voice, 0.15 s, is not somebody speaking."""
        with self.lock:
            if on:
                self.mode, self.after = "on", after
            elif self.mode == "on":                           # if not, it is being sent, or on its way
                self.forget("off")

    def drop(self) -> None:
        """Throws away what was being said, and goes on listening."""
        with self.lock:
            self.forget("on")

    def forget(self, mode: str) -> None:
        """What was said up to now is of nobody."""
        self.batch += 1
        self.mode, self.talking = mode, False

    def send(self) -> None:
        """What was said so far goes as it is. `on_end` always comes, even if there was nothing."""
        with self.lock:
            if self.mode == "on":                             # "off": its silence came first, and it is on its way
                self.mode = "send"
        if not self.is_alive():                               # no microphone
            GLib.idle_add(self.ended, False, self.batch)

    @property
    def lost(self) -> bool:
        """True when the microphone went away by itself."""
        return self.running and self.ident is not None and not self.is_alive()

    def run(self) -> None:
        """Reads until it is stopped."""
        try:
            self.proc = process.start(["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", "-"],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            return
        if not self.running:                                  # stopped while it started
            process.end(self.proc)
        floor, batch = 200.0, self.batch
        speech: list[bytes] | None = None                     # the piece that is being said
        before, voiced, quiet, lead = [], 0, 0, 0             # lead: its frames before its first sound
        length, pieces = 0, 0                                 # of the sentence, with the pieces that went ahead
        opened, loud, still = False, 0, 0                     # since its ears opened: what sounded, and the silence after it
        while self.running:
            chunk = self.proc.stdout.read(self.FRAME * 2)
            if not chunk:
                break
            frame = array("h", chunk)
            rms = math.sqrt(sum(x * x for x in frame) / max(len(frame), 1))
            mode = self.mode
            self.level = min(rms / 3000, 1.0) if mode == "on" else 0.0
            if mode == "off" or batch != self.batch:
                self.go_on()
                speech, before, voiced, batch = None, [], 0, self.batch
                opened, loud, still = False, 0, 0
                continue
            start = max(floor * 3.0, 350)
            if self.after and not opened:
                loud, still = (loud + 1, 0) if rms > start else (loud, still + 1)
                opened = still >= (self.STILL if loud <= self.TAIL else self.OVER)
                if mode != "send":
                    continue
            if speech is None:
                if rms < start:
                    floor = floor * 0.97 + rms * 0.03           # learn the room's noise
                before = (before + [chunk])[-10:]               # keep 0.3 s before the voice
                voiced = voiced + 1 if rms > start else 0
                if voiced >= 3:
                    speech, lead, quiet, self.talking = before, len(before) - voiced, 0, True
                    length, pieces = len(before), 0
            else:
                speech.append(chunk)
                length += 1
                if rms >= start * 0.7:
                    quiet = 0
                    self.go_on()
                else:
                    quiet += 1
                    if quiet >= len(speech):                    # still nothing in this piece
                        lead = len(speech)
            if speech is None:
                if mode == "send":
                    self.post(False, batch)
                continue
            over = mode == "send" or quiet >= self.OVER or length >= self.LONGEST
            enough = len(speech) - min(quiet, len(speech)) - lead >= (self.MORE if pieces else self.LEAST)
            if enough and quiet == self.EARLY and not over:
                # With the silence that it will have if it is a pause, so that it is written the same
                self.early = self.save(b"".join((*speech, *(speech[-quiet:] * 3)[:self.PAUSE - quiet])))
                Ahead(self.early)
            if enough and (over or quiet == self.PAUSE):
                self.piece(b"".join(speech), batch)
                speech, lead, pieces = [], 0, pieces + 1
            if over:
                if pieces or mode == "send":
                    self.post(pieces > 0, batch)
                else:
                    self.talking = False                      # a noise
                speech, before, voiced = None, [], 0

        self.go_on()
        process.bury(self.proc)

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
            self.talking = False
            self.on_end(spoke)

    def stop(self) -> None:
        """Lets the microphone go, and throws away what was half said."""
        self.running = False
        self.listen(False)
        process.end(self.proc)
