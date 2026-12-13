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
    the room's noise and ends after a short silence."""
    FRAME = 480                                               # 30 ms

    def __init__(self, on_utterance: Callable, folder: str):
        """on_utterance gets each recording's path, in the window's thread."""
        super().__init__(daemon=True)
        self.on_utterance, self.folder = on_utterance, folder
        self.enabled, self.running, self.proc, self.level = False, True, None, 0.0
        self.talking = False        # somebody is speaking, or what they said is on its way to the window

    def run(self) -> None:
        """Reads until it is stopped."""
        try:
            self.proc = subprocess.Popen(["pw-record", "--rate", "16000", "--channels", "1",
                                          "--format", "s16", "-"],
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            return
        floor, voiced, quiet, speech, before = 200.0, 0, 0, None, []
        while self.running:
            chunk = self.proc.stdout.read(self.FRAME * 2)
            if not chunk:
                break
            frame = array("h", chunk)
            rms = math.sqrt(sum(x * x for x in frame) / max(len(frame), 1))
            self.level = min(rms / 3000, 1.0) if self.enabled else 0.0
            if not self.enabled:
                if speech is not None:
                    self.talking = False                      # cut halfway: it goes nowhere
                speech, voiced, quiet, before = None, 0, 0, []
                continue
            start = max(floor * 3.0, 350)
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
                if quiet >= 30 or len(speech) >= 1000:        # 0.9 s of silence, or 30 s
                    if len(speech) - quiet >= 12:             # at least ~0.35 s of voice
                        self.save(b"".join(speech))
                    else:
                        self.talking = False
                    speech, voiced, quiet, before = None, 0, 0, []

    def save(self, pcm: bytes) -> None:
        """One utterance, to a file and to the window."""
        path = os.path.join(self.folder, f"heard-{time.monotonic_ns()}.wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm)
        self.enabled = False                                  # deaf while answering
        GLib.idle_add(self.on_utterance, path)

    def stop(self) -> None:
        """Lets the microphone go."""
        self.running = False
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
