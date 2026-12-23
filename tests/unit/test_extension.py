"""The decisions of Kinobu's GNOME extension (rules.js), run with node when it is installed, and Willow's side of its door."""

import ctypes
import json
import shutil
import subprocess
import unittest
from pathlib import Path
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
        """Only a dock at the bottom that hides, while it is out: one that stays is out of the work area already."""
        out = {"position": "BOTTOM", "fixed": False, "icons": 48, "shown": True}
        self.assertEqual(self.call("dockRoom", out), 88)
        for none in ({"shown": False}, {"fixed": True}, {"fixed": True, "shown": False}, {"position": "LEFT"}, {"position": "RIGHT"},
                     {"position": "TOP"}):
            self.assertEqual(self.call("dockRoom", out | none), 0, none)
        self.assertEqual(self.call("dockRoom", {}), 0)                           # no dock at all
        self.assertEqual(self.call("dockRoom", {"shown": False}), 0)

    def test_dock_seen(self):
        """Out or coming; not going, hidden, or none. One just made is out before it says so."""
        docks = [(2, 1, True), (1, 0, True), (1, 0.5, True), (3, 1, False), (3, 0.5, False), (0, 0, False), (0, 1, True)]
        script = (f"import {{dockSeen}} from {json.dumps(RULES.as_uri())}; console.log(JSON.stringify({json.dumps(docks)}.map("
                  "([state, slideX]) => dockSeen({getDockState: () => state, child: {slideX}}))));")
        done = subprocess.run(["node", "--input-type=module", "--no-warnings", "-e", script], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(done.stdout), [seen for _state, _out, seen in docks])
        self.assertFalse(self.call("dockSeen", None))

    def test_moved(self):
        """Left anywhere, it is there again, whole inside; and grows upwards, or downwards at the top."""
        area, size = {"x": 0, "y": 32, "width": 1280, "height": 768}, {"width": 620, "height": 75}
        for left, place in (([200, 300], [200, 300]), ([0, 32], [0, 32]), ([660, 725], [660, 725]),       # the corners
                            ([-300, 100], [0, 100]), ([1100, 790], [660, 725]), ([330, -20], [330, 32])):  # dropped half out
            at = self.call("movedFrom", area, size | {"x": left[0], "y": left[1]})
            self.assertEqual(self.call("movedPlace", area, size, at), place, left)
        middle = self.call("movedFrom", area, size | {"x": 200, "y": 400})
        self.assertEqual(self.call("movedPlace", area, size | {"height": 300}, middle), [200, 175])      # its bottom stays
        top = self.call("movedFrom", area, size | {"x": 330, "y": 32})
        self.assertEqual(self.call("movedPlace", area, size | {"height": 300}, top), [330, 32])
        self.assertEqual(self.call("movedPlace", area, size, top), [330, 32])                            # and short again
        self.assertEqual(self.call("movedPlace", area, size | {"height": 2000}, top), [330, 32])

    def test_moved_on_another_screen(self):
        """The same place of it, one at the left too; or none, if it does not reach so far."""
        area, size = {"x": 0, "y": 32, "width": 1920, "height": 1048}, {"width": 620, "height": 75}
        near = self.call("movedFrom", area, size | {"x": 850, "y": 805})                                  # 200 to the right, 200 up
        left = {"x": -1600, "y": 0, "width": 1600, "height": 900}
        self.assertEqual(self.call("movedPlace", left, size, near), [-910, 625])
        small = {"x": 0, "y": 0, "width": 1280, "height": 800}
        edge = self.call("movedFrom", area, size | {"x": 1050, "y": 805})                                 # 400 to the right: it fits by its edge
        self.assertEqual(self.call("movedPlace", small, size, edge), [660, 525])
        for far in ({"x": 1300, "y": 805}, {"x": 650, "y": 40}):
            self.assertIsNone(self.call("movedPlace", small, size, self.call("movedFrom", area, size | far)), far)

    def test_is_home(self):
        """Almost in its usual place, it is there."""
        for place, home in (((330, 713), True), ((370, 713), True), ((371, 713), False), ((289, 713), False), ((330, 673), True),
                            ((330, 672), False), ((369, 752), True)):
            self.assertIs(self.call("isHome", {"x": place[0], "y": place[1]}, [330, 713]), home, place)

    def test_is_over(self):
        """The pointer on the capsule, or in the gap under it."""
        place = {"x": 330, "y": 718, "width": 620, "height": 70}
        for point, over in (([330, 718], True), ([949, 787], True), ([600, 795], True), ([600, 800], False), ([600, 717], False),
                            ([329, 750], False), ([950, 750], False)):
            self.assertIs(self.call("isOver", point, place), over, point)

    def test_capsule_place(self):
        """At the bottom, in the middle, over the dock whichever it is, on the screen asked for."""
        screen = {"x": 1920, "y": 0, "width": 1600, "height": 900}
        area, size = screen | {"y": 32, "height": 868}, {"width": 620, "height": 70}
        self.assertEqual(self.call("capsulePlace", area, screen, size, 0), [2410, 818])
        self.assertEqual(self.call("capsulePlace", area, screen, size, 88), [2410, 730])
        fixed = area | {"height": 788}
        self.assertEqual(self.call("capsulePlace", fixed, screen, size, 0), [2410, 738])
        self.assertEqual(self.call("capsulePlace", area, screen, size | {"height": 2000}, 0)[1], 32)   # its top is seen

    def test_half_of(self):
        """The two halves make the whole, also of an odd width."""
        area = {"x": 1920, "y": 32, "width": 1601, "height": 868}
        self.assertEqual(self.call("halfOf", area, "left"), [1920, 32, 800, 868])
        self.assertEqual(self.call("halfOf", area, "right"), [2720, 32, 801, 868])

    def test_clipboard_kind(self):
        """A picture before its address, files before their names, and whatever there is if it is nothing known."""
        for kinds, kept in ((["text/html", "image/png"], "image/png"), (["text/plain", "x-special/gnome-copied-files"], "x-special/gnome-copied-files"),
                            (["text/html", "text/plain;charset=utf-8"], "text/plain;charset=utf-8"), (["audio/x"], "audio/x"), ([], None),
                            (["text/plain;charset=utf-8", "text/rtf", "text/html", "image/png"], "text/plain;charset=utf-8"),        # cells of a sheet, with their picture
                            (["application/x-openoffice-embed-source-xml", "image/png"], "image/png")):
            self.assertEqual(self.call("clipboardKind", kinds), kept)

    def test_secret(self):
        """What a password manager marks."""
        self.assertTrue(self.call("isSecret", ["text/plain", "x-kde-passwordManagerHint"]))
        self.assertFalse(self.call("isSecret", ["text/plain"]))

    def test_up_to(self):
        """The beginning of a text, with no letter cut in two."""
        for text, given in (("ñandú", "ñandú"), ("ñandúes", "ñandú"), ("ñand🌲", "ñand"), ("", "")):
            self.assertEqual(self.call("upTo", text, 5), given)

    def test_has_latin(self):
        """Whether a keyboard has a V, for all those that Ubuntu has: as the library that GNOME reads them with says."""
        wrong, seen = [], self.layouts()
        script = (f"import {{hasLatin}} from {json.dumps(RULES.as_uri())}; console.log(JSON.stringify({json.dumps(list(seen))}.map(hasLatin)));")
        said = subprocess.run(["node", "--input-type=module", "--no-warnings", "-e", script], capture_output=True, text=True, check=True).stdout
        for (name, there), told in zip(seen.items(), json.loads(said), strict=True):
            if there != told and name not in self.FEW:
                wrong.append((name, there))
        self.assertEqual(wrong, [])
        self.assertGreater(len(seen), 300)

    # With our letters but for a V or a Z, or kept by very few: their names say nothing
    FEW = ("al+veqilharxhi", "ca+ike", "cz+ucw", "gh+fula", "gh+hausa", "id+javanese", "id+melayu-phonetic", "id+melayu-phoneticx", "id+pegon-phonetic", "ie+ogam", "jp+kana",
           "jp+mac", "lv+modern-cyr", "ng+hausa", "ng+yoruba", "ph+capewell-dvorak-bay", "ph+capewell-qwerf2k6-bay", "ph+colemak-bay", "ph+dvorak-bay", "ph+qwerty-bay",
           "pl+ru_phonetic_dvorak", "se+swl", "us+chr")

    def layouts(self) -> dict[str, bool]:
        """Each keyboard of the computer, and whether it has a v and a z with no other key."""
        rules = Path("/usr/share/X11/xkb/rules/evdev.lst")
        try:
            xkb = ctypes.CDLL("libxkbcommon.so.0")
        except OSError:
            self.skipTest("needs libxkbcommon")
        if not rules.exists():
            self.skipTest("needs the list of keyboards")

        class Names(ctypes.Structure):
            """xkb_rule_names."""
            _fields_ = [(name, ctypes.c_char_p) for name in ("rules", "model", "layout", "variant", "options")]
        symbols = ctypes.POINTER(ctypes.c_uint32)
        xkb.xkb_context_new.restype = xkb.xkb_keymap_new_from_names.restype = ctypes.c_void_p
        xkb.xkb_context_set_log_level.argtypes = [ctypes.c_void_p, ctypes.c_int]
        xkb.xkb_keymap_new_from_names.argtypes = [ctypes.c_void_p, ctypes.POINTER(Names), ctypes.c_int]
        xkb.xkb_keymap_key_get_syms_by_level.argtypes = [ctypes.c_void_p, *[ctypes.c_uint32] * 3, ctypes.POINTER(symbols)]
        xkb.xkb_keymap_unref.argtypes = xkb.xkb_context_unref.argtypes = [ctypes.c_void_p]
        context, seen, got = xkb.xkb_context_new(0), {}, symbols()
        xkb.xkb_context_set_log_level(context, 10)
        sections = dict(part.split("\n", 1) for part in rules.read_text("utf-8").split("! ") if "\n" in part)
        names = [line.split()[0] for line in sections["layout"].splitlines() if line.strip()]
        names += [f"{line.split()[1].rstrip(':')}+{line.split()[0]}" for line in sections["variant"].splitlines() if line.strip()]
        for name in names:
            country, _, variant = name.partition("+")
            keymap = xkb.xkb_keymap_new_from_names(context, ctypes.byref(Names(b"evdev", b"pc105", country.encode(), variant.encode(), b"")), 0)
            if not keymap:                     # "custom", which is empty
                continue
            found = {got[at] for key in range(9, 130) for at in range(xkb.xkb_keymap_key_get_syms_by_level(keymap, key, 0, 0, ctypes.byref(got)))}
            seen[name] = {ord("v"), ord("z")} <= found
            xkb.xkb_keymap_unref(keymap)
        xkb.xkb_context_unref(context)
        return seen

    def test_area_of(self):
        """The screen's text: from any corner to the opposite one, whole and inside the stage; a click is not an area."""
        stage = [1536, 960]
        for start, end in (([100.6, 50.2], [300.2, 90.9]), ([300.2, 90.9], [100.6, 50.2]), ([300.2, 50.2], [100.6, 90.9])):
            self.assertEqual(self.call("areaOf", start, end, stage), [100, 50, 201, 41])
        self.assertEqual(self.call("areaOf", [-3, 950], [1540, 965], stage), [0, 950, 1536, 10])
        for area, small in (([5, 5, 8, 8], False), ([5, 5, 7, 200], True), ([5, 5, 200, 7], True), ([5, 5, 0, 0], True)):
            self.assertEqual(self.call("tooSmall", area), small, area)

    def test_first_words(self):
        """What the notice shows of a text: one line, 80 letters at most, no letter cut in two."""
        self.assertEqual(self.call("firstWords", " Hola,\n¿qué  tal?\n"), "Hola, ¿qué tal?")
        self.assertEqual(self.call("firstWords", "🌲" * 80), "🌲" * 80)
        self.assertEqual(self.call("firstWords", "🌲" * 79 + " y más"), "🌲" * 79 + "…")

    def test_still_there(self):
        """Ctrl+Z only if what is before the cursor is what was written, as far as the app tells."""
        self.assertTrue(self.call("stillThere", "uno", "lo de antes", "lo de antes"))          # a GTK app, with nothing done since
        for written, before, there in (("uno\ndos", "antes uno\ndos", True), ("uno\ndos", "dos", True), ("uno", "uno y más", False), ("uno", "", False),
                                       ("uno", None, True), ("a  b", "x a\u00a0b", True), ("uno", "otra cosa", False), ("", "x", True)):
            self.assertEqual(self.call("stillThere", written, "nada", before), there, (written, before))


class TestDoor(unittest.TestCase):
    """The calls of Willow to the extension, with a bus that only writes them down."""

    def setUp(self):
        """The door as it comes when Willow starts."""
        self.bus, self.escaped, self.erased = mock.Mock(), mock.Mock(), mock.Mock()
        with mock.patch.object(shell.Gio, "bus_watch_name_on_connection") as watch:
            self.door = shell.Door(self.bus, self.escaped, self.erased)
        _bus, _name, _flags, self.came, self.went = watch.call_args.args
        self.pressed = {call.args[2]: call.args[-1] for call in self.bus.signal_subscribe.call_args_list}

    def asked(self):
        """What it was asked since the last time."""
        calls = [(c.args[3], c.args[4].unpack()[0]) for c in self.bus.call.call_args_list]
        self.bus.call.reset_mock()
        return calls

    def test_without_the_extension(self):
        """Nothing is asked, and nothing breaks."""
        self.door.esc(True)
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

    def test_delete(self):
        """As Esc, and each one apart."""
        self.came()
        self.door.esc(True)
        self.door.erase(True)
        self.door.erase(True)
        self.assertEqual(self.asked(), [("Esc", True), ("Erase", True)])
        self.door.erase(False)
        self.went()
        self.came()
        self.assertEqual(self.asked(), [("Erase", False), ("Esc", True)])

    def test_asked(self):
        """Waited for; `NoDoor` without the extension, with the screen locked, and when GNOME does not answer."""
        was = {"id": 7, "place": [0, 0, 800, 600]}
        calls = {"windows": (), "act": (7, "left"), "put": (was,), "selected": (), "clipboard": (), "keep": (), "give": (1,),
                 "copy": ("ñ",), "type": (7, "ñ"), "press": (7, "undo")}
        for name, args in calls.items():
            with self.assertRaises(shell.NoDoor):
                getattr(self.door, name)(*args)
        self.bus.call_sync.assert_not_called()
        self.came()
        self.bus.call_sync.return_value.unpack.return_value = ('{"windows": []}',)
        self.assertEqual(self.door.windows(), {"windows": []})
        self.bus.call_sync.return_value.unpack.return_value = (True,)
        self.assertTrue(self.door.put(was))
        self.assertEqual(json.loads(self.bus.call_sync.call_args.args[4].unpack()[1]), was)
        self.bus.call_sync.return_value.unpack.return_value = ()
        self.assertIsNone(self.door.copy("ñ"))
        self.bus.call_sync.side_effect = shell.GLib.Error("gone")
        for name, args in calls.items():
            with self.assertRaises(shell.NoDoor):
                getattr(self.door, name)(*args)
        for error, kind in ((shell.SECRET, shell.Secret), ("org.freedesktop.DBus.Error.Failed", shell.NoDoor)):
            self.bus.call_sync.side_effect = shell.Gio.DBusError.new_for_dbus_error(error, "x")
            with self.assertRaises(shell.NoDoor) as told:
                self.door.clipboard()
            self.assertIs(type(told.exception), kind)

    def test_escaped(self):
        """One that was on its way when its key was given back is of nobody."""
        self.came()
        for take, signal, told in ((self.door.esc, "Escaped", self.escaped), (self.door.erase, "Erased", self.erased)):
            take(True)
            self.pressed[signal]()
            told.assert_called_once()
            take(False)
            self.pressed[signal]()
            told.assert_called_once()

    def test_moments(self):
        """Esc is Willow's in every moment that it is on the screen, and closes it in all of them."""
        self.assertEqual(set(states.TAKES_ESC), set(states.TABLE) - {"closed"})
        for moment in states.TAKES_ESC:
            self.assertEqual(states.next(moment, "esc").then, "closed")
