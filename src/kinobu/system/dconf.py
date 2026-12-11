"""GNOME settings through dconf paths (the same values gsettings shows), and GVariant helpers."""

import re

from kinobu.system.proc import Proc


def from_gvariant(text: str) -> list[str]:
    """Items of a GVariant string array: "['a', 'b']" -> ["a", "b"]."""
    return re.findall(r"'([^']*)'", text or "")


def to_gvariant(items: list[str]) -> str:
    """A GVariant string array from items: ["a", "b"] -> "['a', 'b']"."""
    return "[" + ", ".join(f"'{item}'" for item in items) + "]"


def gv_string(text: str) -> str:
    """A GVariant string literal."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


class Dconf:
    """Reads and writes the user's dconf database (needs the session bus)."""

    def __init__(self, proc: Proc) -> None:
        """The command runner."""
        self.proc = proc

    def read(self, key: str) -> str:
        """A key's value as dconf prints it, "" when unset."""
        return self.proc.out(["dconf", "read", key]).strip()

    def write(self, key: str, value: str) -> bool:
        """Set a key when its value differs; True when it changed."""
        if self.read(key) == value:
            return False
        self.proc.run(["dconf", "write", key, value], live=False)
        return True

    def reset(self, path: str) -> None:
        """Remove a key, or a whole folder when path ends with /."""
        argv = ["dconf", "reset", "-f", path] if path.endswith("/") else ["dconf", "reset", path]
        self.proc.run(argv, live=False, check=False)

    def dump(self, folder: str) -> str:
        """A folder's keys in keyfile form."""
        return self.proc.out(["dconf", "dump", folder])

    def load(self, folder: str, text: str) -> None:
        """Load keyfile text into a folder."""
        self.proc.run(["dconf", "load", folder], input=text, live=False)

    def available(self) -> bool:
        """True when a session bus is there (dconf writes would fail without it)."""
        import os
        return bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS"))
