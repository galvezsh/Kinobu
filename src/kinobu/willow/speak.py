"""Speaking: the voice engines (apps/tts_worker.py, in a Python of its own) and what is read aloud."""

import json
import math
import os
import queue
import re
import select
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import wave
from array import array
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from gi.repository import GLib

from kinobu.willow import process
from kinobu.willow.settings import LANG

# Web addresses: shown in the window (to copy or click) but never read aloud
URL = re.compile(r"(?:https?://|www\.)[^\s<>\"']+[^\s<>\"'.,;:!?)\]]", re.I)
READ = ("LATIN", "GREEK", "FEMININE", "MASCULINE", "MICRO")      # how the names of the letters begin that the voices read ("ª", "º", "µ")
MODELS = os.path.join(GLib.get_user_data_dir(), "kinobu", "voice", "models")
UV = shutil.which("uv") or os.path.expanduser("~/.local/bin/uv")
# The speech worker runs in its own Python (uv caches it): Kokoro and Piper with their models loaded. --frozen: the packages of
# tts_worker.py.lock and no others; one that is not the same, by its checksum, is refused
TTS_ENV = [UV, "run", "-q", "--frozen", "--script", str(Path(__file__).parents[1] / "apps" / "tts_worker.py"), MODELS]
# With what uv already has: every ten minutes it asks the network again, and one that does not answer takes 45 s to fail
TTS_HERE = [*TTS_ENV[:2], "--offline", *TTS_ENV[2:]]

# Seconds that the voices' program has to say a sentence, and more for each of its letters (about twice what it lasts: a slow computer needs
# them); to begin and load a voice; and the same when uv has to bring it all from the internet
ANSWER, EACH, LOAD, FETCH = 30.0, 0.13, 60.0, 900.0
LATE = 5.0                                     # and that a sentence may take to sound over what it lasts


def envelope(path: str, step: float = 0.02) -> tuple[list[float], float]:
    """Loudness of a WAV every `step` seconds, 0..1, to move the sphere with the voice."""
    with wave.open(path) as w:
        rate, data = w.getframerate(), array("h", w.readframes(w.getnframes()))
    size = max(int(rate * step), 1)
    env = [math.sqrt(math.sumprod(part, part) / size) for part in (data[i:i + size] for i in range(0, len(data), size))]
    top = max(env) or 1
    return [min(v / top * 1.4, 1) for v in env], len(data) / rate


def foreign(sign: str) -> bool:
    """Whether it is of an alphabet that the voices would say sign by sign, by its name: "Japanese letter, Japanese letter…"."""
    if unicodedata.category(sign)[0] in "LM":
        return not unicodedata.name(sign, "").startswith((*READ, "COMBINING"))
    return "\u3000" <= sign <= "\u303f" or "\uff00" <= sign <= "\uffef"        # their punctuation


def unspoken(sentence: str) -> str:
    """A sentence as it is read aloud: its web addresses and its words in other alphabets left out (the window shows them), and the
    punctuation or brackets they leave behind tidied. Empty when nothing is left to say."""
    text = "".join("\ue000" if foreign(sign) else sign for sign in URL.sub("", sentence))
    text = re.sub(r"\ue000(?:[\ue000\W]*\ue000)?", "", text)  # with what there is between them
    text = re.sub(r"[(\[<«“]\s*[)\]>»”]", "", text)          # brackets that held only that
    text = re.sub(r"\s+([.,;:!?…])", r"\1", text)             # "in the window ." -> "in the window."
    text = re.sub(r"[:,;]\s*([.!?…]|$)", r"\1", text)          # "here: ." or a sentence ending in ":"
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text if re.search(r"[^\W_]", text) else ""


class Worker:
    """The voices' program: a question at a time, and its answer within a time."""

    KINDS = {"out", "error", "warm"}           # of its answers

    def __init__(self, argv: list[str]):
        """Begins it. OSError if it cannot be."""
        self.proc = process.start(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.rest = b""                        # what it has said after its last whole line
        self.over = False                      # nobody asks it anything more

    def alive(self) -> bool:
        """Whether it can be asked."""
        return not self.over and self.proc.poll() is None

    def end(self) -> None:
        """It is not needed any more."""
        self.over = True
        process.end(self.proc)
        with suppress(OSError):
            self.proc.stdin.close()

    def ask(self, what: dict, seconds: float) -> dict:
        """OSError if it ends, or takes longer: then it is ended, for its answer would be taken for that of the next one."""
        try:
            self.proc.stdin.write(json.dumps(what).encode() + b"\n")
            self.proc.stdin.flush()
        except (OSError, ValueError) as gone:
            self.end()
            raise OSError("the voices' program is not there") from gone
        until = time.monotonic() + seconds
        while True:
            line, whole, rest = self.rest.partition(b"\n")
            if whole:
                self.rest = rest
                try:
                    answer = json.loads(line)
                except ValueError:             # not of its own: some library that writes there too
                    continue
                if isinstance(answer, dict) and self.KINDS & answer.keys():
                    return answer
                continue
            if not select.select([self.proc.stdout], [], [], max(0.0, until - time.monotonic()))[0]:
                self.end()
                raise TimeoutError("the voices' program does not answer")
            piece = os.read(self.proc.stdout.fileno(), 65536)
            if not piece:
                self.end()
                raise OSError("the voices' program stopped")
            self.rest += piece


class Speaker:
    """Says sentences aloud, in order: one thread makes them sound (`Worker`), and another one plays them. A new turn
    (`stop`) drops whatever the last one left."""

    def __init__(self, folder: str, on_play: Callable, on_idle: Callable):
        """on_play gets each sentence's loudness; on_idle, nothing left to say."""
        self.folder, self.on_play, self.on_idle = folder, on_play, on_idle
        self.texts, self.wavs = queue.Queue(), queue.Queue()     # None: there will be no more
        self.pending, self.turn, self.lock = 0, 0, threading.Lock()
        self.sounding: int | None = None       # the turn of the sentence that sounds now
        self.worker: Worker | None = None
        self.player: subprocess.Popen | None = None
        self.failed = self.closed = False
        self.away = False                      # its voices are on their way from the internet: meanwhile nothing is said
        for work in (self.synth_loop, self.play_loop):
            threading.Thread(target=work, daemon=True).start()

    def warm(self, engine: str, voice: str) -> None:
        """Loads a voice before it is needed."""
        self.texts.put(("warm", engine, voice, None, self.turn, LANG))

    def say(self, text: str, engine: str, voice: str, lang: str = LANG) -> None:
        """One more sentence, after those waiting."""
        if self.away:
            GLib.idle_add(self.on_idle)
            return
        with self.lock:
            self.pending += 1
        self.texts.put(("say", engine, voice, text, self.turn, lang))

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

    def request(self, asked: dict) -> dict:
        """The answer of the voices' program; it is begun if it is not there, without the network if it can be."""
        if self.worker and self.worker.alive():
            return self.worker.ask(asked, ANSWER + EACH * len(asked.get("text", "")))
        try:
            return self.begin(TTS_HERE, asked, LOAD)
        except TimeoutError:
            raise
        except OSError:                        # uv has not got all of it
            if self.closed:
                raise
        self.away = self.failed = True
        self.stop()                            # what waits for it is only written
        GLib.idle_add(self.on_idle)
        try:
            return self.begin(TTS_ENV, asked, FETCH)
        finally:
            self.away = False

    def begin(self, argv: list[str], asked: dict, seconds: float) -> dict:
        """Another one, and its first answer."""
        self.worker = Worker(argv)
        if self.closed:                        # while it began
            self.worker.end()
        return self.worker.ask(asked, seconds)

    def synth_loop(self) -> None:
        """Sentences into sound, on its own thread."""
        count = 0
        while asked := self.texts.get():
            kind, engine, voice, text, turn, lang = asked
            try:
                if kind == "warm":
                    self.failed = "error" in self.request({"warm": engine, "voice": voice})
                elif turn == self.turn:
                    count += 1
                    out = os.path.join(self.folder, f"say-{count}.wav")
                    self.failed = "out" not in self.request({"engine": engine, "voice": voice, "lang": lang, "text": text, "out": out})
                    if not self.failed:
                        self.wavs.put((out, turn))
                        continue
            except TimeoutError:               # what waits behind it is only written: nobody waits as long again for each sentence
                self.failed = True
                self.trim()
                if not self.busy():
                    GLib.idle_add(self.on_idle)
                continue
            except OSError:
                self.failed = True
            if kind == "say":
                self.done_one(turn)
        self.wavs.put(None)

    def play_loop(self) -> None:
        """Sound into the speakers, on its own thread."""
        while made := self.wavs.get():
            path, turn = made
            with self.lock:
                heard = turn == self.turn
                if heard:
                    self.sounding = turn
            if heard:
                self.play(path)
                with self.lock:
                    turn, self.sounding = self.sounding, None
                if turn is not None:
                    self.done_one(turn)
            with suppress(OSError):            # each one goes once it has sounded
                os.remove(path)

    def play(self, path: str) -> None:
        """One of them, until its end."""
        try:
            loudness, seconds = envelope(path)
            GLib.idle_add(self.on_play, loudness)
            self.player = process.start(["pw-play", path])
            if self.sounding is None:          # stopped while it began
                process.end(self.player)
            process.bury(self.player, seconds + LATE)
        except (OSError, ValueError, EOFError, wave.Error):      # a sound that is not whole: the next one
            pass

    def stop(self) -> None:
        """Silence at once: nothing of this turn is said any more."""
        with self.lock:
            self.turn += 1
            self.pending, self.sounding = 0, None
        process.end(self.player)

    def trim(self) -> None:
        """The sentence that sounds ends; those after it are not said."""
        with self.lock:
            self.turn += 1
            self.pending = 0
            if self.sounding is not None:
                self.pending, self.sounding = 1, self.turn

    def close(self) -> None:
        """Silence, for good: its programs and its threads end."""
        self.closed = True
        self.stop()
        if self.worker:
            self.worker.end()
        self.texts.put(None)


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
