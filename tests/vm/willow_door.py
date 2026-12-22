"""The extension's door with real windows, in the test VM: each call that Willow makes, and who is not let in. Its GNOME
runs in --unsafe-mode, for the keys that a person would press. Usage: willow.sh door (see it)"""

import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, os.path.expanduser("~/kinobu/src"))
from gi.repository import Gio, GLib  # noqa: E402

from kinobu.willow import shell  # noqa: E402

TEXT = Path(f"/tmp/door-{os.getpid()}.txt")          # a new one: the text editor brings back what was not saved
WHOLE = "Buenos días, señor: «¿qué tal?» 😀\nDos líneas."
LONG = "".join(f"Línea {n}: el pingüino comió ñoquis 😀 y siguió.\n" for n in range(120))
failed = 0


def ok(what: str, good: object, said: object = "") -> None:
    """One line."""
    global failed
    failed += not good
    print(f"{'ok  ' if good else 'FAIL'} {what}" + ("" if good else f"\n     {said}"), flush=True)


def soon(good: Callable[[], object], seconds: float = 5) -> bool:
    """True as soon as it is so."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        with contextlib.suppress(shell.NoDoor):
            if good():
                return True
        time.sleep(0.05)
    return False


def js(code: str) -> str:
    """Something done inside GNOME Shell."""
    return subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell",
                           "--method", "org.gnome.Shell.Eval", code], capture_output=True, text=True, check=False).stdout


def keys(*names: str) -> None:
    """Keys as a person presses them."""
    js(f"""const C = imports.gi.Clutter; globalThis.hand ??= global.stage.context.get_backend().get_default_seat()
        .create_virtual_device(C.InputDeviceType.KEYBOARD_DEVICE); const all = {json.dumps(names)}.map(name => C['KEY_' + name]);
        all.forEach(key => hand.notify_keyval(0, key, 1)); all.toReversed().forEach(key => hand.notify_keyval(0, key, 0)); 1""")
    time.sleep(0.3)


def begin(*command: str) -> None:
    """An app of its own."""
    subprocess.run(["systemd-run", "--user", "--quiet", *command], check=False)


def main() -> int:
    """All of it, and the windows closed at the end."""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    threading.Thread(target=GLib.MainLoop().run, daemon=True).start()
    came = threading.Event()
    Gio.bus_own_name_on_connection(bus, "os.kinobu.Voice", Gio.BusNameOwnerFlags.NONE, lambda *_: came.set(), None)
    ok("Willow's name is free", came.wait(5), "another Willow is open: close it first")
    pressed = []
    door = shell.Door(bus, lambda: pressed.append("Escape"), lambda: pressed.append("Delete"))
    ok("the door is there", soon(lambda: door.here))
    TEXT.write_text(WHOLE)

    def window(words: str) -> dict:
        """One, by its app or its title."""
        return next((one for one in door.windows()["windows"] if words in one["app"] + one["title"]), {})

    def front(words: str) -> dict:
        """The same, in front."""
        soon(lambda: window(words), 15)
        door.act(window(words)["id"], "front")
        soon(lambda: window(words)["front"])
        return window(words)

    def content() -> str:
        """What the text editor has, as a person would copy it."""
        keys("Control_L", "a")
        return door.selected()

    begin("gnome-text-editor", str(TEXT))
    begin("ptyxis", "--new-window")
    soon(lambda: window("Ptyxis") and window(TEXT.name), 20)
    editor, terminal = window(TEXT.name), window("Ptyxis")
    ok("the windows, and which one is a terminal", editor and not editor["terminal"] and terminal["terminal"], door.windows())

    # --- windows
    number, was = editor["id"], front(TEXT.name)

    def there() -> dict:
        """How it is now."""
        return next(one for one in door.windows()["windows"] if one["id"] == number)

    def back(what: str) -> None:
        """Put as it was."""
        door.put(was)
        ok(f"{what}, put back", soon(lambda: all(there()[key] == was[key] for key in ("place", "workspace", "minimized", "maximized"))), (was, there()))

    area = [int(n) for n in js("const a = Main.layoutManager.getWorkAreaForMonitor(0); `${a.x} ${a.y} ${a.width} ${a.height}`").split("'")[1].strip('"').split()]
    half = area[2] // 2
    for what, place in (("left", [area[0], area[1], half, area[3]]), ("right", [area[0] + half, area[1], area[2] - half, area[3]])):
        ok(what, door.act(number, what) and soon(lambda place=place: there()["place"] == place), (place, there()))
        back(what)
    ok("maximize", door.act(number, "maximize") and soon(lambda: there()["maximized"]), there())
    ok("left, from maximized", door.act(number, "left") and soon(lambda: there()["place"] == [area[0], area[1], half, area[3]]), there())
    back("maximize")
    ok("minimize", door.act(number, "minimize") and soon(lambda: there()["minimized"] and not there()["front"]), there())
    back("minimize")
    ok("next_workspace", door.act(number, "next_workspace") and soon(lambda: there()["workspace"] == was["workspace"] + 1), there())
    ok("previous_workspace", door.act(number, "previous_workspace") and soon(lambda: there()["workspace"] == was["workspace"]), there())
    ok("no workspace before the first", was["workspace"] == 0 and not door.act(number, "previous_workspace"), there())
    ok("no other screen, no such order, no such window",
       not (door.act(number, "other_screen") or door.act(number, "dance") or door.act(1, "front") or door.put({**was, "id": 1})))

    # --- text
    front(TEXT.name)
    ok("what is selected", content() == WHOLE, door.selected())
    ok("written in its place", door.type(number, "Hola, ñandú 😀\ny adiós") and soon(lambda: TEXT and content() == "Hola, ñandú 😀\ny adiós"), door.selected())
    ok("no key but the undo", not any(door.press(number, key) for key in ("enter", "paste", "next-tab")))
    ok("one undo", door.press(number, "undo") and (time.sleep(0.3) or content() == WHOLE), door.selected())
    door.copy("de la persona")
    ok("a long one", door.type(number, LONG) and (time.sleep(0.5) or content() == LONG), (len(door.selected()), len(LONG)))
    ok("the clipboard of before is back", door.clipboard() == "de la persona", door.clipboard()[:40])
    ok("one undo of the long one", door.press(number, "undo") and (time.sleep(0.5) or content() == WHOLE), door.selected()[:40])
    door.type(number, "uno")
    js("imports.gi.St.Clipboard.get_default().set_text(1, 'copiado mientras'); 1")
    ok("what is copied meanwhile stays", door.clipboard() == "copiado mientras", door.clipboard())
    soon(lambda: content() != WHOLE, 2)
    door.press(number, "undo")
    js("Main.overview.show(); 1")
    soon(lambda: "true" in js("Main.overview.visible && !Main.overview.animationInProgress").split(",")[1])
    ok("nothing with GNOME itself in front", not door.type(number, "NO") and not door.press(number, "undo"))
    js("Main.overview.hide(); 1")
    soon(lambda: "false" in js("Main.overview.visible").split(",")[1])
    time.sleep(0.5)
    front("Ptyxis")
    ok("nothing written nor pressed in one that is not in front", not door.type(number, "NO") and not door.press(number, "undo"))
    front(TEXT.name)
    ok("and it is as it was", content() == WHOLE, door.selected())
    begin("nautilus", "--new-window", "/tmp")
    files = front("Nautilus")
    ok("nothing in front takes text: said", not door.type(files["id"], "x"), files)
    front(TEXT.name)

    # --- Esc and Delete, each one apart
    front(TEXT.name)
    keys("Control_L", "Home")
    before = content()
    for name, take in (("Escape", door.esc), ("Delete", door.erase)):
        take(True)
        door.windows()                         # answered after that
        keys("Control_L", "Home")
        keys("Escape")
        keys("Delete")
        ok(f"{name} is Willow's, and only that one", soon(lambda name=name: pressed == [name], 2), pressed)
        ok(f"and the app {'gets the other' if name == 'Escape' else 'gets nothing'}", (content() == before) == (name == "Delete"), content())
        take(False)
        door.windows()
        pressed.clear()
        keys("Control_L", "z")
    keys("Control_L", "Home")
    keys("Delete")
    ok("given back", not pressed and content() == before[1:], (pressed, content()))
    keys("Control_L", "z")

    # --- the clipboard
    door.copy("de antes ñ")
    kept = door.keep()
    door.copy("de ahora")
    ok("copied", door.clipboard() == "de ahora", door.clipboard())
    ok("text given back", door.give(kept) and door.clipboard() == "de antes ñ", door.clipboard())
    ok("only once", not door.give(kept))
    js("const St = imports.gi.St, GLib = imports.gi.GLib; const [, b] = GLib.file_get_contents('/usr/share/icons/hicolor/48x48/apps/google-chrome.png');"
       "St.Clipboard.get_default().set_content(1, 'image/png', new GLib.Bytes(b)); 1")
    kept = door.keep()
    door.copy("x")
    ok("a picture given back", door.give(kept) and "image/png" in js("imports.gi.St.Clipboard.get_default().get_mimetypes(1).join(' ')"))
    ok("and it is not text", door.clipboard() == "", door.clipboard())

    # --- who is let in
    other = subprocess.run(["gdbus", "call", "--session", "--dest", shell.NAME, "--object-path", shell.PATH, "--method", f"{shell.NAME}.Selected"],
                           capture_output=True, text=True, check=False)
    ok("another program is refused", "AccessDenied" in other.stderr, other)
    js("Main.screenShield.lock(true)")
    ok("not there when it is locked", soon(lambda: not door.here))
    with contextlib.suppress(shell.NoDoor):
        ok("and it says so", False, door.windows())
    # Not while it is still being locked: it would stay so
    ok("there again", soon(lambda: door.here or (js("Main.screenShield.deactivate(true)"), time.sleep(1)) and door.here, 15) and
       soon(lambda: window(TEXT.name)))
    for one in door.windows()["windows"]:
        if one["id"] in (number, files["id"], terminal["id"]):
            ok(f"closed: {one['name']}", door.act(one["id"], "close") and soon(lambda one=one: not any(
                other["id"] == one["id"] for other in door.windows()["windows"])), door.windows())
    print("All of it passed" if not failed else f"{failed} failed")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
