"""Hearing: the microphone cut into utterances, and Handy that writes them down."""

import json
import math
import os
import subprocess
import threading
import time
import wave
from array import array
from collections.abc import Callable

from gi.repository import GLib


def muted(target: str) -> bool:
    """True when the system has this microphone or speaker muted."""
    try:
        out = subprocess.run(["wpctl", "get-volume", target], capture_output=True, text=True,
                             timeout=2, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "[MUTED]" in out


def remove(path: str) -> None:
    """A recording is never kept."""
    try:
        os.remove(path)
    except OSError:
        pass


def transcribe(path: str) -> str | None:
    """Handy turns the recording into text with the model and device chosen in Handy."""
    try:
        out = subprocess.run(["handy", "-f", path, "--json"], capture_output=True, text=True,
                             timeout=120, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in reversed(out.splitlines()):
        if line.startswith("{"):
            try:
                return json.loads(line).get("text", "").strip()
            except ValueError:
                pass
    return None


class Listener(threading.Thread):
    """Reads the microphone (16 kHz mono) and cuts it into utterances: speech that rises above
    the room's noise and ends after a short silence, or when it is told to send it."""
    FRAME = 480                                               # 30 ms
    TAIL, STILL, OVER = 5, 3, 30                              # frames: see `listen`

    def __init__(self, on_utterance: Callable[[str | None], object], folder: str):
        """on_utterance gets each recording's path, in the window's thread; None if it was sent with nothing in it."""
        super().__init__(daemon=True)
        self.on_utterance, self.folder = on_utterance, folder
        self.running, self.proc, self.level = True, None, 0.0
        self.lock = threading.Lock()
        self.mode = "off"           # "on"; "send": what there is goes now, with no silence after it
        self.batch = 0              # another one each time that what was being said is thrown away
        self.talking = False        # somebody is speaking, or what they said is on its way to the window
        self.after = False          # it hears only what begins once it is open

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
        """What was said so far goes as it is. `on_utterance` always comes, even if there was nothing."""
        with self.lock:
            if self.mode == "on":                             # "off": its silence came first, and it is on its way
                self.mode = "send"
        if not self.is_alive():                               # no microphone
            GLib.idle_add(self.give, None, self.batch)

    def run(self) -> None:
        """Reads until it is stopped."""
        try:
            self.proc = subprocess.Popen(["pw-record", "--rate", "16000", "--channels", "1",
                                          "--format", "s16", "-"],
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            return
        if not self.running:                                  # stopped while it started
            self.proc.terminate()
        floor, voiced, quiet, speech, before, batch = 200.0, 0, 0, None, [], self.batch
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
                speech, voiced, quiet, before, batch = None, 0, 0, [], self.batch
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
                    speech, quiet, self.talking = list(before), 0, True
            else:
                speech.append(chunk)
                quiet = quiet + 1 if rms < start * 0.7 else 0
            if mode == "send" or speech and (quiet >= 30 or len(speech) >= 1000):   # 0.9 s of silence, or 30 s
                if speech and len(speech) - quiet >= 12:      # at least ~0.35 s of voice
                    self.save(b"".join(speech), batch)
                elif mode == "send":
                    self.post(None, batch)
                else:
                    self.talking = False
                speech, voiced, quiet, before = None, 0, 0, []

    def save(self, pcm: bytes, batch: int) -> None:
        """One utterance, to a file and to the window."""
        path = os.path.join(self.folder, f"heard-{time.monotonic_ns()}.wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm)
        self.post(path, batch)

    def post(self, path: str | None, batch: int) -> None:
        """To the window's thread; deaf while it is answered."""
        with self.lock:
            if batch == self.batch:
                self.mode = "off"
        GLib.idle_add(self.give, path, batch)

    def give(self, path: str | None, batch: int) -> None:
        """In the window's thread: what was thrown away meanwhile goes nowhere."""
        if batch == self.batch:
            self.talking = False
            self.on_utterance(path)
        elif path:
            remove(path)

    def stop(self) -> None:
        """Lets the microphone go, and throws away what was half said."""
        self.running = False
        self.listen(False)
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
