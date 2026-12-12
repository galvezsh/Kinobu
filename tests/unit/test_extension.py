"""The decisions of Kinobu's GNOME extension (rules.js), run with node when it is installed."""

import json
import shutil
import subprocess
import unittest

from kinobu.paths import files_dir

RULES = files_dir() / "extension" / "shell@kinobu.os" / "rules.js"
# What lsusb calls the Binary Object Store: a USB 3 stick, a USB 2 one with power saving only
USB3 = "05 0f 16 00 02 07 10 02 02 00 00 00 0a 10 03 00 0e 00 01 0a ff 07"
USB2 = "05 0f 0c 00 01 07 10 02 02 00 00 00"


def bos(text: str) -> list[int]:
    """The bytes of a dump."""
    return [int(byte, 16) for byte in text.split()]


@unittest.skipUnless(shutil.which("node"), "needs node")
class TestRules(unittest.TestCase):
    """rules.js, one call at a time."""

    def call(self, function: str, *args):
        """The result of one function."""
        script = (f"import {{{function}}} from {json.dumps(RULES.as_uri())};"
                  f"console.log(JSON.stringify({function}(...{json.dumps(args)})));")
        done = subprocess.run(["node", "--input-type=module", "--no-warnings", "-e", script], capture_output=True,
                              text=True, check=True)
        return json.loads(done.stdout)

    def reading(self, watts: float, state: int = 1, percentage: float = 40, full: float = 50):
        """One look at the battery."""
        return {"state": state, "percentage": percentage, "watts": watts, "energy": full * percentage / 100, "full": full}

    def test_charger(self):
        """Slow only when every reading says so, and never when the battery is nearly full."""
        self.assertEqual(self.call("charger", [self.reading(6)] * 7), {"what": "slow", "hours": 5})
        self.assertEqual(self.call("charger", [self.reading(9, state=2)] * 7), {"what": "drains"})
        for readings in ([], [self.reading(45)] * 7, [self.reading(6)] * 6 + [self.reading(30)],
                         [self.reading(6, percentage=85)] * 7, [self.reading(0)] * 7,
                         [self.reading(0, state=4, percentage=100)] * 7, [self.reading(6, full=0)] * 7,
                         [self.reading(9, state=2)] * 3 + [self.reading(6)] * 4):
            self.assertIsNone(self.call("charger", readings), readings)

    def test_cover_lost(self):
        """Blur my Shell's change is put back only when it is on and nothing calls it."""
        self.assertTrue(self.call("coverLost", True, "new", "cube", "old"))      # power saving, then a lock
        self.assertTrue(self.call("coverLost", True, "new", "old", None))        # the same, the cube turned off
        for healthy in ([True, "new", "cube", "new"], [True, "new", "new", "old"], [True, "new", "new", None],
                        [False, None, "cube", "old"], [True, None, "cube", "old"], [None, None, "gnome", None]):
            self.assertFalse(self.call("coverLost", *healthy), healthy)

    def test_faster_port(self):
        """A USB 3 device at USB 2 speed; not the same device in a fast port, nor a USB 2 one."""
        self.assertTrue(self.call("fasterPort", 480, bos(USB3)))
        self.assertFalse(self.call("fasterPort", 5000, bos(USB3)))
        self.assertFalse(self.call("fasterPort", 480, bos(USB2)))
        for broken in ([], [5], bos("05 0f 16 00 02 00 10"), bos("05 0f 16 00 02 07")):
            self.assertFalse(self.call("fasterPort", 480, broken), broken)
        self.assertFalse(self.call("fasterPort", None, bos(USB3)))
