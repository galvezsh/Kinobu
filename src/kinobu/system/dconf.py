"""GNOME settings through dconf paths (the same values gsettings shows), and GVariant helpers."""

import re

from kinobu.system.ledger import Ledger, merge
from kinobu.system.proc import Proc

# Lists Kinobu shares with the user: only the items it adds and takes out are written down
SHARED = ("/org/gnome/shell/enabled-extensions", "/org/gnome/shell/disabled-extensions",
          "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings",
          "/org/gnome/desktop/app-folders/folder-children")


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

    def read(self, key: str) -> str:
        """A key's value as dconf prints it, "" when unset."""
        return self.proc.out(["dconf", "read", key]).strip()

    def theirs(self, key: str) -> bool:
        """True when Kinobu set this key in an earlier run and the user changed it afterwards."""
        item, value = self.ledger.find("setting", key), self.read(key)
        return bool(item and value and item.data.get("now") and item.data["now"] != value)

    def write(self, key: str, value: str) -> bool:
        """Set a key when its value differs; True when it changed."""
        before = self.read(key)
        if before == value:
            return False
        self._set(key, value)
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
        self._unset(path)
        for item in self.ledger.items("setting"):
            if item.name == path or (path.endswith("/") and item.name.startswith(path)):
                self.ledger.drop(item)

    def dump(self, folder: str) -> str:
        """A folder's keys in keyfile form."""
        return self.proc.out(["dconf", "dump", folder])

    def load(self, folder: str, text: str) -> None:
        """Load keyfile text into a folder, key by key."""
        for key, value in ini_values(text).items():
            self.write(folder.rstrip("/") + key, value)

    def available(self) -> bool:
        """True when a session bus is there (dconf writes would fail without it)."""
        import os
        return bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS"))
