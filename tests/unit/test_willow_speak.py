"""Willow's voice with real programs that are scripts: what they do wrong does not keep it speaking, nor mute, nor leaves anything behind."""

import importlib.util
import os
import re
import sys
import tempfile
import threading
import time
import tomllib
import unittest
import wave
from pathlib import Path
from unittest import mock

from kinobu.willow import process, speak
from kinobu.willow.voice import LONG, Answer, parts

# It answers as the real one, but to some sentences
VOICES = """#!/usr/bin/python3 -I
import json, sys, time, wave
print("a library says hello", flush=True)
print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    asked = json.loads(line)
    text = asked.get("text")
    if text == "Dies.":
        sys.exit(1)
    if text == "Hangs.":
        time.sleep(60)
    if text == "Chats.":
        print("[W:onnxruntime] something\\n{\\"noise\\": 1}\\n5", flush=True)
    if text == "Fails.":
        print(json.dumps({"error": "no such voice"}), flush=True)
        continue
    if "out" in asked:
        with wave.open(asked["out"], "wb") as file:
            file.setnchannels(1); file.setsampwidth(2); file.setframerate(8000)
            file.writeframes(b"\\x00\\x10" * 80)
    print(json.dumps({key: asked[key] for key in ("out", "warm") if key in asked}), flush=True)
"""


class TestAnswer(unittest.TestCase):
    """The text of an answer, sentence by sentence."""

    def test_as_it_comes(self):
        """A sentence is said when what follows shows that it has ended; the rest, at the end; each one once."""
        answer, said = Answer(), []
        for more, ready in ((" \n", []), ("Son las 14", []), (":30. Que", ["Son las 14:30."]), (" vaya bien.", []), (" ", ["Que vaya bien."]), ("Y ya", [])):
            answer.add(more)
            said += (now := list(answer.ready(final=False)))
            self.assertEqual(now, ready, more)
        self.assertEqual((list(answer.ready(final=True)), list(answer.ready(final=False)), str(answer)), (["Y ya"], [], "Son las 14:30. Que vaya bien. Y ya"))

    def test_a_list(self):
        """Its lines have no full stop: each one is said by itself, as soon as the next one begins, and not all of them at the end."""
        answer = Answer()
        answer.add("Hay tres:\n- pan\n- leche 1.5 L\n- hue")
        self.assertEqual([part.strip() for part in answer.ready(final=False)], ["Hay tres:", "- pan", "- leche 1.5 L"])
        answer.add("vos")
        self.assertEqual([part.strip() for part in answer.ready(final=True)], ["- huevos"])

    def test_left(self):
        """What a question cuts is not said after it; what comes then, yes."""
        answer = Answer()
        answer.add("Voy a hacerlo. Y luego")
        answer.skip()
        answer.add(" Hecho. ")
        self.assertEqual(list(answer.ready(final=False)), [" Hecho."])


    def test_a_long_one(self):
        """It goes by parts, at its commas or between two words, with nothing lost: what comes after it does not wait for all of it."""
        plan = "El lunes tienes dentista a las diez, el martes la reunión con Marta, " * 8
        for text, comma in ((plan.strip(), True), ("palabra " * 80, False), ("a" * 400, False), ("Son las dos.", False), ("Bueno, " + "palabra " * 40, False)):
            cut = list(parts(text))
            self.assertEqual("".join(cut).replace(" ", ""), text.replace(" ", ""))
            self.assertLessEqual(max(map(len, cut)), LONG)
            self.assertGreater(min(map(len, cut[:-1]), default=LONG), 60)
            if comma:
                self.assertTrue(all(part.endswith(",") for part in cut))
        self.assertEqual(list(parts("")), [])

    def test_read_aloud(self):
        """The words of another alphabet, that the voices would spell by the names of their signs, are only seen; and a line to fill in, nothing."""
        for text, said in (("Se dice おはようございます, ohayou gozaimasu.", "Se dice, ohayou gozaimasu."), ("Se dice «спасибо», spasiba.", "Se dice, spasiba."),
                           ("Se dice شُكْرًا (shukran).", "Se dice (shukran)."), ("Se dice ευχαριστώ, efjaristó.", "Se dice ευχαριστώ, efjaristó."),
                           ("你好。", ""), ("___", ""), ("Hola, नमस्ते y 你好, 世界。Fin.", "Hola, y Fin."), ("La 2ª, el 1º y 3 µm.", "La 2ª, el 1º y 3 µm."),
                           ("Łódź y Dvořák, naïve cafe\u0301.", "Łódź y Dvořák, naïve cafe\u0301."), ('Pon "sí" "no" y 5 € (12:30).', 'Pon "sí" "no" y 5 € (12:30).'),
                           ("Mira (https://ubuntu.com) aquí.", "Mira aquí.")):
            self.assertEqual(speak.unspoken(text), said)


class TestPackages(unittest.TestCase):
    """What the voices run as code is what was tried, and nothing else (the head of apps/tts_worker.py and its lock)."""

    def test_every_one_with_its_sum(self):
        """The lock is that of the head, each package has its sums and is made already for these computers; no other is taken."""
        worker = Path(speak.TTS_ENV[speak.TTS_ENV.index("--script") + 1])
        head = re.search(r"^# /// script\n((?:#.*\n)+?)# ///$", worker.read_text(), re.M)[1]
        asked = tomllib.loads(re.sub(r"^# ?", "", head, flags=re.M))
        lock = tomllib.loads(worker.with_name(f"{worker.name}.lock").read_text())
        self.assertEqual({(one["name"], one["specifier"]) for one in lock["manifest"]["requirements"]},
                         {tuple(re.match(r"([\w-]+)(==[\d.]+)$", one).groups()) for one in asked["dependencies"]})
        self.assertEqual((asked["requires-python"], asked["tool"]["uv"]["exclude-newer"]), (lock["requires-python"], lock["options"]["exclude-newer"]))
        for package in lock["package"]:
            self.assertEqual([one for one in package["wheels"] if not re.fullmatch("sha256:[0-9a-f]{64}", one["hash"])], [], package["name"])
            self.assertTrue([one for one in package["wheels"] if re.search(r"(none-any|(cp312|abi3|none)-manylinux[\w.]*x86_64)\.whl$", one["url"])], package["name"])
        self.assertIn("--frozen", speak.TTS_ENV)

    def test_a_word_of_another_language(self):
        """espeak marks where it goes into it, "(en)", and Kokoro would say the mark aloud."""
        spec = importlib.util.spec_from_file_location("tts_worker", Path(speak.__file__).parents[1] / "apps/tts_worker.py")
        worker, voice = importlib.util.module_from_spec(spec), mock.Mock()
        with mock.patch.dict(sys.modules, numpy=mock.MagicMock(), soundfile=mock.MagicMock()):       # they are in a Python of its own
            spec.loader.exec_module(worker)
        worker.loaded["kokoro"] = voice
        voice.tokenizer.phonemize.return_value, voice.create.return_value = "lə (en)blˈuːtuːθ(fr) ɛt alymˈe", (mock.MagicMock(), 24000)
        worker.speak({"engine": "kokoro", "voice": "ff_siwis", "lang": "fr", "text": "Le Bluetooth est allumé", "out": "x"})
        voice.tokenizer.phonemize.assert_called_once_with("Le Bluetooth est allumé", "fr-fr")
        self.assertEqual((voice.create.call_args.args, voice.create.call_args.kwargs["is_phonemes"]), (("lə blˈuːtuːθ ɛt alymˈe",), True))
        self.assertIn("--offline", speak.TTS_HERE)


class TestSpeaker(unittest.TestCase):
    """The speaker, with its threads and its programs."""

    def setUp(self):
        """The voices' program and the one that sounds, made up."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.sounds = Path(folder.name) / "talk", Path(folder.name) / "sounded"
        self.folder.mkdir()
        for name, text in (("voices", VOICES), ("pw-play", f"#!/bin/sh\n[ -s \"$1\" ] && basename \"$1\" >>{self.sounds}\n"), ("missing", "#!/bin/sh\nexit 2\n")):
            (Path(folder.name) / name).write_text(text)
            (Path(folder.name) / name).chmod(0o755)
        self.idle = threading.Semaphore(0)
        self.threads = set(threading.enumerate())
        for patch in (mock.patch.dict(os.environ, PATH=f"{folder.name}:/usr/bin:/bin"), mock.patch.object(speak, "TTS_HERE", ["voices"]),
                      mock.patch.object(speak, "TTS_ENV", ["voices"]), mock.patch.object(process, "GRACE", 0.2),
                      mock.patch.object(speak.GLib, "idle_add", lambda func, *args: func(*args))):
            patch.start()
            self.addCleanup(patch.stop)
        self.speaker = speak.Speaker(str(self.folder), mock.Mock(), self.idle.release)
        self.addCleanup(self.speaker.close)

    def says(self, *texts, quiet=1):
        """Says them, and waits until it is quiet."""
        for text in texts:
            self.speaker.say(text, "kokoro", "ef_dora")
        for _ in range(quiet):
            self.assertTrue(self.idle.acquire(timeout=5))
        self.assertFalse(self.speaker.busy())

    def heard(self):
        """What has sounded."""
        return self.sounds.read_text().split() if self.sounds.exists() else []

    def test_goes_on(self):
        """One that it cannot say, that ends it, or that never comes: it is left out, and the next one is said."""
        with mock.patch.object(speak, "ANSWER", 0.3):
            for bad in ("Fails.", "Dies.", "Hangs."):
                with self.subTest(bad=bad):
                    before = len(self.heard())
                    self.says("Uno.")
                    self.says(bad)
                    self.assertTrue(self.speaker.failed)
                    self.says("Dos.")
                    self.assertFalse(self.speaker.failed)
                    self.assertEqual(len(self.heard()), before + 2)

    def test_one_wait_is_enough(self):
        """The voices do not answer: what was waiting behind that sentence is only written, and not waited for one by one."""
        begun = time.monotonic()
        with mock.patch.object(speak, "ANSWER", 0.3), mock.patch.object(speak, "LOAD", 0.3):
            self.says("Hangs.", "Hangs.", "Hangs.", "Hangs.", "Uno.")
        self.assertLess(time.monotonic() - begun, 0.6)
        self.assertEqual((self.heard(), self.speaker.failed), ([], True))

    def test_a_long_sentence(self):
        """It has more time the longer it is: a slow computer needs about what it lasts, and it must not be left without a voice."""
        asked = []
        with mock.patch.object(speak.Worker, "ask", lambda _worker, what, seconds: asked.append(seconds) or {"out": ""}):
            self.speaker.request({"warm": "kokoro"})
            for text in ("Hola.", "a, " * 1000):
                self.speaker.request({"engine": "kokoro", "text": text})
        self.assertEqual([round(seconds) for seconds in asked], [60, 31, 420])

    def test_what_is_not_an_answer(self):
        """What a library writes there is not taken for one: each sentence is still its own."""
        self.says("Chats.")
        self.says("Uno.")
        self.says("Dos.")
        self.assertEqual(self.heard(), ["say-1.wav", "say-2.wav", "say-3.wav"])

    def test_nothing_left(self):
        """Each recording goes once it has sounded, also those that were not said."""
        self.says("Uno.")
        self.speaker.say("Dos.", "kokoro", "ef_dora")
        self.speaker.say("Tres.", "kokoro", "ef_dora")
        self.speaker.stop()
        self.says("Cuatro.")
        end = time.monotonic() + 5
        while list(self.folder.iterdir()) and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertIn("say-", self.heard()[-1])

    def test_its_threads_end(self):
        """Closed, there is none: also with something in hand."""
        for text in ("Uno.", "Hangs."):
            speaker = speak.Speaker(str(self.folder), mock.Mock(), mock.Mock())
            speaker.say(text, "kokoro", "ef_dora")
            time.sleep(0.1)
            speaker.close()
        self.speaker.close()
        end = time.monotonic() + 5
        while (left := set(threading.enumerate()) - self.threads) and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(left, set())

    def test_without_network(self):
        """It begins with what uv already has, without asking the network; with it only if that was not enough, and what was to be said
        meanwhile is only written."""
        self.says("Uno.")
        self.assertEqual(self.heard(), ["say-1.wav"])
        begun, real = [], process.start

        def slow(argv, **more):
            """From the internet, it takes its time."""
            begun.append(argv[0])
            if argv[0] == "voices":
                self.assertFalse(self.speaker.busy())
                self.says("Tres.")             # at once, and nobody waits for it
            return real(argv, **more)
        self.speaker.close()
        self.speaker = speak.Speaker(str(self.folder), mock.Mock(), self.idle.release)
        self.addCleanup(self.speaker.close)
        with mock.patch.object(speak, "TTS_HERE", ["missing"]), mock.patch.object(process, "start", slow):
            self.speaker.warm("kokoro", "ef_dora")
            self.speaker.say("Dos.", "kokoro", "ef_dora")
            self.assertTrue(self.idle.acquire(timeout=5))
            end = time.monotonic() + 5
            while self.speaker.failed and time.monotonic() < end or "voices" not in begun:
                time.sleep(0.01)
        self.assertEqual(begun[:2], ["missing", "voices"])
        self.says("Cuatro.")
        self.assertEqual(len(self.heard()), 2)

    def test_closed_while_it_began(self):
        """Then not another one."""
        with mock.patch.object(speak, "TTS_HERE", ["missing"]), mock.patch.object(process, "start", wraps=process.start) as start:
            self.speaker.closed = True
            with self.assertRaises(OSError):
                self.speaker.request({"warm": "kokoro"})
        self.assertEqual([call.args[0][0] for call in start.call_args_list], ["missing"])

    def test_loudness(self):
        """From 0 to 1, and how long it is."""
        path = str(self.folder / "a.wav")
        with wave.open(path, "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(1000)
            file.writeframes(b"\x00\x00" * 500 + b"\x00\x40" * 500)
        env, seconds = speak.envelope(path)
        self.assertEqual((len(env), env[0], env[-1], seconds), (50, 0, 1, 1))


if __name__ == "__main__":
    unittest.main()
