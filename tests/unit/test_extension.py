"""The decisions of Kinobu's GNOME extension (rules.js), run with node when it is installed, and Willow's side of its door."""

import json
import shutil
import subprocess
import unittest
from unittest import mock

from kinobu.paths import files_dir
from kinobu.willow import shell, states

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

    def test_dock_room(self):
        """Only a dock at the bottom that hides: one that stays is out of the work area already."""
        hides = {"position": "BOTTOM", "fixed": False, "icons": 48}
        self.assertEqual(self.call("dockRoom", hides), 88)
        for none in ({"fixed": True}, {"position": "LEFT"}):
            self.assertEqual(self.call("dockRoom", hides | none), 0)
        self.assertEqual(self.call("dockRoom", {}), 0)                           # no dock at all

    def test_capsule_place(self):
        """At the bottom, in the middle, over the dock whichever it is, on the screen asked for."""
        screen = {"x": 1920, "y": 0, "width": 1600, "height": 900}
        area, size = screen | {"y": 32, "height": 868}, {"width": 620, "height": 70}
        self.assertEqual(self.call("capsulePlace", area, screen, size, 0), [2410, 818])
        self.assertEqual(self.call("capsulePlace", area, screen, size, 88), [2410, 730])
        fixed = area | {"height": 788}
        self.assertEqual(self.call("capsulePlace", fixed, screen, size, 0), [2410, 738])
        self.assertEqual(self.call("capsulePlace", area, screen, size | {"height": 2000}, 0)[1], 32)   # its top is seen


class TestDoor(unittest.TestCase):
    """The calls of Willow to the extension, with a bus that only writes them down."""

    def setUp(self):
        """The door as it comes when Willow starts."""
        self.bus, self.escaped = mock.Mock(), mock.Mock()
        with mock.patch.object(shell.Gio, "bus_watch_name_on_connection") as watch:
            self.door = shell.Door(self.bus, self.escaped)
        _bus, _name, _flags, self.came, self.went = watch.call_args.args
        self.pressed = self.bus.signal_subscribe.call_args.args[-1]

    def asked(self):
        """What it was asked since the last time."""
        calls = [(c.args[3], c.args[4].unpack()[0]) for c in self.bus.call.call_args_list]
        self.bus.call.reset_mock()
        return calls

    def test_without_the_extension(self):
        """Nothing is asked, and nothing breaks."""
        self.door.esc(True)
        self.door.focus(True)
        self.assertEqual(self.asked(), [])

    def test_esc(self):
        """Asked once for each change; asked again after an unlock, if it is still wanted."""
        self.came()
        self.door.esc(False)
        self.door.esc(True)
        self.door.esc(True)
        self.assertEqual(self.asked(), [("Esc", True)])
        self.went()
        self.came()
        self.assertEqual(self.asked(), [("Esc", True)])
        self.door.esc(False)
        self.went()
        self.came()
        self.assertEqual(self.asked(), [("Esc", False)])

    def test_escaped(self):
        """One that was on its way when Esc was given back is of nobody."""
        self.came()
        self.door.esc(True)
        self.pressed()
        self.escaped.assert_called_once()
        self.door.esc(False)
        self.pressed()
        self.escaped.assert_called_once()

    def test_moments(self):
        """Esc is Willow's only where it does something, and never while the window in front can need it."""
        for moment in states.TAKES_ESC:
            self.assertNotEqual(states.next(moment, "esc"), states.Step("", moment))
        for moment in ("closed", "paused", "muted", "thinking", "speaking", "doing", "their_question", "their_end"):
            self.assertNotIn(moment, states.TAKES_ESC)
