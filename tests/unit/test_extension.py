"""The decisions of Kinobu's GNOME extension (rules.js), run with node when it is installed, and Willow's side of its door."""

import ctypes
import json
import math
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

# One Node for all the calls, for each one takes a tenth of a second to start: a line for each call, and a line with what it gave or with its fault
CALLS = """
import {createInterface} from 'node:readline';
const rules = await import(process.argv[1]);
for await (const line of createInterface({input: process.stdin})) {
    const [name, args, then] = JSON.parse(line);
    let answer;
    try {
        answer = {gave: rules[name](...args, ...eval(`[${then}]`))};
    } catch (error) {
        answer = {fault: `${error.stack}`};
    }
    console.log(JSON.stringify(answer));
}
"""


def bos(text: str) -> list[int]:
    """The bytes of a dump."""
    return [int(byte, 16) for byte in text.split()]


@unittest.skipUnless(shutil.which("node"), "needs node")
class TestRules(unittest.TestCase):
    """rules.js, one call at a time."""

    @classmethod
    def setUpClass(cls):
        """The Node that answers all of them."""
        cls.node = cls.enterClassContext(subprocess.Popen(["node", "--input-type=module", "--no-warnings", "-e", CALLS, RULES.as_uri()],
                                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"))

    def call(self, function: str, *args, then: str = ""):
        """The result of one function. `then`: one more argument, as it is written in JavaScript."""
        self.node.stdin.write(json.dumps([function, args, then]) + "\n")
        self.node.stdin.flush()
        answer = json.loads(self.node.stdout.readline())
        self.assertNotIn("fault", answer, answer.get("fault"))
        return answer.get("gave")                               # nothing at all is not written in JSON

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

    def test_pinch_of(self):
        """The way of the hand says which of the two it is; inside the overview, only what follows it, whichever way it goes."""
        mine = {"4-pinch": "apps", "4-spread": "desktop", "4-up": "lock"}
        apps, desktop = {"action": "apps", "way": 1, "goal": 2}, {"action": "desktop", "way": -1, "goal": 0}
        self.assertEqual([self.call("pinchOf", mine, closed, False) for closed in (0.5, -0.5)], [apps, desktop])
        self.assertEqual([self.call("pinchOf", mine, closed, True) for closed in (0.5, -0.5)], [apps, apps])
        turned = {"4-pinch": "lock", "4-spread": "overview"}
        self.assertEqual(self.call("pinchOf", turned, 0.5, True), {"action": "overview", "way": -1, "goal": 1})
        self.assertEqual(self.call("pinchOf", {"4-pinch": "overview", "4-spread": "apps"}, -0.5, True), {"action": "overview", "way": 1, "goal": 1})
        for slots, closed, inside in (({"4-up": "apps"}, 0.5, False), ({"4-pinch": "apps"}, -0.5, False), ({"4-spread": "desktop"}, -0.5, True),
                                      (mine, 0, False), ({}, 0.5, True)):
            self.assertIsNone(self.call("pinchOf", slots, closed, inside), slots)

    def test_pinch_starts(self):
        """A brush does nothing: three quarters of the hand, or one and a third, for what is done once; before that, what follows it."""
        def closed(scale):
            return -math.log2(scale)
        self.assertEqual([self.call("pinchStarts", closed(scale), False) for scale in (0.8, 0.74, 1.3, 1.34)], [False, True, False, True])
        self.assertEqual([self.call("pinchStarts", closed(scale), True) for scale in (0.95, 0.9, 1.05, 1.1)], [False, True, False, True])

    def test_pinch_place(self):
        """It begins where the overview is, without a jump, follows the hand to its goal and no further, and back to the desktop."""
        apps, windows = {"way": 1, "goal": 2}, {"way": 1, "goal": 1}
        for hand, what, closed, place in (((0, 0), apps, 0.12, 0), ((0, 0), apps, 0.62, 1.2), ((0, 0), apps, 3, 2), ((0, 0), apps, -1, 0),
                                          ((0, 0), windows, 3, 1), ((2, 2), apps, -0.62, 0.8), ((2, 2), apps, 1, 2), ((2, 2), apps, -3, 0),
                                          ((1, 1), apps, 3, 2), ((2, 2), windows, 1, 2), ((0, 0), {"way": -1, "goal": 2}, -0.62, 1.2)):
            with self.subTest(hand=hand, what=what, closed=closed):
                self.assertAlmostEqual(self.call("pinchPlace", {"from": hand[0], "back": hand[1]}, what, closed), place)

    def test_pinch_end(self):
        """More than half a place goes on, less goes back, and the end is the end. A movement that was half way counts by where it went."""
        for start, back, place, goal, end in ((0, 0, 0.4, 2, 0), (0, 0, 0.6, 2, 2), (0, 0, 2, 2, 2), (0, 0, 0, 2, 0), (2, 2, 1.6, 2, 2), (2, 2, 1.4, 2, 0),
                                              (1, 1, 1.4, 2, 1), (1, 1, 1.6, 2, 2), (1, 1, 0.4, 2, 0), (0, 0, 0.6, 1, 1), (2, 2, 2, 1, 2),
                                              (0.3, 2, 0, 2, 0), (0.3, 0, 0.9, 2, 2), (1.7, 2, 2, 2, 2), (1.4, 1, 1.4, 1, 1)):
            with self.subTest(start=start, back=back, place=place, goal=goal):
                self.assertEqual(self.call("pinchEnd", {"from": start, "back": back, "place": place}, {"goal": goal}), end)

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

    def wallpapers(self, text: str | None) -> list:
        """The list of a file with that text; what is called "gone" is not there."""
        return self.call("wallpapersOf", text, then="uri => !uri.includes('gone')")

    def test_wallpapers_of(self):
        """Two addresses for each workspace, twelve at most; what is not a file of this computer that is there counts as none."""
        a, b, none = "file:///a.jpg", "file:///b.jpg", ["", ""]
        for one, pair in ((a, [a, a]), ([a, b], [a, b]), ([a, "file:///gone.jpg"], [a, a]), (["https://x.org/a.jpg", b], [b, b]), ([a], [a, a]),
                          ("", none), ("file:///gone.jpg", none), ("https://x.org/a.jpg", none), ("file://server/a.jpg", none), ("/a.jpg", none),
                          (7, none), (None, none), ({"day": a}, none), ([], none), ([7, None], none), ([[a], b], [b, b])):
            self.assertEqual(self.wallpapers(json.dumps({"each": [one, b]})), [pair, [b, b]], one)
        self.assertEqual(self.wallpapers(json.dumps({"each": [a] * 13, "off": False, "later": 1})), [[a, a]] * 12)

    def test_no_wallpapers(self):
        """A file that is missing, broken or of another kind, or that says that the person does not want it: none, and nothing fails."""
        a = "file:///a.jpg"
        for text in (None, "", "{", "7", "null", '"each"', json.dumps([a]), "{}", '{"each": 7}', '{"each": null}', json.dumps({"each": {"0": a}}),
                     json.dumps({"each": a}), '{"each": []}', json.dumps({"each": [a], "off": True})):
            self.assertEqual(self.wallpapers(text), [], text)

    def test_wallpaper_of(self):
        """That of the workspace, in its mode; without one, that of the first that has it."""
        pairs = [["", ""], ["b", "b"], ["c", "d"], ["", ""]]
        for place, dark, uri in ((1, False, "b"), (2, False, "c"), (2, True, "d"), (0, False, "b"), (3, True, "b"), (9, True, "b")):
            self.assertEqual(self.call("wallpaperOf", pairs, place, dark), uri, (place, dark))
        self.assertEqual(self.call("wallpaperOf", [["c", "d"]], 1, True), "d")
        for nothing in ([], [["", ""]]):
            self.assertEqual(self.call("wallpaperOf", nothing, 0, False), "")

    def test_is_pick(self):
        """A picture is the person's when neither Kinobu wrote it nor the workspace has it already."""
        wrote, pair = ["a", "a"], ["c", "d"]
        for now, pick in ((["a", "a"], False), (["c", "d"], False), (["b", "b"], True), (["c", "c"], True), (["a", "d"], True), (["d", "c"], True)):
            self.assertEqual(self.call("isPick", now, wrote, pair), pick, now)
        self.assertTrue(self.call("isPick", ["a", "a"], None, None))       # nothing written yet, and a workspace out of the list

    def test_with_pick(self):
        """It changes that place alone: the rest stays as it was written, and those that are missing before it are empty."""
        gone = ["file:///gone.jpg", ["a", "b"], 7]
        for each, place, now, after in ((gone, 1, ["c", "c"], [gone[0], "c", 7]), (gone, 0, ["c", "d"], [["c", "d"], ["a", "b"], 7]),
                                        (["a"], 3, ["c", "c"], ["a", "", "", "c"]), (["a"], 1, ["c", "c"], ["a", "c"]), (None, 1, ["c", "c"], ["", "c"]),
                                        ({"0": "a"}, 0, ["c", "c"], ["c"]), (["a"] * 12, 11, ["c", "c"], ["a"] * 11 + ["c"]), (["a"], 12, ["c", "c"], ["a"])):
            self.assertEqual(self.call("withPick", each, place, now), after, (each, place))

    def test_by_nearness(self):
        """The workspace in use, and out from it."""
        for count, here, order in ((4, 2, [2, 1, 3, 0]), (4, 0, [0, 1, 2, 3]), (4, 3, [3, 2, 1, 0]), (1, 0, [0])):
            self.assertEqual(self.call("byNearness", count, here), order)

    def test_kept_of(self):
        """The nearest pictures while they fit, the first always, each one counted once; one of an unknown size is the next to be read."""
        sizes = dict.fromkeys("abcd", 5120 * 2880 * 4 * 4 / 3)
        one = sizes["a"]
        for addresses, room, kept in (("abcd", 256 * 1024 ** 2, "abc"), ("abcd", one * 4, "abcd"), ("abcd", one * 4 - 1, "abc"), ("abcd", one, "a"),
                                      ("abcd", 0, "a"), ("aabac", one * 2, "ab"), ("ababac", one * 3, "abc"), ("axbc", one * 4, "ax"), ("axbc", one, "a"),
                                      ("xab", 0, "x"), ("", one, "")):
            self.assertEqual(self.call("keptOf", list(addresses), sizes, room), list(kept), (addresses, room))
        self.assertEqual(self.call("keptOf", ["", "a", ""], sizes, one), ["a"])
        self.assertEqual(self.call("keptOf", ["a", "b", "c"], {"a": 5, "b": 9, "c": 1}, 7), ["a"])      # not a farther one because it is small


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
