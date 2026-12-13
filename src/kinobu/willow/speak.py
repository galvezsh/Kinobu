"""Speaking: the voice engines (apps/tts_worker.py, in a Python of its own) and what is read aloud."""

import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import wave
from array import array
from collections.abc import Callable
from pathlib import Path

from gi.repository import GLib

from kinobu.willow.settings import LANG

SAMPLES = os.path.join(GLib.get_user_data_dir(), "kinobu", "voice", "samples")
# Web addresses: shown in the window (to copy or click) but never read aloud
URL = re.compile(r"(?:https?://|www\.)[^\s<>\"']+[^\s<>\"'.,;:!?)\]]", re.I)
MODELS = os.path.join(GLib.get_user_data_dir(), "kinobu", "voice", "models")
UV = shutil.which("uv") or os.path.expanduser("~/.local/bin/uv")
# The speech worker runs in its own Python (uv caches it): Kokoro and Piper with their models loaded
TTS_ENV = [UV, "run", "-q", "--no-project", "--python", "3.12", "--with", "kokoro-onnx==0.6.1",
           "--with", "piper-tts==1.8.0", "--with", "soundfile", "python",
           str(Path(__file__).parents[1] / "apps" / "tts_worker.py"), MODELS]
# With what uv already has: every ten minutes it asks the network again, and one that does not answer takes 45 s to fail
TTS_HERE = [*TTS_ENV[:2], "--offline", *TTS_ENV[2:]]


def sample(engine: str, voice: str) -> str | None:
    """A recorded sample of this voice (the demo's first answer), or None."""
    path = os.path.join(SAMPLES, f"{engine}-{voice}.wav")
    return path if os.path.isfile(path) else None


def envelope(path: str, step: float = 0.02) -> tuple[list[float], float]:
    """Loudness of a WAV every `step` seconds, 0..1, to move the sphere with the voice."""
    with wave.open(path) as w:
        rate, data = w.getframerate(), array("h", w.readframes(w.getnframes()))
    size = max(int(rate * step), 1)
    env = [math.sqrt(sum(x * x for x in data[i:i + size]) / size) for i in range(0, len(data), size)]
    top = max(env) or 1
    return [min(v / top * 1.4, 1) for v in env], len(data) / rate


def unspoken(sentence: str) -> str:
    """A sentence as it is read aloud: its web addresses left out (the window shows them), and the
    punctuation or brackets they leave behind tidied. Empty when nothing is left to say."""
    text = URL.sub("", sentence)
    text = re.sub(r"[(\[<]\s*[)\]>]", "", text)              # brackets that held only a link
    text = re.sub(r"\s+([.,;:!?…])", r"\1", text)             # "in the window ." -> "in the window."
    text = re.sub(r"[:,;]\s*([.!?…]|$)", r"\1", text)          # "here: ." or a sentence ending in ":"
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text if re.search(r"\w", text) else ""


class Speaker:
    """Turns sentences into speech in order (the tts_worker.py worker, kept running) and plays
    them one after another. A new turn (stop) drops whatever the last one left queued."""

    def __init__(self, folder: str, on_play: Callable, on_idle: Callable):
        """on_play gets each sentence's loudness; on_idle, nothing left to say."""
        self.folder, self.on_play, self.on_idle = folder, on_play, on_idle
        self.texts, self.wavs = queue.Queue(), queue.Queue()
        self.pending, self.turn, self.lock = 0, 0, threading.Lock()
        self.sounding: int | None = None       # the turn of the sentence that sounds now
        self.worker = self.player = None
        self.failed = self.closed = False
        threading.Thread(target=self.synth_loop, daemon=True).start()
        threading.Thread(target=self.play_loop, daemon=True).start()

    def warm(self, engine: str, voice: str) -> None:
        """Loads a voice before it is needed."""
        self.texts.put(("warm", engine, voice, None, self.turn))

    def say(self, text: str, engine: str, voice: str) -> None:
        """One more sentence, after those waiting."""
        with self.lock:
            self.pending += 1
        self.texts.put(("say", engine, voice, text, self.turn))

    def busy(self) -> bool:
        """True while something is left to say."""
        with self.lock:
            return self.pending > 0

    def done_one(self, turn: int) -> None:
        """A sentence of this turn was said, or could not be."""
        with self.lock:
            if turn != self.turn:
                return
            self.pending = max(self.pending - 1, 0)
            idle = self.pending == 0
        if idle:
            GLib.idle_add(self.on_idle)

    def request(self, req: dict) -> dict:
        """The worker's answer to one request; it is started if it is not there, without the network if it can be."""
        if self.worker and self.worker.poll() is None:
            return self.answer(req)
        try:
            return self.answer(req, TTS_HERE)
        except OSError:                        # uv has not got all of it
            if self.closed:
                raise
            return self.answer(req, TTS_ENV)

    def answer(self, req: dict, start: list[str] | None = None) -> dict:
        """What the worker says to it; `start`: another one, begun like this."""
        if start:
            self.worker = subprocess.Popen(start, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.worker.stdin.write(json.dumps(req) + "\n")
        self.worker.stdin.flush()
        while True:
            line = self.worker.stdout.readline()
            if not line:
                raise OSError("the voice worker stopped")
            answer = json.loads(line)
            if {"out", "error", "warm"} & answer.keys():
                return answer

    def synth_loop(self) -> None:
        """Sentences into sound, on its own thread."""
        count = 0
        while True:
            kind, engine, voice, text, turn = self.texts.get()
            if turn != self.turn:
                continue
            try:
                if kind == "warm":
                    self.failed = "error" in self.request({"warm": engine, "voice": voice})
                    continue
                count += 1
                out = os.path.join(self.folder, f"say-{count}.wav")
                answer = self.request({"engine": engine, "voice": voice, "lang": LANG,
                                       "text": text, "out": out})
                if "out" in answer:
                    self.failed = False
                    self.wavs.put((out, turn))
                    continue
                self.failed = True
            except (OSError, ValueError):
                self.failed = True
            if kind == "say":
                self.done_one(turn)

    def play_loop(self) -> None:
        """Sound into the speakers, on its own thread."""
        while True:
            path, turn = self.wavs.get()
            with self.lock:
                if turn != self.turn:
                    continue
                self.sounding = turn
            try:
                GLib.idle_add(self.on_play, envelope(path)[0])
                self.player = subprocess.Popen(["pw-play", path])
                if self.sounding is None:      # stopped while it began
                    self.player.terminate()
                self.player.wait()
            except (OSError, ValueError, EOFError, wave.Error):      # a sound that is not whole: the next one
                pass
            with self.lock:
                turn, self.sounding = self.sounding, None
            if turn is not None:
                self.done_one(turn)

    def stop(self) -> None:
        """Silence at once: nothing of this turn is said any more."""
        with self.lock:
            self.turn += 1
            self.pending, self.sounding = 0, None
        if self.player and self.player.poll() is None:
            self.player.terminate()

    def trim(self) -> None:
        """The sentence that sounds ends; those after it are not said."""
        with self.lock:
            self.turn += 1
            self.pending = 0
            if self.sounding is not None:
                self.pending, self.sounding = 1, self.turn

    def close(self) -> None:
        """Silence, and the worker ends."""
        self.closed = True
        self.stop()
        if self.worker and self.worker.poll() is None:
            self.worker.terminate()


def prepare() -> int:
    """Run by Kinobu's voice block after the downloads: lets uv install the voice worker's packages."""
    jobs = [{"warm": "kokoro"}]
    try:
        done = subprocess.run(TTS_ENV, input="".join(json.dumps(j) + "\n" for j in jobs),
                              capture_output=True, text=True, timeout=3600, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"voice worker: {e}", file=sys.stderr)
        return 1
    answers = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    errors = [a["error"] for a in answers if "error" in a]
    for error in errors:
        print(f"voice worker: {error}", file=sys.stderr)
    print("voice worker ready")
    return 1 if errors or done.returncode or len(answers) < len(jobs) else 0
