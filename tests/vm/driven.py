#!/usr/bin/env python3
"""Grove in the test VM as it is, with a hand inside (grove.sh): each line that comes by the pipe ~/t/in is Python for its window's thread, and
what it gives goes to the pipe ~/t/out. `win`, `page` (the one that is seen) and `row(NAME)` are at hand. Usage: driven.py ARGS OF GROVE.
With QUICK=APP, how long that app takes from its start to its first frame with something in it, and it ends."""

import os
import sys
import threading
import time
from pathlib import Path

BEGUN = time.clock_gettime(time.CLOCK_BOOTTIME) - (int(Path("/proc/self/stat").read_text().rsplit(") ", 1)[1].split()[19]) / os.sysconf("SC_CLK_TCK"))
START = time.monotonic() - BEGUN
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import importlib  # noqa: E402

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib  # noqa: E402


def quick(name):
    """Until its first frame."""
    def added(app, window):
        """Its window: what its clock says after it is drawn."""
        def drawn(_clock):
            """The first one."""
            print(f"{name} {' '.join(sys.argv[1:])}: {(time.monotonic() - START) * 1000:.0f} ms", flush=True)
            os._exit(0)
        window.connect("map", lambda _w: window.get_frame_clock().connect("after-paint", drawn))
    real = Adw.Application.run
    Adw.Application.run = lambda app, argv: (app.connect("window-added", added), real(app, argv))[1]


def hand(app_module):
    """The thread that reads what is asked."""
    names = {"app_module": app_module, "GLib": GLib, "Adw": Adw}

    def asked(line, done):
        """In the window's thread."""
        win = Adw.Application.get_default().get_active_window()
        section = win and win.split.get_content()
        page = section and getattr(section, "page", None)
        names.update(win=win, page=page, row=lambda name: next(one for path, one in page.rows.items() if path.stem == name))
        try:
            done.append(eval(line, names))
        except Exception as fault:
            done.append(f"{type(fault).__name__}: {fault}")
        return False

    def read():
        """One line, one answer."""
        while True:
            line, done = Path.home().joinpath("t/in").read_text().strip(), []
            GLib.idle_add(asked, line, done)
            while not done:
                time.sleep(0.01)
            Path.home().joinpath("t/out").write_text(f"{done[0]}\n")
    threading.Thread(target=read, daemon=True).start()


name = os.environ.get("QUICK", "grove")
if "QUICK" in os.environ:
    quick(name)
module = importlib.import_module(f"kinobu.apps.{name}")
if "QUICK" not in os.environ:
    hand(module)
sys.exit(module.main(sys.argv[1:]))
