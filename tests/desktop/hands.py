"""What the scene hands.sh does and looks at, inside its own GNOME: argv, the folder for what it leaves. As `hands.py OUT editor` and
`hands.py OUT cells`, one of the two windows it writes in."""

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import gi
from gi.repository import Gio, GLib

from kinobu.willow import shell

CELLS = "Rent\t700\nLight\t45\n"
ENORMOUS = 150_000_000                         # letters: over the largest message of the session's bus, 128 MiB
PRESS = ("const {Clutter, GLib} = imports.gi; globalThis.K ??= Clutter.get_default_backend().get_default_seat().create_virtual_device("
         "Clutter.InputDeviceType.KEYBOARD_DEVICE); for (const down of [1, 0]) K.notify_keyval(GLib.get_monotonic_time(), Clutter.KEY_%s, down); 1")
STATE = "Main.extensionManager.lookup('shell@kinobu.os').stateObj"


def window(kind: str, out: Path) -> None:
    """An editor that writes down what it has; or a sheet that, with F5, copies as LibreOffice Calc does, with F6 as a password
    manager, and with F7 an enormous text."""
    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk
    app = Gtk.Application(application_id=f"t.{kind}")
    offers = {Gdk.KEY_F5: {"image/png": b"\x89PNG" + b"0" * 2000, "text/html": b"<table></table>", "text/rtf": b"{\\rtf1}",
                           "text/plain;charset=utf-8": CELLS.encode()},
              Gdk.KEY_F6: {"text/plain;charset=utf-8": b"hunter2", "x-kde-passwordManagerHint": b"secret"},
              Gdk.KEY_F7: {"text/plain;charset=utf-8": b"a" * ENORMOUS}}

    def pressed(_keys: Gtk.EventControllerKey, key: int, *_: object) -> bool:
        """One of the copies."""
        if key not in offers:
            return False
        there.get_clipboard().set_content(Gdk.ContentProvider.new_union(
            [Gdk.ContentProvider.new_for_bytes(kind, GLib.Bytes.new(what)) for kind, what in offers[key].items()]))
        return True

    def begin(_app: Gtk.Application) -> None:
        """The window, with the cursor in its text."""
        nonlocal there
        there, view = Gtk.ApplicationWindow(application=app, title=kind, default_width=500, default_height=300), Gtk.TextView()
        text = view.get_buffer()
        text.connect("changed", lambda _text: (out / f"{kind}.txt").write_text(text.get_property("text"), "utf-8"))
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", pressed)
        view.add_controller(keys)
        there.set_child(view)
        there.present()
        view.grab_focus()
    there = None
    app.connect("activate", begin)
    app.run([])


class Trial:
    """Willow's side of the door, and what is asked of GNOME by itself."""

    def __init__(self, out: Path):
        """The name of Willow is taken, and the door waited for."""
        self.out, self.bus = out, Gio.bus_get_sync(Gio.BusType.SESSION)
        Gio.bus_own_name_on_connection(self.bus, "os.kinobu.Voice", Gio.BusNameOwnerFlags.NONE, None, None)
        self.door = shell.Door(self.bus, print, print)
        self.until(lambda: self.door.here, 10)

    @staticmethod
    def spin(seconds: float) -> None:
        """What comes is heard."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            GLib.MainContext.default().iteration(False)
            time.sleep(0.01)

    def until(self, so: Callable[[], object], seconds: float) -> bool:
        """Waits for it, no longer than that."""
        end = time.monotonic() + seconds
        while not so() and time.monotonic() < end:
            self.spin(0.05)
        return bool(so())

    def js(self, code: str) -> str:
        """Inside GNOME Shell."""
        return self.bus.call_sync("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell", "Eval", GLib.Variant("(s)", (code,)), None, 0, 20000, None).unpack()[1]

    def says(self, what: str, right: object, got: object = "") -> None:
        """One line."""
        print("ok " if right else "BAD", what, "" if right else repr(got), flush=True)

    def opened(self, kind: str) -> tuple[subprocess.Popen, int]:
        """One of the two windows, in front: its program, and its number."""
        app = subprocess.Popen((sys.executable, __file__, str(self.out), kind))
        self.until(lambda: any(one["title"] == kind and one["front"] for one in self.door.windows()["windows"]), 15)
        self.js("Main.overview.hide()")
        self.spin(1)
        return app, next(one["id"] for one in self.door.windows()["windows"] if one["title"] == kind)

    def text(self, kind: str = "editor") -> str:
        """What one of them has."""
        file = self.out / f"{kind}.txt"
        return file.read_text("utf-8") if file.exists() else ""

    def busy(self) -> None:
        """An app that is stopped when it is written in: it gets what was for it when it wakes up, and not what was copied before."""
        app, number = self.opened("editor")
        self.door.type(number, "a first one ")  # the first keyboard of a session with none: what it writes may be lost
        self.spin(2)
        for seconds in (0, 0.9, 2, 4):
            self.door.copy("what they had copied")
            self.spin(0.3)
            before = self.text()
            os.kill(app.pid, signal.SIGSTOP)
            said = self.door.type(number, "[of Willow]")
            self.spin(seconds)
            os.kill(app.pid, signal.SIGCONT)
            self.spin(1.8)
            got = (said, self.text()[len(before):], self.door.clipboard())
            self.says(f"an app that was busy for {seconds} s", got == (True, "[of Willow]", "what they had copied"), got)
        os.kill(app.pid, signal.SIGSTOP)
        self.door.type(number, "[late]")
        begun = time.monotonic()
        try:
            self.door.copy("another")
            told = "copied"
        except shell.NoDoor:
            told = "told"
        self.says("who comes while it is busy is told in time", told == "told" and time.monotonic() - begun < 4, (told, time.monotonic() - begun))
        os.kill(app.pid, signal.SIGCONT)
        self.spin(2)
        self.layouts(number)
        app.kill()

    def layouts(self, number: int) -> None:
        """Written with any keyboard; undone where there is a Z to press."""
        sources = Gio.Settings(schema_id="org.gnome.desktop.input-sources")
        for name in ("ru", "gr", "us+dvorak", "es"):
            sources.set_value("sources", GLib.Variant("a(ss)", [("xkb", name), ("xkb", "fr")]))
            Gio.Settings.sync()
            self.spin(1)
            manager = "Main.panel.statusArea.keyboard._inputSourceManager"
            self.js(f"Object.values({manager}.inputSources).find(one => one.xkbId === '{name}').activate(false)")
            self.spin(0.5)
            now = self.js(f"{manager}.currentSource.xkbId")
            self.says(f"the keyboard is {name}", now == f'"{name}"', now)
            before = self.text()
            said = self.door.type(number, f"\n[{name}]")        # in a line of its own: GTK undoes together what is written together
            self.spin(1.5)
            self.says(f"written with the keyboard {name}", (said, self.text()) == (True, f"{before}\n[{name}]"), (said, self.text()))
            undone = self.door.press(number, "undo")
            self.spin(0.5)
            latin = name not in ("ru", "gr")
            self.says(f"undone with it: {latin}", (undone, self.text()) == (latin, before if latin else f"{before}\n[{name}]"), (undone, self.text()))

    def copies(self) -> None:
        """What comes from a sheet of cells, from a password manager and from an enormous file."""
        app, number = self.opened("cells")
        self.js(PRESS % "Escape")               # the first keyboard of a session with none: what it presses may be lost
        self.spin(0.6)
        self.js(PRESS % "F5")
        self.spin(0.6)
        self.says("the cells are copied", self.door.clipboard() == CELLS)
        self.door.type(number, "x")
        self.spin(1.6)
        self.says("cells come back as text", self.door.clipboard() == CELLS, self.door.clipboard())
        self.js(PRESS % "F6")
        self.spin(0.6)
        try:
            got = self.door.clipboard()
        except shell.NoDoor as why:
            got = type(why)
        self.says("a password is not given", got is shell.Secret, got)
        self.door.type(number, "y")
        self.spin(1.6)
        self.says("nor left where it would be kept", self.door.clipboard() == "", self.door.clipboard())
        self.js(PRESS % "F7")
        self.spin(1.5)
        try:
            got = len(self.door.clipboard())
        except shell.NoDoor:
            got = "too slow"
        self.says("an enormous text, a part of it", got == 1_000_000, got)
        self.says("and GNOME goes on", self.js("1") == "1")
        app.kill()

    def files(self) -> None:
        """The settings that are a link, and a sheet that is not text."""
        off = f"[...{STATE}._parts.find(part => part.constructor.name === 'Notices')._off].join()"
        kept = Path.home() / "dotfiles" / "echo.json"
        for which in ("charger", "disk"):
            new = kept.with_suffix(".new")     # as whole.write does
            new.write_text(f'{{"off": ["{which}"]}}', "utf-8")
            new.replace(kept)
            self.says(f"a settings file that is a link is followed ({which})", self.until(lambda which=which: which in self.js(off), 4), self.js(off))
        for mode in ("light", "dark"):
            sheet = Path(os.environ["XDG_DATA_HOME"], "kinobu", f"shell-{mode}.css")
            sheet.write_bytes(b"/* \x80 */ #panel { color: red; }")
            self.spin(1)
            self.says(f"a sheet that is not UTF-8 is left out ({mode})", self.js(f"String({STATE}.sheet)") == '"null"', self.js(f"String({STATE}.sheet)"))
            sheet.write_text(f"/* {mode} */ #panel {{ color: red; }}", "utf-8")
        for apps, panels, sheet in (("prefer-light", "prefer-dark", "dark"), ("prefer-dark", "prefer-light", "light"), ("prefer-dark", "default", "dark"), ("prefer-light", "default", "light")):
            Gio.Settings(schema_id="org.gnome.desktop.interface").set_string("color-scheme", apps)
            Gio.Settings(schema_id="org.gnome.shell.ubuntu").set_string("color-scheme", panels)
            Gio.Settings.sync()
            self.spin(1)
            got = self.js(f"{STATE}.sheet?.get_basename()")
            self.says(f"apps {apps}, panels {panels}: the sheet of {sheet}", got == f'"shell-{sheet}.css"', got)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        window(sys.argv[2], Path(sys.argv[1]))
    else:
        trial = Trial(Path(sys.argv[1]))
        for part in os.environ.get("KINOBU_HANDS", "files copies busy").split():
            getattr(trial, part)()
        print("done")
