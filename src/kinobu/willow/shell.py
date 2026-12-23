"""What Willow asks of GNOME and hears from it. The door of Kinobu's extension (files/extension/shell@kinobu.os/door.js) is
what only GNOME can do for Willow: it is not there without the extension, nor with the screen locked."""

import json
from collections.abc import Callable
from contextlib import suppress

from gi.repository import Gio, GLib

NAME, PATH = "os.kinobu.Shell", "/os/kinobu/Shell"
GNOME = "org.gnome.Shell"                      # who is asked and heard: the same one, but the door's name is free with the screen locked, and this never is
WAIT, SOON = 8000, 500                         # ms for an answer: more than all that the door itself may wait for (hands.js), or it would do it later
SECRET = f"{NAME}.Secret"                      # what it answers when what was copied is a password
KEYS = {"Esc": "Escaped", "Erase": "Erased"}   # what asks for a key, Esc or Delete, and what says that it was pressed


class NoDoor(Exception):
    """GNOME cannot be asked: without Kinobu's extension, with the screen locked, or it did not answer."""


class Secret(NoDoor):
    """What the person copied comes from their password manager: it is not given."""


class Door:
    """The calls to it. What is asked while it is not there is asked again when it comes."""

    def __init__(self, bus: Gio.DBusConnection, escaped: Callable[[], object], erased: Callable[[], object]):
        """`escaped`, `erased`: somebody pressed Esc, or Delete, while it was Willow's."""
        self.bus, self.here, self.wants = bus, False, set()
        self.heard = [self.hear(key, told) for key, told in zip(KEYS, (escaped, erased), strict=True)]
        self.watch = Gio.bus_watch_name_on_connection(bus, NAME, Gio.BusNameWatcherFlags.NONE,
                                                      lambda *_: self.came(), lambda *_: self.went())

    def hear(self, key: str, pressed: Callable[[], object]) -> int:
        """Of one of the keys. One that was on its way when it was given back is of nobody."""
        return self.bus.signal_subscribe(GNOME, NAME, KEYS[key], PATH, None, Gio.DBusSignalFlags.NONE,
                                         lambda *_: key in self.wants and pressed())

    def came(self) -> None:
        """The extension is there, or there again after an unlock: it knows nothing of before."""
        self.here = True
        for key in KEYS:
            if key in self.wants:
                self.call(key, True)

    def went(self) -> None:
        """Locked, or turned off: it gave everything back by itself."""
        self.here = False

    def esc(self, take: bool) -> None:
        """Esc is Willow's, whatever window is in front; or of the window in front again."""
        self.take("Esc", take)

    def erase(self, take: bool) -> None:
        """The same with Delete."""
        self.take("Erase", take)

    def take(self, key: str, on: bool) -> None:
        """Asked only when it changes. Until the next login the extension may be that of the version before, which does not
        know of Delete: then it is of the window in front, and nothing else changes."""
        if on != (key in self.wants):
            self.wants ^= {key}
            self.call(key, on)

    def call(self, method: str, on: bool) -> None:
        """Asked without waiting: in their order, and nothing here depends on the answer."""
        if self.here:
            self.bus.call(GNOME, PATH, NAME, method, GLib.Variant("(b)", (on,)), None, Gio.DBusCallFlags.NO_AUTO_START,
                          -1, None, None)

    # --- the windows and the text of the person: asked and waited for, also from another thread. `NoDoor` if it cannot be
    def ask(self, method: str, kind: str = "", *args: object) -> object:
        """What GNOME answers to it. `kind`: what it is given, as D-Bus calls it."""
        if not self.here:
            raise NoDoor(method)
        try:
            got = self.bus.call_sync(GNOME, PATH, NAME, method, GLib.Variant(f"({kind})", args) if kind else None, None,
                                     Gio.DBusCallFlags.NO_AUTO_START, WAIT, None).unpack()
        except GLib.Error as why:
            raise (Secret if Gio.DBusError.get_remote_error(why) == SECRET else NoDoor)(method) from why
        return got[0] if got else None

    def windows(self) -> dict:
        """The windows there are, the one that was in front last first, how many workspaces and screens, which
        workspace is seen, and how many times another window came in front (`turn`) (files/extension/shell@kinobu.os/hands.js)."""
        return json.loads(self.ask("Windows"))

    def act(self, window: int, what: str) -> bool:
        """front, left, right, maximize, minimize, next_workspace, previous_workspace, other_screen, close. False: it is
        not there, or cannot do that."""
        return self.ask("Act", "us", window, what)

    def put(self, was: dict) -> bool:
        """A window as it was, as `windows` told it."""
        return self.ask("Put", "us", was["id"], json.dumps(was))

    def selected(self) -> str:
        """The text that was selected last, in whatever app."""
        return self.ask("Selected")

    def clipboard(self) -> str:
        """The text that was copied last; "" if it is something else."""
        return self.ask("Clipboard")

    def keep(self) -> int:
        """Keeps what is in the clipboard, whatever it is: the number to give it back with."""
        return self.ask("Keep")

    def give(self, kept: int) -> bool:
        """The clipboard of before. False: it is not kept any more."""
        return self.ask("Give", "u", kept)

    def copy(self, text: str) -> None:
        """Text to the clipboard."""
        self.ask("Copy", "s", text)

    def type(self, window: int, text: str) -> bool:
        """Text where its cursor is, in the place of what is selected. False, and nothing is done, if it is not the window
        in front, or nothing in it takes text."""
        return self.ask("Type", "us", window, text)

    def press(self, window: int, key: str) -> bool:
        """undo, and nothing else, only in the window in front."""
        return self.ask("Press", "us", window, key)

    def close(self) -> None:
        """Nothing more is asked."""
        self.esc(False)
        self.erase(False)
        Gio.bus_unwatch_name(self.watch)
        for heard in self.heard:
            self.bus.signal_unsubscribe(heard)


class Presence:
    """Whether somebody can be there: not with the screen locked or off, nor with the computer going to sleep."""

    SAVER, SAVES, LOGIN = "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.freedesktop.login1"

    def __init__(self, bus: Gio.DBusConnection, changed: Callable[[bool], object]):
        """`changed` gets True when nobody can be there, and False when they are back."""
        self.changed, self.away = changed, {"locked": False, "asleep": False}
        self.heard = [(bus, self.hear(bus, self.SAVER, self.SAVER, self.SAVES, "ActiveChanged", "locked"))]
        with suppress(GLib.Error):             # only the changes are told, and it may be locked since before
            self.tell("locked", bus.call_sync(self.SAVER, self.SAVES, self.SAVER, "GetActive", None, None, Gio.DBusCallFlags.NO_AUTO_START, SOON, None).unpack()[0])
        try:
            system = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        except GLib.Error:                     # it is locked before it sleeps anyway
            return
        self.heard.append((system, self.hear(system, self.LOGIN, f"{self.LOGIN}.Manager", "/org/freedesktop/login1",
                                             "PrepareForSleep", "asleep")))

    def hear(self, bus: Gio.DBusConnection, name: str, interface: str, path: str, signal: str, why: str) -> int:
        """One of the two signals: true when it begins and false when it ends."""
        return bus.signal_subscribe(name, interface, signal, path, None, Gio.DBusSignalFlags.NONE,
                                    lambda *got: self.tell(why, got[5].unpack()[0]))

    def tell(self, why: str, on: bool) -> None:
        """One of the two begins or ends; told only when it changes something."""
        before = any(self.away.values())
        self.away[why] = on
        if any(self.away.values()) != before:
            self.changed(not before)

    def close(self) -> None:
        """Nothing more is heard."""
        for bus, number in self.heard:
            bus.signal_unsubscribe(number)
