"""What the system's sound is at, asked only when PipeWire tells that something changed."""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from kinobu.willow import sound

# What `pw-dump --monitor` writes: all that there is, and then, at each line of the test, something of that kind
TELLS = r"""#!/bin/sh
echo '[ { "id": 56, "type": "PipeWire:Interface:Node", "version": 3 } ]'
while read -r kind; do printf '[\n  {\n    "id": 60,\n    "type": "PipeWire:Interface:%s",\n    "version": 3\n  }\n]\n' "$kind"; done <"$TOLD"
"""


def until(true) -> bool:
    """Waits for it, for a while."""
    end = time.monotonic() + 5
    while not true() and time.monotonic() < end:
        time.sleep(0.005)
    return bool(true())


class TestSound(unittest.TestCase):
    """The real one, with a PipeWire that tells what the test says."""

    def setUp(self):
        """Nothing is muted. What was asked is counted."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.asked, self.came, self.mic = Path(folder.name), 0, [], False
        for name, value in (("microphone", self.microphone), ("muted", lambda _speakers: False)):
            patch = mock.patch.object(sound, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        for patch in (mock.patch.object(sound.GLib, "idle_add", lambda func, *args: func(*args)),
                      mock.patch.dict("os.environ", PATH=str(self.folder), TOLD=str(self.folder / "told"))):
            patch.start()
            self.addCleanup(patch.stop)
        os.mkfifo(self.folder / "told")
        self.sound = sound.Sound(lambda *known: self.came.append(known))
        self.addCleanup(self.sound.close)

    def microphone(self):
        """What it says of it."""
        self.asked += 1
        return self.mic

    def program(self, text=TELLS):
        """Who tells the changes."""
        (self.folder / "pw-dump").write_text(text)
        (self.folder / "pw-dump").chmod(0o755)

    def tick(self):
        """One more, whole: how many times it asked."""
        before, looked = self.asked, len(self.came)
        self.sound.tick()
        self.assertTrue(until(lambda: len(self.came) > looked))
        return self.asked - before

    def test_told(self):
        """Asked at first, and then only when a device, another default or its volume change; whoever only asks does not count."""
        self.program()
        self.sound.open()
        with open(self.folder / "told", "w", encoding="utf-8", buffering=1) as tell:
            self.assertTrue(until(lambda: self.sound.watch.proc))
            time.sleep(0.05)
            self.tick()
            until(lambda: self.tick() == 0)
            self.assertEqual([self.tick() for _ in range(5)], [0] * 5)
            tell.write("Client\nPort\nLink\n")
            time.sleep(0.05)
            self.assertEqual(self.tick(), 0)
            for kind in ("Node", "Device", "Metadata"):
                self.mic = not self.mic
                tell.write(f"{kind}\n")
                self.assertTrue(until(lambda: self.sound.watch.changed), kind)
                self.assertEqual((self.tick(), self.came[-1]), (1, (self.mic, False)), kind)
                self.assertEqual(self.tick(), 0)

    def test_nobody_tells(self):
        """Without that program, or when it ends, it is asked each time, and it is started again after a while."""
        self.sound.open()
        self.assertTrue(until(lambda: not self.sound.watch.is_alive()))
        self.assertEqual([self.tick() for _ in range(3)], [1, 1, 1])
        self.program("#!/bin/sh\necho >>\"$0.ran\"\n")
        first = self.sound.watch
        self.tick()
        self.assertIs(self.sound.watch, first)
        self.sound.since -= sound.AGAIN + 1
        self.assertEqual(self.tick(), 1)
        self.assertTrue(until((self.folder / "pw-dump.ran").exists))
        self.assertIsNot(self.sound.watch, first)

    def test_nothing_is_left(self):
        """Closed: neither its program nor its thread, nor what was being asked; also closed just after it opened."""
        self.program()
        for wait in (True, False):
            self.sound.open()
            watch = self.sound.watch
            with open(self.folder / "told", "w", encoding="utf-8"):
                if wait:
                    self.assertTrue(until(lambda watch=watch: watch.proc))
                go, looks = threading.Event(), len(self.came)
                with mock.patch.object(sound, "microphone", lambda go=go: go.wait(5)):
                    self.sound.tick()
                    self.sound.close()
                    go.set()
                    self.assertTrue(until(lambda: not self.sound.asking))
                self.assertEqual(len(self.came), looks)
                watch.join(5)
                self.assertFalse(watch.is_alive())
                self.assertIsNotNone(watch.proc.returncode)
