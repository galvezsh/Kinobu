# A scene for tests/desktop/shots.sh: Willow writes in an app while the one that has the clipboard is hung. It is told in time that it
# could not be, and nothing comes late, when that app is back. What it finds is in OUT_DIR/hung.txt.
# shellcheck shell=bash disable=SC2154  # start, js, $out and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
gnome-extensions enable shell@kinobu.os
echo before >"$HOME/a.txt"
start gnome-text-editor --standalone "$HOME/a.txt"
sleep 3
js 'Main.overview.hide()' >/dev/null
sleep 1
PYTHONPATH=src python3 - >"$out/hung.txt" 2>&1 <<'E2'
import os
import signal
import subprocess
import time

from gi.repository import Gio, GLib

from kinobu.willow import shell

bus = Gio.bus_get_sync(Gio.BusType.SESSION)
Gio.bus_own_name_on_connection(bus, "os.kinobu.Voice", Gio.BusNameOwnerFlags.NONE, None, None)
door = shell.Door(bus, print, print)
context = GLib.MainContext.default()
end = time.monotonic() + 3
while time.monotonic() < end:
    context.iteration(False)
    time.sleep(0.01)


def text() -> str:
    """What the editor has, by the clipboard of the test: it is saved, and read."""
    subprocess.run(("gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell", "--method",
                    "org.gnome.Shell.Eval", "const {Clutter} = imports.gi; const k = Clutter.get_default_backend().get_default_seat()"
                    ".create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE), n = () => imports.gi.GLib.get_monotonic_time();"
                    "[1, 0].forEach(d => (d ? [Clutter.KEY_Control_L, Clutter.KEY_s] : [Clutter.KEY_s, Clutter.KEY_Control_L])"
                    ".forEach(key => k.notify_keyval(n(), key, d))); 1"), capture_output=True, check=False)
    time.sleep(1)
    with open(os.path.expanduser("~/a.txt"), encoding="utf-8") as file:
        return file.read()


def write(words: str) -> str:
    """As Willow does, in the window in front."""
    window, begun = next(one for one in door.windows()["windows"] if one["front"]), time.monotonic()
    try:
        done = door.type(window["id"], words)
    except shell.NoDoor:
        done = "it could not be"
    return f"{done}, in {time.monotonic() - begun:.0f} s"


text()                                         # the first keyboard of a session with none: what it writes is lost
print("as always:", write("UNO "), repr(text()))
owner = subprocess.Popen(("wl-copy", "--foreground", "theirs"))
time.sleep(1.5)
os.kill(owner.pid, signal.SIGSTOP)
print("hung:", write("DOS "), repr(text()))
os.kill(owner.pid, signal.SIGCONT)
time.sleep(3)
print("back:", repr(text()), "and the clipboard is", repr(door.clipboard()))
print("after:", write("TRES "), repr(text()))
time.sleep(1.5)
print("the clipboard is", repr(door.clipboard()))
owner.kill()
E2
