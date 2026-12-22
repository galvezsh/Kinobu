"""The reader of the screen's text, with a pretend Tesseract and a pretend zbar (specs/from-omarchy, AC2, AC4 and AC5)."""

import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
except (ImportError, ValueError):
    raise unittest.SkipTest("GdkPixbuf is not on this computer") from None

from kinobu.apps import screen_text
from kinobu.tools import launch

# It writes down how it was called and what it was given, and answers what the test left for that way and size
TESSERACT = """#!/usr/bin/python3 -I
import json, os, sys, time
from pathlib import Path
here, given = Path(sys.argv[0]).parent, sys.stdin.buffer.read()
kind, wide, high, most, points = given.split(maxsplit=4) if given.count(b"\\n") == 1 else [*given.partition(b"\\n")[0].split(), given.partition(b"\\n")[2]]
way = f"{sys.argv[sys.argv.index('--psm') + 1]} {wide.decode()}x{high.decode()}"
with open(here / "asked", "a") as f:
    f.write(json.dumps([way, sys.argv[1:], len(points), sorted(set(points))[:3], os.environ["OMP_THREAD_LIMIT"]]) + "\\n")
answers = json.loads((here / "answers").read_text())
if answers == "no model":
    sys.exit("Failed loading language 'Latin'\\nTesseract couldn't load any languages!")
sure, lines, wait = answers.get(way, [0, [], 0])
time.sleep(wait)
print("level page_num block_num par_num line_num word_num left top width height conf text".replace(" ", "\\t"))
print("1 1 0 0 0 0 0 0 9 9 -1 ".replace(" ", "\\t"))
for number, line in enumerate(lines):
    for place, word in enumerate(line.split()):
        print(*[5, 1, 1, 1, number, place, 0, 0, 9, 9, sure, word], sep="\\t")
"""


def png(wide: int, high: int, points: bytes | None = None) -> bytes:
    """A picture of one grey, or with these points (red, green and blue)."""
    data = points or b"\x80" * (wide * high * 3)
    image = GdkPixbuf.Pixbuf.new_from_data(data, GdkPixbuf.Colorspace.RGB, False, 8, wide, high, wide * 3)
    return bytes(image.save_to_bufferv("png", [], [])[1])


class TestScreenText(unittest.TestCase):
    """What the extension gives, and what it gets."""

    def setUp(self):
        """A computer with a pretend Tesseract, without zbar."""
        self.bin = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.bin)
        command = self.bin / "tesseract"
        command.write_text(TESSERACT)
        command.chmod(0o755)
        for patch in (mock.patch.dict(os.environ, {"PATH": f"{self.bin}:/usr/bin:/bin"}), mock.patch.dict(sys.modules, {"zbar": None})):
            patch.start()
            self.addCleanup(patch.stop)

    def read(self, picture: bytes, answers: object = None) -> tuple[str, str]:
        """The kind and the text, by the door that the extension uses."""
        (self.bin / "answers").write_text(json.dumps(answers or {}))
        (self.bin / "asked").write_text("")
        with mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(picture))), \
                mock.patch.object(sys, "stdout", io.StringIO()) as out:
            self.assertEqual(screen_text.main([]), 0)
        answer = json.loads(out.getvalue())
        self.assertEqual(set(answer), {"kind", "text"})
        return answer["kind"], answer["text"]

    def asked(self) -> list[list]:
        """How Tesseract was called."""
        return [json.loads(line) for line in (self.bin / "asked").read_text().splitlines()]

    def test_sure_at_first(self):
        """A small piece at twice its size, a large one as it is; its lines as they are; no second reading."""
        self.assertEqual(self.read(png(101, 40), {"6 202x80": [96, ["Hola,  ¿qué tal?", "Adiós"], 0]}), ("text", "Hola, ¿qué tal?\nAdiós"))
        (way, words, size, _points, threads), = self.asked()
        self.assertEqual((way, size, threads), ("6 202x80", 202 * 80, "1"))
        self.assertEqual(words, ["-", "-", "-l", "Latin", "--psm", "6", "tsv"])
        self.assertEqual(self.read(png(1000, 601), {"3 1000x601": [90, ["Una página"], 0]}), ("text", "Una página"))
        self.assertEqual([call[0] for call in self.asked()], ["3 1000x601"])

    def test_sure_at_the_second(self):
        """Not sure: the other ways too, and the surest one stays. Of the light one, only black and white is read."""
        answers = {"6 200x80": [60, ["Ho1a"], 0], "3 100x40": [70, ["Hola"], 0], "6 100x40": [91, ["Subtítulo"], 0]}
        self.assertEqual(self.read(png(100, 40, b"\xff\xff\xff\x20\x20\x20" * 2000), answers), ("text", "Subtítulo"))
        calls = {call[0]: call[3] for call in self.asked()}
        self.assertEqual(set(calls), set(answers))
        self.assertEqual(calls["6 100x40"], [0, 255])
        self.assertEqual(self.read(png(1000, 601), {"3 1000x601": [80, ["Antes"], 0], "6 1000x601": [70, ["Nada"], 0]}), ("text", "Antes"))
        self.assertEqual(sorted(call[0] for call in self.asked()), ["3 1000x601", "6 1000x601"])

    def test_never_sure(self):
        """Under 50 there is no text: a picture of a wood has none."""
        self.assertEqual(self.read(png(100, 40), {"6 200x80": [49, ["~ |"], 0], "3 100x40": [20, ["x"], 0]}), ("none", ""))
        self.assertEqual(self.read(png(100, 40)), ("none", ""))

    def test_codes(self):
        """A QR code in place of the text, all of them when there are several."""
        asked = []

        class Scanner:
            """zbar's."""

            def parse_config(self, words):
                """Which codes it looks for."""
                asked.append(words)

            def scan(self, image):
                """Found, as many as the test said."""
                image.found = [types.SimpleNamespace(data=text) for text in found]

        class Image:
            """zbar's."""

            def __init__(self, wide, high, kind, data):
                """One byte for each point."""
                asked.append((wide, high, kind, len(data)))

            def __iter__(self):
                """Its codes."""
                return iter(self.found)

        answers = {"6 202x80": [96, ["Hola"], 0]}
        with mock.patch.dict(sys.modules, {"zbar": types.SimpleNamespace(ImageScanner=Scanner, Image=Image)}):
            for found, said in ((["https://a.b"], ("qr", "https://a.b")), (["uno", "dos"], ("qr", "uno\ndos")), ([], ("text", "Hola"))):
                with self.subTest(found=found):
                    self.assertEqual(self.read(png(101, 40), answers), said)
                    self.assertEqual(asked, ["disable", "qrcode.enable", (101, 40, "Y800", 101 * 40)])
                    asked.clear()

    def test_missing(self):
        """Without the command, or without its model, it is said."""
        self.assertEqual(self.read(png(100, 40), "no model"), ("missing", ""))
        with mock.patch.object(screen_text.shutil, "which", return_value=None):
            self.assertEqual(self.read(png(100, 40)), ("missing", ""))

    def test_too_long(self):
        """The time is one for all the readings: one that does not answer is stopped, and what was read before counts."""
        with mock.patch.object(screen_text, "LONGEST", 0.6):
            self.assertEqual(self.read(png(100, 40), {"6 200x80": [99, ["Tarde"], 5]}), ("none", ""))
            self.assertEqual(self.read(png(100, 40), {"6 200x80": [60, ["Pronto"], 0], "3 100x40": [99, ["Tarde"], 5]}), ("text", "Pronto"))

    def test_not_a_picture(self):
        """Nothing, or something else, by the input: nothing found."""
        self.assertEqual([self.read(what) for what in (b"", b"hello")], [("none", "")] * 2)

    def test_nothing_on_the_disk(self):
        """Neither the picture nor the text is ever in a file (AC4)."""
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home)
        (self.bin / "answers").write_text("{}")
        with mock.patch.dict(os.environ, {"HOME": str(home), "TMPDIR": str(home)}), mock.patch("builtins.open", side_effect=AssertionError), \
                mock.patch.object(tempfile, "mkstemp", side_effect=AssertionError):
            self.assertEqual(screen_text.read(png(100, 40))["kind"], "none")
        self.assertEqual(list(home.rglob("*")), [])

    def test_its_doors(self):
        """kinobu-launch text asks GNOME for the marking, and says what to do when nobody answers there (AC19); text read is this."""
        for code, told in ((0, 0), (1, 1)):
            with mock.patch.object(launch.subprocess, "run", return_value=mock.Mock(returncode=code)) as asked, \
                    mock.patch.object(launch, "notice", return_value=1) as notice:
                self.assertEqual((launch.main(["text"]), notice.call_count), (told, told))
                self.assertEqual(asked.call_args.args[0][-1], "os.kinobu.Text.Mark")
        with mock.patch.object(launch, "run_app", return_value=0) as went:
            launch.main(["text", "read"])
            went.assert_called_once_with("text")


if __name__ == "__main__":
    unittest.main()
