"""The sheet of the keys as they are for this person: the one that Kinobu writes for the whole computer, with the keys that GNOME has now
in place of those that it was given. For Trail and for Willow: no window."""

import shutil
from collections.abc import Callable
from pathlib import Path

from gi.repository import Gio

from kinobu.blocks.shortcuts import MEDIA, SHORTCUTS, custom_path, pretty_all
from kinobu.paths import Paths

SHEET = Paths.installed().data / "shortcuts.tsv"
CUSTOM = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"


def setting(schema: str, key: str, path: str | None = None) -> list[str] | None:
    """What GNOME has in one of its settings, as a list; None when there is no such setting."""
    found = Gio.SettingsSchemaSource.get_default().lookup(schema, True)
    if not found or not found.has_key(key):
        return None
    value = Gio.Settings.new_full(found, None, path).get_value(key).unpack()
    return value if isinstance(value, list) else [value]


def keys_now(accels: str, target: str, number: int, get: Callable[..., list[str] | None] = setting) -> str:
    """The keys of one of Kinobu's shortcuts, as they are written in its table; nothing when the person took them out. `number`: its place
    among those that open something."""
    if target.startswith("launch:"):
        listed = get(MEDIA.strip("/").replace("/", "."), "custom-keybindings")
        if listed is None:
            return accels
        folders = [custom_path(number, which) for which in range(len(accels.split()))]
        found = [key for path in folders if path in listed for key in get(CUSTOM, "binding", path) or []]
    else:
        schema, _, key = target.strip("/").rpartition("/")
        found = get(schema.replace("/", "."), key)
        if found is None:
            return accels
    return " ".join(one for one in found if one and "XF86" not in one)


def rows(sheet: Path | None = None, get: Callable[..., list[str] | None] = setting) -> list[tuple[str, str, str]]:
    """The group, the keys and what they do, of each one that does something here. It can raise OSError: there is no sheet."""
    now, number = {}, 0
    for group, accels, action, target in SHORTCUTS:
        if target == "launch:dictation" and not shutil.which("handy"):
            now[group, action] = ""
        elif target:
            now[group, action] = pretty_all(keys_now(accels, target, number, get))
        number += target.startswith("launch:")
    lines = (line.split("\t") for line in (sheet or SHEET).read_text(encoding="utf-8").splitlines())
    whole = [(line[0], now.get((line[0], line[2]), line[1]), line[2]) for line in lines if len(line) == 3]
    return [row for row in whole if row[1]]
