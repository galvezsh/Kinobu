"""What the apps share with Kinobu's GNOME extension (files/extension): is it running, and the small JSON
files in ~/.config/kinobu that the apps write and it follows."""

import json
import os

from gi.repository import Gio, GLib

UUID = "shell@kinobu.os"
FOLDER = os.path.join(os.path.expanduser("~"), ".config", "kinobu")


def running() -> bool:
    """True when GNOME has the extension working (a new one starts at the next login)."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        info = bus.call_sync("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions", "org.gnome.Shell.Extensions",
                             "GetExtensionInfo", GLib.Variant("(s)", (UUID,)), None, 0, 2000, None).unpack()[0]
    except GLib.Error:
        return False
    return info.get("state") == 1


def read(path: str) -> dict:
    """The whole file ({} when it is missing or not readable)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write(path: str, **values: object) -> None:
    """Change these values, whole or not at all; the rest of the file stays."""
    data = {**read(path), **values}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(path + ".new", path)
