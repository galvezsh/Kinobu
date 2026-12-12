"""The scroll speed's library (files/scroll), built and loaded into a program that stands for GNOME Shell."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from kinobu.paths import files_dir

LIBINPUT = "double libinput_event_pointer_get_scroll_value(void *e, int a) { (void) e; return a ? -10.0 : 10.0; }"
SHELL = """#include <stdio.h>
#include <stdlib.h>
double libinput_event_pointer_get_scroll_value(void *, int);
int main(void) { printf("%g %g %s", libinput_event_pointer_get_scroll_value(0, 0),
    libinput_event_pointer_get_scroll_value(0, 1), getenv("LD_PRELOAD") ? "kept" : "gone"); }"""


@unittest.skipUnless(shutil.which("gcc"), "needs gcc")
class TestScroll(unittest.TestCase):
    """What GNOME Shell gets for ten units of the fingers."""

    @classmethod
    def setUpClass(cls):
        """Build the library, a libinput that always says 10 and the program."""
        cls.folder = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        for name, source, options in (("libinput.so", LIBINPUT, ["-shared", "-fPIC"]),
                                      ("gnome-shell", SHELL, ["-L", str(cls.folder), "-l:libinput.so"])):
            subprocess.run(["gcc", "-x", "c", "-", "-o", str(cls.folder / name), "-x", "none", *options], input=source,
                           text=True, check=True, cwd=cls.folder)
        shutil.copy(cls.folder / "gnome-shell", cls.folder / "other")
        subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared", "-fvisibility=hidden", "-o",
                        str(cls.folder / "scroll.so"), str(files_dir() / "scroll/kinobu-scroll.c")], check=True)
        (cls.folder / ".config/kinobu").mkdir(parents=True)

    def ask(self, speed: str | None, program: str = "gnome-shell") -> str:
        """Run the program with a speed in the file."""
        file = self.folder / ".config/kinobu/scroll-speed"
        file.unlink(missing_ok=True)
        if speed is not None:
            file.write_text(speed)
        env = {**os.environ, "HOME": str(self.folder), "LD_PRELOAD": str(self.folder / "scroll.so"),
               "LD_LIBRARY_PATH": str(self.folder)}
        return subprocess.run([self.folder / program], env=env, capture_output=True, text=True, check=True).stdout

    def test_speed(self):
        """The distance times the speed; nothing odd in the file changes it, nor any other program."""
        self.assertEqual(self.ask("50\n"), "5 -5 gone")
        self.assertEqual(self.ask("150\n"), "15 -15 gone")
        for odd in (None, "", "fast", "0", "-50", "5000"):
            self.assertEqual(self.ask(odd), "10 -10 gone", odd)
        self.assertEqual(self.ask("50\n", "other"), "10 -10 gone")
