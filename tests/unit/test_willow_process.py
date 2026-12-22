"""What Willow starts ends when it is told to, or is put down, and nothing is left of it; whoever started it (AC6 of specs/willow-inside)."""

import os
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from kinobu.apps import willow_cards
from kinobu.willow import claude, hear, process, settings, speak
from kinobu.willow.tools import Plan

STUBBORN = "#!/bin/sh\ntrap '' TERM\necho begun >>\"$0.begun\"\n{}while :; do sleep 0.02; done\n"


def until(true, seconds=5.0):
    """Waits for it."""
    end = time.monotonic() + seconds
    while not true():
        if time.monotonic() > end:
            raise AssertionError("it did not come")
        time.sleep(0.01)


class TestEnd(unittest.TestCase):
    """Programs that do not listen when they are told to end."""

    def setUp(self):
        """A folder that goes before all in PATH."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for patch in (mock.patch.dict(os.environ, PATH=f"{folder.name}:/usr/bin:/bin", XDG_RUNTIME_DIR=folder.name),
                      mock.patch.object(process, "GRACE", 0.2)):
            patch.start()
            self.addCleanup(patch.stop)

    def program(self, name, does=""):
        """One that goes on whatever it is told; what waits until it has begun."""
        (self.folder / name).write_text(STUBBORN.format(does))
        (self.folder / name).chmod(0o755)
        return lambda: until((self.folder / f"{name}.begun").exists)

    def buried(self, proc):
        """It is over, and not left as a zombie: somebody has waited for it. `returncode` alone does not look."""
        until(lambda: proc.returncode is not None)

    def test_one(self):
        """Told, and put down when its time is over; one that listens, at once; one that is over, or is not there, nothing."""
        begun = self.program("deaf")
        deaf = process.start(["deaf"])
        begun()
        process.end(deaf)
        self.buried(deaf)
        self.assertEqual(deaf.returncode, -9)
        good = process.start(["sleep", "30"])
        process.end(good)
        self.buried(good)
        self.assertEqual(good.returncode, -15)
        process.end(good)
        process.end(None)
        self.assertEqual(process.ending, set())

    def test_willow_ends(self):
        """With no time left to wait, what was told to end is put down there."""
        begun = self.program("deaf")
        with mock.patch.object(process, "GRACE", 60):
            deaf = process.start(["deaf"])
            begun()
            process.end(deaf)
            process.last(0.1)
        self.buried(deaf)

    def test_claude_code(self):
        """The one of a talk."""
        begun = self.program("claude")
        with mock.patch.object(settings, "CONFIG", str(self.folder / "voice.json")), \
                mock.patch.object(claude, "agent_path", lambda: str(self.folder / "claude")):
            talk = claude.Talk(settings.load(), self.folder / "servers.json", lambda _event: None)
        begun()
        talk.stop()
        self.buried(talk.proc)

    def test_microphone(self):
        """It is let go also when it does not listen, and when it goes by itself."""
        begun = self.program("pw-record")
        ear = hear.Listener(mock.Mock(), mock.Mock(), str(self.folder))
        ear.start()
        begun()
        ear.stop()
        self.buried(ear.proc)
        (self.folder / "pw-record").write_text("#!/bin/sh\nexit 1\n")
        ear = hear.Listener(mock.Mock(), mock.Mock(), str(self.folder))
        ear.start()
        ear.join(5)
        self.buried(ear.proc)
        self.assertTrue(ear.lost)

    def test_voice(self):
        """The program of the voices, and the one that sounds."""
        voices, player = self.program("uv", "echo '{\"warm\": 1}'\n"), self.program("pw-play")
        with mock.patch.object(speak, "TTS_HERE", ["uv"]), mock.patch.object(speak, "envelope", lambda _path: ([], 0.1)), \
                mock.patch.object(speak.GLib, "idle_add", lambda func, *args: func(*args)):
            speaker = speak.Speaker(str(self.folder), mock.Mock(), mock.Mock())
            speaker.warm("kokoro", "ef_dora")
            voices()
            speaker.wavs.put(("a.wav", speaker.turn))
            player()
            until(lambda: speaker.player and speaker.worker)
            speaker.close()
            self.buried(speaker.player)
            self.buried(speaker.worker.proc)

    def test_gate(self):
        """Its window goes, and who asked does not wait for ever."""
        self.program("gate")
        with mock.patch.object(willow_cards.sys, "executable", str(self.folder / "gate")), \
                mock.patch.object(willow_cards, "folder", lambda: self.folder):
            gate, gone, answers = willow_cards.Gate(), threading.Event(), queue.Queue()
            threading.Thread(target=lambda: answers.put(gate.ask(Plan(lambda _choice: None, "?"), gone.is_set)), daemon=True).start()
            until(lambda: gate.window)
            gone.set()
            self.assertEqual(answers.get(timeout=5), "")
            self.buried(gate.window)


if __name__ == "__main__":
    unittest.main()
