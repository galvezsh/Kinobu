"""GNOME settings through dconf paths (the same values gsettings shows), and GVariant helpers."""

import re
from collections.abc import Iterator
from contextlib import contextmanager

from kinobu.paths import PYTHON
from kinobu.system.ledger import Ledger, merge
from kinobu.system.proc import Proc

# Lists Kinobu shares with the user: only the items it adds and takes out are written down
SHARED = ("/org/gnome/shell/enabled-extensions", "/org/gnome/shell/disabled-extensions",
          "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings",
          "/org/gnome/desktop/app-folders/folder-children")

# Many changes as one, which the dconf command cannot do with the keys that are reset: what GLib's dconf does, with the
# changes as a GVariant's text in its input
CHANGE = """
import sys
from gi.repository import Gio, GLib
changes = GLib.Variant.parse(GLib.VariantType("a{smv}"), sys.stdin.read(), None, None)
Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
    "ca.desrt.dconf", "/ca/desrt/dconf/Writer/user", "ca.desrt.dconf.Writer", "Change",
    GLib.Variant("(ay)", (changes.get_data_as_bytes().get_data(),)), None, Gio.DBusCallFlags.NONE, 10000, None)
"""


def from_gvariant(text: str) -> list[str]:
    """Items of a GVariant string array: "['a', 'b']" -> ["a", "b"]."""
    return re.findall(r"'([^']*)'", text or "")


def to_gvariant(items: list[str]) -> str:
    """A GVariant string array from items: ["a", "b"] -> "['a', 'b']"."""
    return "[" + ", ".join(f"'{item}'" for item in items) + "]"


def gv_string(text: str) -> str:
    """A GVariant string literal."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def ini_values(text: str) -> dict[str, str]:
    """dconf keys and values of a keyfile."""
    values, group = {}, ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1].strip("/")
        elif "=" in line and not line.startswith("#") and group:
            key, _, value = line.partition("=")
            values[f"/{group}/{key.strip()}"] = value.strip()
    return values


class Dconf:
    """Reads and writes the user's dconf database (needs the session bus)."""

    def __init__(self, proc: Proc, ledger: Ledger) -> None:
        """The command runner and the list where changes are written down."""
        self.proc = proc
        self.ledger = ledger
        self.waiting: dict[str, str | None] | None = None        # what together() will write: None in it is a reset

    def read(self, key: str) -> str:
        """A key's value as dconf prints it, "" when unset."""
        for path, value in (self.waiting or {}).items():
            if path == key or (path.endswith("/") and key.startswith(path) and key not in self.waiting):
                return value or ""
        return self._read(key)

    def _read(self, key: str) -> str:
        """What is in the database."""
        return self.proc.out(["dconf", "read", key]).strip()

    @contextmanager
    def together(self) -> Iterator[None]:
        """What is written and reset in here reaches GNOME as one change, at the end: dozens, one after the other, can
        stop GNOME Shell for ever (specs/facts.md). For what is not written down: a value is read as it was given."""
        self.waiting = {}
        try:
            yield
        finally:
            changes, self.waiting = self.waiting, None
            if changes:
                self._change(changes)

    def _change(self, changes: dict[str, str | None]) -> None:
        """All of them as one; one by one where that cannot be."""
        text = ", ".join(f"'{path}': " + ("nothing" if value is None else f"<{value}>") for path, value in changes.items())
        if not self.proc.run([PYTHON, "-I", "-c", CHANGE], input="{" + text + "}", live=False, check=False).ok:
            for path, value in changes.items():
                self._unset(path) if value is None else self._set(path, value)

    def _put(self, path: str, value: str | None) -> None:
        """Write a key, or reset it or a whole folder; inside together(), it waits."""
        if self.waiting is None:
            self._unset(path) if value is None else self._set(path, value)
            return
        for old in [key for key in self.waiting if key == path or (path.endswith("/") and key.startswith(path))]:
            del self.waiting[old]
        self.waiting[path] = value

    def theirs(self, key: str) -> bool:
        """True when Kinobu set this key in an earlier run and the user changed it afterwards."""
        item, value = self.ledger.find("setting", key), self.read(key)
        return bool(item and value and item.data.get("now") and item.data["now"] != value)

    def write(self, key: str, value: str) -> bool:
        """Set a key when its value differs; True when it changed."""
        before = self.read(key)
        if before == value:
            return False
        self._put(key, value)
        self._note(key, before)
        return True

    def _set(self, key: str, value: str) -> None:
        """Write a key."""
        self.proc.run(["dconf", "write", key, value], live=False)

    def _unset(self, path: str) -> None:
        """Reset a key, or a whole folder when path ends with /."""
        argv = ["dconf", "reset", "-f", path] if path.endswith("/") else ["dconf", "reset", path]
        self.proc.run(argv, live=False, check=False)

    def _note(self, key: str, before: str) -> None:
        """Write a change down, with the value as dconf prints it (it may not be the text written)."""
        after = self.read(key)
        if key not in SHARED:
            self.ledger.record("setting", key, user=True, was=before or None, now=after or None)
            return
        item = self.ledger.record("setting", key, user=True, unset=not before)
        if item is not None:
            merge(item.data, from_gvariant(before), from_gvariant(after))
            if not item.data["added"] and not item.data["taken"]:
                self.ledger.drop(item)

    def reset(self, path: str) -> None:
        """Remove a key, or a whole folder when path ends with /."""
        self._put(path, None)
        for item in self.ledger.items("setting"):
            if item.name == path or (path.endswith("/") and item.name.startswith(path)):
                self.ledger.drop(item)

    def dump(self, folder: str, must: bool = False) -> str:
        """A folder's keys in keyfile form; "" when dconf fails, which is an error only when it must not."""
        return self.proc.run(["dconf", "dump", folder], capture=True, live=False, check=must).out

    def load(self, folder: str, text: str) -> None:
        """Load keyfile text into a folder, key by key."""
        for key, value in ini_values(text).items():
            self.write(folder.rstrip("/") + key, value)

    def available(self) -> bool:
        """True when a session bus is there (dconf writes would fail without it)."""
        import os
        return bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS"))
