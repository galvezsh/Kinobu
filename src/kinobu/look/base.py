"""What the parts of the look share: where its files are, how they are read and written, GNOME's settings, and what cannot be done said."""

import contextlib
import json
import os

from kinobu import whole
from kinobu.apps.i18n import texts
from kinobu.paths import files_dir

FILES = str(files_dir())                      # the running version's files (themes, templates, sounds)
APP_ID = "kinobu"
# Always under HOME, like the rest of Kinobu: the setup's tests give HOME a folder of their own
# but keep the real XDG_CONFIG_HOME (dconf needs it), so XDG_* would point at the real one
HOME = os.path.expanduser("~")
CONFIG = os.path.join(HOME, ".config")
DATA = os.path.join(HOME, ".local", "share")
STATE = os.path.join(HOME, ".local", "state")
USER_THEMES = os.path.join(CONFIG, "kinobu", "themes")
SYSTEM_THEMES = os.path.join(FILES, "themes")
# The GNOME settings apply() writes, as dconf keys, besides the palette of each terminal profile
SETTINGS_KEYS = (
    *(f"/org/gnome/desktop/interface/{key}" for key in (
        "color-scheme", "accent-color", "gtk-theme", "icon-theme", "cursor-theme", "font-name", "document-font-name",
        "monospace-font-name")),
    "/org/gnome/desktop/wm/preferences/button-layout",
    "/org/gnome/desktop/background/picture-uri", "/org/gnome/desktop/background/picture-uri-dark",
    "/org/gnome/desktop/screensaver/picture-uri",
    "/org/gnome/desktop/background/picture-options", "/org/gnome/desktop/screensaver/picture-options", "/org/gnome/Ptyxis/interface-style",
    "/org/gnome/shell/extensions/workspace-wallpapers/workspace-wallpapers",
    "/org/gnome/shell/extensions/blur-my-shell/popup/preserve-shell-theme",
    "/org/gnome/shell/extensions/blur-my-shell/appfolder/style-dialogs",
)


class ThemeError(Exception):
    """What cannot be done, said in a sentence for the person."""


class Said(str):
    """A sentence of the engine: in English, for the terminal and the log, with what an app needs to say it in the person's language (its
    `key` in the "look" of files/i18n, and its `values`)."""
    key: str
    values: dict


SENTENCES = texts("look", "en")


def say(key, **values):
    """One of them."""
    said = Said(SENTENCES[key].format(**values))
    said.key, said.values = key, values
    return said


def read(path):
    """A text as it is in its file: `write_if_changed` puts back each byte, also those that are not UTF-8."""
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def toml_string(value):
    """A text, or several, as TOML has them: JSON's way is valid in it but for one sign."""
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


# A text as TOML has them (of several lines too), and what may be after it in its line
TOML_TEXT = r'''(?:"""[\s\S]*?"""|\'{3}[\s\S]*?\'{3}|"(?:\\.|[^"\\\n])*"|'[^'\n]*')([ \t]*(?:#.*)?)$'''


def write_if_changed(path, text):
    """A file with this text, whole, and only when it has another."""
    with contextlib.suppress(OSError):
        if read(path) == text:
            return
    whole.write(path, text)


def settings(schema):
    """GNOME's settings of this name; None when they are not there."""
    from gi.repository import Gio
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(schema, True) is None:
        return None
    return Gio.Settings.new(schema)


def extension_settings(uuid, schema):
    """Settings of a GNOME Shell extension: their schema lives in the extension's own folder."""
    from gi.repository import Gio
    default = Gio.SettingsSchemaSource.get_default()
    for base in (os.path.join(DATA, "gnome-shell", "extensions"), "/usr/local/share/gnome-shell/extensions",
                 "/usr/share/gnome-shell/extensions"):
        folder = os.path.join(base, uuid, "schemas")
        if not os.path.isfile(os.path.join(folder, "gschemas.compiled")):
            continue
        try:
            source = Gio.SettingsSchemaSource.new_from_directory(folder, default, False)
        except Exception:   # a broken compiled schema: try the next folder
            continue
        found = source.lookup(schema, False)
        if found:
            return Gio.Settings.new_full(found, None, None)
    return settings(schema)


def can_be_written(text):
    """False for the name of a file that is not UTF-8, as an old disk may have."""
    try:
        return bool(text.encode()) or not text
    except UnicodeEncodeError:
        return False


def files_in(folder):
    """The names in a folder, in order ([] when there is none)."""
    try:
        return sorted(os.listdir(folder))
    except OSError:
        return []


def unlink(path):
    """Removes a file, when it is there."""
    if os.path.lexists(path):
        os.unlink(path)
