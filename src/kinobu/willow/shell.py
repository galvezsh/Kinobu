"""The door of Kinobu's GNOME extension (files/extension/shell@kinobu.os/door.js): what only GNOME can do for Willow.
It is not there without the extension, nor with the screen locked."""

from collections.abc import Callable

from gi.repository import Gio, GLib

NAME, PATH = "os.kinobu.Shell", "/os/kinobu/Shell"


class Door:
    """The calls to it. What is asked while it is not there is asked again when it comes."""

    def __init__(self, bus: Gio.DBusConnection, escaped: Callable[[], object]):
        """`escaped`: somebody pressed Esc while it was Willow's."""
        self.bus, self.here, self.wants_esc = bus, False, False
        self.heard = bus.signal_subscribe(NAME, NAME, "Escaped", PATH, None, Gio.DBusSignalFlags.NONE,
                                          lambda *_: self.wants_esc and escaped())
        self.watch = Gio.bus_watch_name_on_connection(bus, NAME, Gio.BusNameWatcherFlags.NONE,
                                                      lambda *_: self.came(), lambda *_: self.went())

    def came(self) -> None:
        """The extension is there, or there again after an unlock: it knows nothing of before."""
        self.here = True
        if self.wants_esc:
            self.call("Esc", True)

    def went(self) -> None:
        """Locked, or turned off: it gave everything back by itself."""
        self.here = False

    def esc(self, take: bool) -> None:
        """Esc is Willow's, whatever window is in front; or of the window in front again."""
        if take != self.wants_esc:
            self.wants_esc = take
            self.call("Esc", take)

    def focus(self, capsule: bool) -> None:
        """The keyboard to the capsule, or back to the window that had it."""
        self.call("Focus", capsule)

    def call(self, method: str, on: bool) -> None:
        """Asked without waiting: in their order, and nothing here depends on the answer."""
        if self.here:
            self.bus.call(NAME, PATH, NAME, method, GLib.Variant("(b)", (on,)), None, Gio.DBusCallFlags.NO_AUTO_START,
                          -1, None, None)

    def close(self) -> None:
        """Nothing more is asked."""
        self.esc(False)
        Gio.bus_unwatch_name(self.watch)
        self.bus.signal_unsubscribe(self.heard)
