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

    def test_drains(self):
        """Only when every reading says that the battery goes down; a charger that fills it slowly is not told."""
        down, up = {"state": 2, "watts": 9}, {"state": 1, "watts": 6}
        self.assertTrue(self.call("drains", [down] * 7))
        for readings in ([], [up] * 7, [down] * 6 + [up], [{"state": 2, "watts": 0}] * 7, [{"state": 4, "watts": 0}] * 7):
            self.assertFalse(self.call("drains", readings), readings)

    def test_disk_failing(self):
        """Worn, read-only or out of spare space; not a disk that is only hot."""
        for warnings in (["degraded"], ["temperature", "spare"], ["readonly"], ["volatile_mem"], ["pmr_readonly"]):
            self.assertTrue(self.call("diskFailing", warnings), warnings)
        for warnings in ([], ["temperature"], ["something_new"]):
            self.assertFalse(self.call("diskFailing", warnings), warnings)

    def test_cover_lost(self):
        """Blur my Shell's change is put back only when it is on and nothing calls it."""
        self.assertTrue(self.call("coverLost", True, "new", "cube", "old"))      # power saving, then a lock
        self.assertTrue(self.call("coverLost", True, "new", "old", None))        # the same, the cube turned off
        for healthy in ([True, "new", "cube", "new"], [True, "new", "new", "old"], [True, "new", "new", None],
                        [False, None, "cube", "old"], [True, None, "cube", "old"], [None, None, "gnome", None]):
            self.assertFalse(self.call("coverLost", *healthy), healthy)

    def test_cannot_open(self):
        """Only a Windows drive that should have opened: not one with a password, another format or already open."""
        drive = {"type": "ntfs", "usb": True, "mounted": False, "automount": True}
        self.assertTrue(self.call("cannotOpen", drive))
        for fine in ({"type": "crypto_LUKS"}, {"type": "BitLocker"}, {"type": ""}, {"type": "vfat"}, {"usb": False},
                     {"mounted": True}, {"automount": False}):
            self.assertFalse(self.call("cannotOpen", drive | fine), fine)

    def test_slow_usb(self):
        """Any USB 3 device at USB 2 speed, but a hub, a USB-C adapter's billboard or what is inside the computer."""
        device = {"speed": 480, "bos": bos(USB3), "class": "00", "removable": "removable"}
        for slow in ({}, {"removable": "unknown"}, {"class": "ef"}):
            self.assertTrue(self.call("slowUsb", device | slow), slow)
        for fine in ({"class": "09"}, {"class": "11"}, {"removable": "fixed"}, {"speed": 5000}, {"bos": bos(USB2)},
                     {"speed": None, "bos": [], "class": "", "removable": ""}):      # the last one: unplugged already
            self.assertFalse(self.call("slowUsb", device | fine), fine)

    def test_usb_name(self):
        """The maker once, and whatever of the two there is."""
        for maker, product, name in (("Realtek", "USB 10/100/1000 LAN", "Realtek USB 10/100/1000 LAN"),
                                     ("SanDisk", "Sandisk Ultra", "Sandisk Ultra"), ("", "Camera", "Camera"),
                                     ("Generic", "", "Generic"), ("", "", "")):
            self.assertEqual(self.call("usbName", maker, product), name)

    def test_faster_port(self):
        """A USB 3 device at USB 2 speed; not the same device in a fast port, nor a USB 2 one."""
        self.assertTrue(self.call("fasterPort", 480, bos(USB3)))
        self.assertFalse(self.call("fasterPort", 5000, bos(USB3)))
        self.assertFalse(self.call("fasterPort", 480, bos(USB2)))
        for broken in ([], [5], bos("05 0f 16 00 02 00 10"), bos("05 0f 16 00 02 07")):
            self.assertFalse(self.call("fasterPort", 480, broken), broken)
        self.assertFalse(self.call("fasterPort", None, bos(USB3)))
