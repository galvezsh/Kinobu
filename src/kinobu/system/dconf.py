"""GNOME settings through dconf paths (the same values gsettings shows), and GVariant helpers."""

import ast
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kinobu.errors import E_COMMAND, KinobuError
from kinobu.paths import PYTHON
from kinobu.system.ledger import Ledger, merge
from kinobu.system.proc import NOT_FOUND, Proc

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


def parsed(text: str) -> object:
    """What a GVariant's text says, None when it is not a text or a list of them (GLib writes them as Python does)."""
    try:
        return ast.literal_eval(text.removeprefix("@as "))
    except (ValueError, SyntaxError):
        return None


def from_gvariant(text: str) -> list[str]:
    """Items of a GVariant string array: "['a', 'b']" -> ["a", "b"]."""
    items = parsed(text)
    return [item for item in items if isinstance(item, str)] if isinstance(items, list) else []


def to_gvariant(items: list[str]) -> str:
    """A GVariant string array from items: ["a", "b"] -> "['a', 'b']". An empty one says of what it is, as dconf prints it: with "[]" alone
    a write fails."""
    return "[" + ", ".join(map(gv_string, items)) + "]" if items else "@as []"


def gv_string(text: str) -> str:
    """A GVariant string as GLib writes it: between double quotes when there is a single one in it."""
    quote = '"' if "'" in text else "'"
    return quote + "".join(f"\\{c}" if c in (quote, "\\") else c if c.isprintable() else f"\\U{ord(c):08x}" for c in text) + quote


def gv_text(value: str) -> str:
    """The text of a GVariant string, "" when it is not one."""
    text = parsed(value)
    return text if isinstance(text, str) else ""


def ini_values(text: str) -> dict[str, str]:
    """dconf keys and values of a keyfile."""
    values, group = {}, ""
    for line in text.split("\n"):                              # a value may have in it other signs that end a line for Python
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1].strip("/")
        elif "=" in line and not line.startswith("#") and group:
            key, _, value = line.partition("=")
            values[f"/{group}/{key.strip()}"] = value.strip()
    return values


def database() -> Path:
    """The file with the person's settings, where nobody has told dconf another place."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "dconf" / "user"


def profiles() -> list[str]:
    """Where dconf would be told of another place, or of more than one: a computer that a company or a school manages (dconf(7))."""
    data = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [f"/run/dconf/user/{os.getuid()}", "/etc/dconf/profile/user", *(f"{folder}/dconf/profile/user" for folder in data.split(":") if folder.startswith("/"))]


class Dconf:
    """Reads and writes the user's dconf database (needs the session bus)."""

    def __init__(self, proc: Proc, ledger: Ledger) -> None:
        """The command runner and the list where changes are written down."""
        self.proc = proc
        self.ledger = ledger
        self.waiting: dict[str, str | None] | None = None        # what together() will write: None in it is a reset
        self.before: dict[str, str] = {}                         # what the keys that it writes were
        self.values: dict[str, str] = {}                         # what there was in the database…
        self.seen: tuple = ()                                    # …when its file was this one

    def read(self, key: str) -> str:
        """A key's value as dconf prints it, "" when unset."""
        for path, value in (self.waiting or {}).items():
            if path == key or (path.endswith("/") and key.startswith(path) and key not in self.waiting):
                return value or ""
        return self._read(key)

    def _read(self, key: str) -> str:
        """What is in the database: all of it is asked for at once, and again only when somebody has written in it (a new file takes
        its place each time). One by one, a run waits for it two hundred times. Without the program there is nothing to say, which the
        check of the computer has to be able to tell."""
        files = self.ledger.files
        now = () if "DCONF_PROFILE" in os.environ or any(map(files.exists, profiles())) else files.stamp(database())
        if not now:
            return self.proc.out(["dconf", "read", key]).strip()
        if now != self.seen:
            said = self.proc.run(["dconf", "dump", "/"], capture=True, live=False, check=False)
            if said.code == NOT_FOUND:
                return ""
            if not said.ok:
                raise KinobuError(E_COMMAND, "GNOME's settings cannot be read", "the log says why")
            self.values, self.seen = ini_values(said.out), now
        return self.values.get(key, "")

    @contextmanager
    def together(self) -> Iterator[None]:
        """What is written and reset in here reaches GNOME as one change, at the end: dozens, one after the other, can
        stop GNOME Shell for ever (specs/facts.md). It is written down then; until then a value is read as it was given."""
        if self.waiting is not None:
            yield                                # inside another one, which writes it all
            return
        self.waiting, self.before = {}, {}
        try:
            yield
        finally:
            changes, self.waiting = self.waiting, None
            if changes:
                self._change(changes)
            for path in [path for path, value in changes.items() if value is None]:
                self._forget(path)
            for key, before in self.before.items():
                self._note(key, before)

    def _change(self, changes: dict[str, str | None]) -> None:
        """All of them as one; one by one where that cannot be."""
        text = ", ".join(f"{gv_string(path)}: " + ("nothing" if value is None else f"<{value}>") for path, value in changes.items())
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
            if value is None:
                self.before.pop(old, None)
        self.waiting[path] = value

    def theirs(self, key: str, emptied: bool = False) -> bool:
        """True when Kinobu set this key in an earlier run and the user changed it afterwards; emptied: also when they put it
        back to GNOME's own, or deleted it."""
        item, value = self.ledger.find("setting", key), self.read(key)
        return bool(item and (value or emptied) and item.data.get("now") and item.data["now"] != value)

    def undone(self, key: str, entry: str) -> bool:
        """True when Kinobu put this in a list shared with the user in an earlier run, and they took it out."""
        item = self.ledger.find("setting", key)
        return item is not None and entry in item.data.get("added", []) and entry not in from_gvariant(self.read(key))

    def write(self, key: str, value: str) -> bool:
        """Set a key when its value differs; True when it changed."""
        before = self.read(key)
        if before == value:
            return False
        self._put(key, value)
        if self.waiting is None:
            self._note(key, before)
        elif not self.ledger.silent:
            self.before.setdefault(key, before)
        return True

    def write_all(self, values: dict[str, str]) -> None:
        """Set these keys as one change (together)."""
        with self.together():
            for key, value in values.items():
                self.write(key, value)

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
        if self.waiting is None:
            self._forget(path)

    def _forget(self, path: str) -> None:
        """What was reset leaves the list."""
        for item in self.ledger.items("setting"):
            if item.name == path or (path.endswith("/") and item.name.startswith(path)):
                self.ledger.drop(item)

    def dump(self, folder: str, must: bool = False) -> str:
        """A folder's keys in keyfile form; "" when dconf fails, which is an error only when it must not."""
        return self.proc.run(["dconf", "dump", folder], capture=True, live=False, check=must).out

    def available(self) -> bool:
        """True when a session bus is there (dconf writes would fail without it)."""
        return bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS"))
