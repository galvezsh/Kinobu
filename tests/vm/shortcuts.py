"""The keys that open something, pressed in the test VM as a person would, with Kinobu installed in it and its GNOME in --unsafe-mode
(lock.sh prepare). In its session: python3 ~/kinobu/tests/vm/shortcuts.py [terminal]"""

import ast
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

failed = 0


def js(code: str) -> str:
    """Something done inside GNOME Shell, and what it gives."""
    out = subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell",
                          "--method", "org.gnome.Shell.Eval", code], capture_output=True, text=True, check=False).stdout
    said = re.fullmatch(r"\(\w+, (.*)\)\s*", out, re.DOTALL)
    return ast.literal_eval(said[1]).strip('"') if said else ""                            # a text comes in its own quotes: "" is none


def keys(*names: str) -> None:
    """Keys as a person presses them."""
    js(f"""const C = imports.gi.Clutter; globalThis.hand ??= global.stage.context.get_backend().get_default_seat()
        .create_virtual_device(C.InputDeviceType.KEYBOARD_DEVICE); const all = {json.dumps(names)}.map(name => C['KEY_' + name]);
        all.forEach(key => hand.notify_keyval(0, key, 1)); all.toReversed().forEach(key => hand.notify_keyval(0, key, 0)); 1""")


def windows() -> str:
    """The apps that have a window."""
    return js("global.get_window_actors().map(a => a.meta_window.get_gtk_application_id() || a.meta_window.get_wm_class() || a.meta_window.title).join(' ')")


def front() -> str:
    """The app that has the keyboard: a window is there before it does."""
    return js("Main.overview.visible ? '' : global.display.focus_window?.get_gtk_application_id() ?? global.display.focus_window?.get_wm_class() ?? ''")


def notices() -> str:
    """What the notices on the list say."""
    return js("Main.messageTray.getSources().flatMap(s => s.notifications.map(n => n.body)).join(' | ')")


def said_that(key: str) -> bool:
    """True when a notice says one of the launcher's texts, in any of Kinobu's languages."""
    files = (Path(__file__).parents[2] / "files" / "i18n").glob("*.json")
    return any(json.loads(file.read_text(encoding="utf-8")).get("launch", {}).get(key, "\0") in notices() for file in files)


def setting(schema: str, key: str) -> str:
    """A GNOME setting."""
    return subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, check=False).stdout.strip()


def clear() -> None:
    """No window and no notice."""
    js("global.get_window_actors().forEach(a => a.meta_window.delete(0)); "
       "Main.messageTray.getSources().forEach(s => s.destroy()); Main.overview.hide(); 1")
    soon(lambda: not windows().strip() and not notices(), 4)


def soon(good: Callable[[], object], seconds: float = 12) -> bool:
    """True as soon as it is so."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if good():
            return True
        time.sleep(0.1)
    return False


def press(what: str, names: tuple[str, ...], good: Callable[[], object]) -> None:
    """One shortcut from an empty desktop."""
    global failed
    clear()
    keys(*names)
    well = soon(good)
    failed += not well
    print(f"{'ok  ' if well else 'FAIL'} {what}" + ("" if well else f"\n     windows: {windows()} | notices: {notices()}"), flush=True)


def default(kind: str) -> str:
    """The person's app for a type, "" without one."""
    return subprocess.run(["xdg-mime", "query", "default", kind], capture_output=True, text=True, check=False).stdout.strip()


CLOSING = """import gi
from gi.repository import Gio, GLib
loop, bus = GLib.MainLoop(), Gio.bus_get_sync(Gio.BusType.SESSION)
seen = Gio.DBusNodeInfo.new_for_xml("<node><interface name='org.gtk.Actions'><method name='DescribeAll'>"
                                    "<arg type='a{s(bgav)}' direction='out'/></method></interface></node>").interfaces[0]
def asked(_bus, _who, _path, _interface, _method, _values, call):
    call.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", "No such method")
    GLib.timeout_add(20, loop.quit)
bus.register_object("/org/gnome/Ptyxis", seen, asked, None, None)
Gio.bus_own_name_on_connection(bus, "org.gnome.Ptyxis", Gio.BusNameOwnerFlags.NONE, lambda *_: print("here", flush=True), None)
loop.run()"""


def terminals() -> int:
    """Super+Enter just after the last terminal went (AC21 of specs/from-omarchy). A Ptyxis that is closing answers with an
    error, but only for some milliseconds: ten times as it comes, and ten with one that always answers so before it goes."""
    clear()
    opened = {"as it comes": 0, "one that is closing": 0}
    for what in opened:
        for turn in range(10):
            closing = None
            if what != "as it comes":
                closing = subprocess.Popen([sys.executable, "-W", "ignore", "-c", CLOSING], stdout=subprocess.PIPE, text=True)
                closing.stdout.readline()
            else:
                time.sleep(turn * 0.01)
            keys("Super_L", "Return")
            opened[what] += soon(lambda: "Ptyxis" in front(), 4)
            if closing:
                closing.terminate()
            time.sleep(0.5)                                   # its shell reads what is typed
            keys("Control_L", "d")
            soon(lambda: not windows().strip(), 4)
    clear()
    for what, times in opened.items():
        print(f"{'ok  ' if times == 10 else 'FAIL'} the terminal after the last one, {what}: {times} of 10")
    return 0 if set(opened.values()) == {10} else 1


def main() -> int:
    """Each one of specs/shortcuts (AC1 to AC4)."""
    app = ("Super_L", "Shift_L")
    page = ("Super_L", "Control_L")
    press("files", (*app, "f"), lambda: "Nautilus" in windows())
    keys("Super_L", "w")
    press("the browser", (*app, "b"), lambda: windows().strip())
    press("the agent, or its notice", (*app, "a"), lambda: "Ptyxis" in windows() or said_that("no_agent"))
    for what, key, kind, text in (("mail", "e", "x-scheme-handler/mailto", "no_mail"), ("the calendar", "c", "text/calendar", "no_calendar"),
                                  ("music", "m", "audio/mpeg", "no_music"), ("text", "n", "text/plain", "no_editor")):
        entry = default(kind)
        press(f"{what}: {entry or 'no app, so a notice'}", (*app, key),
              (lambda: windows().strip()) if entry else (lambda text=text: said_that(text)))
    for what, key in (("sound", "a"), ("bluetooth", "b"), ("network", "n"), ("display", "d"), ("power", "p")):
        press(f"Settings: {what}", (*page, key), lambda what=what: "Settings" in windows() and what in setting("org.gnome.Settings", "last-panel"))
    press("Seasons", (*page, "t"), lambda: "os.kinobu.Themes" in windows())
    press("the screen's recorder", (*app, "r"), lambda: js("Main.screenshotUI.visible && Main.screenshotUI._castButton.checked") == "true")
    js("Main.screenshotUI.close(); 1")
    press("files again, in front", (*app, "f"), lambda: "Nautilus" in front())
    keys("Super_L", "w")
    closed = soon(lambda: "Nautilus" not in windows())
    subprocess.run(["gsettings", "set", "org.gnome.desktop.input-sources", "sources", "[('xkb', 'es'), ('xkb', 'us')]"], check=False)
    now = "Main.panel.statusArea.keyboard._inputSourceManager.currentSource.id"
    time.sleep(1)
    before = js(now)
    keys(*page, "space")
    changed = soon(lambda: js(now) not in ("", before))
    for what, well in (("Super+W closes the window", closed), (f"the keyboard's language, from {before} to {js(now)}", changed)):
        print(f"{'ok  ' if well else 'FAIL'} {what}", flush=True)
    clear()
    return 1 if failed or not closed or not changed else 0


if __name__ == "__main__":
    raise SystemExit(terminals() if sys.argv[1:] == ["terminal"] else main())
