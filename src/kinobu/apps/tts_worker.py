"""Willow (Kinobu): text-to-speech worker. Willow starts it once and keeps it running, so each engine's
model is loaded only once. One JSON request per line on stdin:
  {"engine": "kokoro"|"piper", "voice": "em_santa", "lang": "es", "text": "...", "out": "/tmp/x.wav"}
One JSON answer per line on stdout: {"out": path} or {"error": text}.
Usage: tts_worker.py MODELS_DIR   (runs in its own Python environment made by uv, see willow/speak.py; it
imports nothing of Kinobu's, so it runs by path)
Its packages are those of tts_worker.py.lock, each with its checksum; to bring newer ones, change the versions
below and run `uv lock --script src/kinobu/apps/tts_worker.py`.
"""
# /// script
# requires-python = "==3.12.*"
# dependencies = ["kokoro-onnx==0.6.1", "piper-tts==1.8.0", "soundfile==0.14.0"]
# [tool.uv]
# exclude-newer = "2026-12-09T00:00:00Z"
# ///

import json
import os
import re
import signal
import sys
import wave

import numpy as np
import soundfile as sf

PIPER_VOICES = {"davefx": "es_ES-davefx-medium.onnx", "joe": "en_US-joe-medium.onnx",
                "kristin": "en_US-kristin-medium.onnx"}
KOKORO_LANG = {"es": "es", "en": "en-us", "fr": "fr-fr", "it": "it", "pt": "pt-br"}   # else English
MARK = re.compile(r"\([a-z]{2,6}\)")                # "(en)", where espeak goes into another language: Kokoro would say it
loaded = {}
MODELS = ""


def kokoro():
    """Kokoro, loaded once."""
    if "kokoro" not in loaded:
        from kokoro_onnx import Kokoro
        loaded["kokoro"] = Kokoro(os.path.join(MODELS, "kokoro-v1.0.onnx"),
                                  os.path.join(MODELS, "voices-v1.0.bin"))
    return loaded["kokoro"]


def piper(voice):
    """A Piper voice, loaded once."""
    key = "piper-" + voice
    if key not in loaded:
        from piper import PiperVoice
        loaded[key] = PiperVoice.load(os.path.join(MODELS, PIPER_VOICES[voice]))
    return loaded[key]


def speak(req):
    """One sentence to a WAV file."""
    if req["engine"] == "kokoro":
        lang = KOKORO_LANG.get(req.get("lang", "en"), "en-us")
        sounds = MARK.sub("", kokoro().tokenizer.phonemize(req["text"], lang))
        samples, rate = kokoro().create(sounds, voice=req["voice"], speed=req.get("speed", 1.0), lang=lang, is_phonemes=True)
        peak = float(np.max(np.abs(samples))) or 1.0
        sf.write(req["out"], samples / peak * 0.89, rate)       # Kokoro comes out quiet: -1 dBFS
    elif req["engine"] == "piper":
        with wave.open(req["out"], "wb") as w:
            piper(req["voice"]).synthesize_wav(req["text"], w)
    else:
        raise ValueError(f"unknown engine {req['engine']}")


def main(argv=None):
    """Serve requests until stdin closes."""
    global MODELS
    MODELS = (argv if argv is not None else sys.argv[1:])[0]
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")     # only for its answers: what a library writes goes with the errors
    os.dup2(2, 1)

    def say(**answer):
        """One of them."""
        print(json.dumps(answer), file=answers, flush=True)
    say(ready=True)
    for line in sys.stdin:
        try:
            req = json.loads(line)
            if req.get("warm"):                                # load the model before the first answer
                if req["warm"] == "kokoro":
                    kokoro()
                else:
                    piper(req.get("voice", "davefx"))
                say(warm=req["warm"])
                continue
            speak(req)
            say(out=req["out"])
        except Exception as e:  # noqa: BLE001 - report and keep serving
            say(error=f"{type(e).__name__}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
