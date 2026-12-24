"""Willow's tools for the windows and the text (willow/windows.py), in the test VM, as the model calls them and with a "yes"
to every card: what they do to real apps, and what their undo leaves. Usage: willow.sh windows (see it)"""

import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import willow_door  # noqa: E402
from gi.repository import Gio, GLib  # noqa: E402
from willow_door import TEXT, begin, js, keys, ok, soon  # noqa: E402

from kinobu.willow import shell, tools, windows  # noqa: E402
from kinobu.willow.desk import Desk  # noqa: E402

BEFORE, AFTER = "hola k tal, no voy mañana", "Buenos días:\nMañana no podré ir. 😀"


def main() -> int:
    """All of it, and its windows closed at the end."""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    threading.Thread(target=GLib.MainLoop().run, daemon=True).start()
    Gio.bus_own_name_on_connection(bus, "os.kinobu.Voice", Gio.BusNameOwnerFlags.NONE, None, None)
    door = shell.Door(bus, lambda: None, lambda: None)
    while_asked = [lambda: None]               # what the person does with the card in front

    def card(_plan: tools.Plan, _cancelled: threading.Event) -> str:
        """Yes, always."""
        while_asked[0]()
        return "yes"
    desk = Desk(card, (*windows.TOOLS, *tools.TOOLS))
    desk.door = door

    def call(tool: str, /, **inputs: str) -> str:
        """What the model would be told."""
        return desk.answer(tool, inputs, threading.Event()).text

    def window(words: str) -> dict:
        """One, by its app or its title."""
        return next((one for one in door.windows()["windows"] if words in one["app"] + one["title"]), {})

    def front(words: str) -> bool:
        """The same, in front, as a person would bring it."""
        door.act(window(words)["id"], "front")
        return soon(lambda: window(words).get("front"))

    def content() -> str:
        """All that the text editor has, selected."""
        front(TEXT.name)
        keys("Control_L", "a")
        return door.selected()

    ok("the door is there", soon(lambda: door.here))
    TEXT.write_text(BEFORE)
    begin("gnome-text-editor", str(TEXT))
    begin("ptyxis", "--new-window")
    ok("both are open", soon(lambda: window("Ptyxis") and window(TEXT.name), 20))
    front(TEXT.name)
    ok("windows", "Workspace 1 of" in call("windows") and TEXT.name in call("windows"), call("windows"))

    # --- two windows with one order (AC16)
    def places() -> list:
        """Where both are."""
        return [(one["place"], one["maximized"]) for one in (window(TEXT.name), window("Ptyxis"))]

    def at_rest() -> bool:
        """Nothing moves: a window that nearly fills the screen is maximized by GNOME a moment after it opens."""
        now = places()
        time.sleep(0.5)
        return places() == now
    soon(at_rest)
    was = places()
    desk.sentence = "The editor on the left and the terminal on the right"
    said = call("window", window=TEXT.name, do="left"), call("window", window="terminal", do="right")
    ok("one on the left, the other on the right", soon(lambda: places()[0][0][0] < places()[1][0][0] and places()[0][0][2] == places()[1][0][2]), (said, places()))
    said = call("undo")
    ok("one undo for both", soon(lambda: places() == was), (said, was, places()))

    # --- text (AC17)
    ok("what is written is selected", content() == BEFORE, door.selected())
    door.copy("de la persona")
    ok("selected", BEFORE in call("selected"))
    while_asked[0] = lambda: front("Ptyxis")   # they go to another window with the card in front
    said = call("write", text=AFTER)
    while_asked[0] = lambda: None
    ok("written where it was read", "is written" in said and soon(lambda: content() == AFTER), (said, door.selected()))
    ok("the clipboard of before", soon(lambda: door.clipboard() == "de la persona"), door.clipboard())
    said = call("undo")
    ok("one undo", "Ctrl+Z was pressed" in said and soon(lambda: content() == BEFORE), (said, door.selected()))

    content()
    call("selected")
    call("write", text=AFTER)
    time.sleep(1.5)
    front("Ptyxis")
    front(TEXT.name)
    said = call("undo")
    ok("another window in front since: to the clipboard", "NOT taken out" in said and door.clipboard() == BEFORE and content() == AFTER, (said, door.clipboard()))

    call("selected")
    while_asked[0] = lambda: keys("Control_L", "Home") or keys("Shift_L", "End")
    said = call("write", text="otra")
    while_asked[0] = lambda: None
    ok("another text selected: to the clipboard", "NOT written" in said and door.clipboard() == "otra" and content() == AFTER, said)
    call("undo")
    ok("and back", door.clipboard() == BEFORE, door.clipboard())

    front(TEXT.name)
    keys("Control_L", "End")
    said = call("write", text=" Un saludo.", where="cursor")
    ok("where the cursor is", "is written" in said and soon(lambda: content() == AFTER + " Un saludo."), (said, door.selected()))

    content()
    call("selected")
    call("write", text="De Willow.")
    time.sleep(0.5)
    keys("x")
    said = call("undo")
    ok("typed after it: no Ctrl+Z", "NOT taken out" in said and content() == "De Willow.x", (said, door.selected()))
    door.copy(AFTER)
    keys("Control_L", "v")

    front("Ptyxis")
    said = call("write", text="echo no", where="cursor")
    ok("never in a terminal", "does not write in a terminal" in said, said)

    # --- closing
    content()
    call("selected")
    said = call("window_close", window=TEXT.name)
    ok("one that is not saved asks, and it is told", "still open" in said, said)
    keys("Escape")
    door.act(window(TEXT.name)["id"], "front")
    keys("Control_L", "s")
    soon(lambda: TEXT.read_text().startswith(AFTER))
    said = call("window_close", window=TEXT.name)
    ok("closed", "is closed" in said and not window(TEXT.name), said)
    said = call("write", text="tarde")
    ok("the window is gone: to the clipboard", "NOT written" in said and door.clipboard() == "tarde", said)
    ok("the terminal closed", "is closed" in call("window_close", window="terminal"))
    js("Main.screenShield.lock(true)")
    soon(lambda: not door.here)
    ok("locked: it says that it cannot (AC2)", all("cannot be reached" in call(*one[:1], **one[1]) for one in (
        ("windows", {}), ("selected", {}), ("copy", {"text": "x"}), ("window", {"window": "front", "do": "left"}))))
    soon(lambda: door.here or (js("Main.screenShield.deactivate(true)"), time.sleep(1)) and door.here, 15)
    print("All of it passed" if not willow_door.failed else f"{willow_door.failed} failed")
    return bool(willow_door.failed)


if __name__ == "__main__":
    sys.exit(main())
