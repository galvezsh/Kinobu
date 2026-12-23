"""What the apps share with Kinobu's GNOME extension (files/extension): does it work, and the small JSON
files in ~/.config/kinobu that the apps write and it follows."""

import json
import os
import sys

from gi.repository import Gio, GLib

from kinobu import whole

UUID = "shell@kinobu.os"
EXTENSIONS = "org.gnome.Shell.Extensions"
# GNOME Shell's ExtensionState: active, inactive, out of date, ready, going off, coming on
STATES = {1: "", 2: "part_off", 4: "part_old", 6: "part_off", 7: "part_off", 8: ""}
FOLDER = os.path.join(os.path.expanduser("~"), ".config", "kinobu")


def ask(interface: str, method: str, *args: GLib.Variant) -> tuple:
    """One of GNOME Shell's answers about its extensions."""
    return Gio.bus_get_sync(Gio.BusType.SESSION).call_sync("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions", interface, method,
                                                           GLib.Variant.new_tuple(*args), None, 0, 2000, None).unpack()


def problem() -> str:
    """Why the extension does not work, by the name of its text: a new one, or one that failed, starts at the next login; one that is off
    is turned on; one that is not made for this GNOME waits for another Kinobu. Nothing when it works."""
    try:
        state = ask(EXTENSIONS, "GetExtensionInfo", GLib.Variant("s", UUID))[0].get("state")
    except GLib.Error:
        return "log_out"
    return STATES.get(state, "log_out")


def turn_on() -> None:
    """The extension, and all of them if GNOME has them off: it does so by itself when it went down."""
    try:
        ask("org.freedesktop.DBus.Properties", "Set", GLib.Variant("s", EXTENSIONS), GLib.Variant("s", "UserExtensionsEnabled"),
            GLib.Variant("v", GLib.Variant("b", True)))
        ask(EXTENSIONS, "EnableExtension", GLib.Variant("s", UUID))
    except GLib.Error as error:
        print(error.message, file=sys.stderr)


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
    whole.write(path, json.dumps({**read(path), **values}, indent=2) + "\n")
