"""What the person chose, in their look.toml: the theme, its palette and what they picked over it; and the pictures and sounds of theirs, copied."""

import contextlib
import fcntl
import itertools
import os
import re
import threading
import tomllib

from kinobu import whole
from kinobu.look.base import (
    CONFIG,
    HOME,
    STATE,
    ThemeError,
    can_be_written,
    say,
    settings,
    toml_string,
    write_if_changed,
)
from kinobu.look.packs import icon_family
from kinobu.look.themes import load, mode_of, resolve, theme_value
from kinobu.look.wallpapers import WALL_SLOTS, WALLPAPERS_DIR, backgrounds, current_wallpapers, four_of

LOOK_FILE = os.path.join(CONFIG, "kinobu", "look.toml")
# Everything the user chose lives in one file of their own: the theme and its palette, and what
# they picked instead of the theme's (icons, cursor, fonts, wallpapers). Kinobu's updates
# improve the themes and never touch this file. An empty value means "the theme's".
LOOK_KEYS = ("theme", "palette", "icons", "cursor", "interface_font", "monospace_font")
SOUND_KEYS = {"login": "login_sound", "logout": "logout_sound"}
LOOK_HEADER = """# Your look: written by Seasons and kinobu-theme, read on every Kinobu update.
# Kinobu's updates never change this file. An empty value means "the theme's".
"""
LOCK = os.path.join(STATE, "kinobu", "look.lock")
APPLYING = os.path.join(STATE, "kinobu", "look.applying")      # there while a theme is put on: one that was cut is finished at the next login
LEFT = os.path.join(STATE, "kinobu", "look.left")              # what each of GNOME's settings was left with (left.py)
MODE = os.path.join(STATE, "kinobu", "look.mode")              # the mode that is dressed: Kinobu's extension asks for the other one when GNOME changes it
HOLDS = threading.local()


@contextlib.contextmanager
def alone():
    """The look is changed by one at a time: Seasons, the command, Willow and an update may be at it together, and each one reads
    it whole and writes it whole. Whoever holds it may ask for it again."""
    if getattr(HOLDS, "it", False):
        yield
        return
    os.makedirs(os.path.dirname(LOCK), exist_ok=True)
    with open(LOCK, "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        HOLDS.it = True
        try:
            yield
        finally:
            HOLDS.it = False


def look_on_disk():
    """What look.toml says ({} when there is none yet), or None when it cannot be read: somebody wrote in it by hand."""
    try:
        with open(LOOK_FILE, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None


def read_look():
    """What the user chose, with every key ("" and [] for what they did not)."""
    look = {key: "" for key in LOOK_KEYS}
    look["wallpapers"], look["panels"] = [], ""
    look.update({key: "" for key in SOUND_KEYS.values()})
    data = look_on_disk() or {}
    for key in look:
        if isinstance(data.get(key), str):
            look[key] = data[key]
    if isinstance(data.get("wallpapers"), list):
        look["wallpapers"] = [w if isinstance(w, str) else "" for w in data["wallpapers"]]
    return look


def look_to_change():
    """The same, to change something in it: what was chosen is not written over because its file cannot be read."""
    if look_on_disk() is None:
        raise ThemeError(say("look_unread", file=LOOK_FILE))
    return read_look()


def newer_keys():
    """What a newer Kinobu wrote in the look and this one does not know (`kinobu rollback`): kept as it is. Each
    one is a line of its own, never a table: that is all this can keep."""
    known = {*LOOK_KEYS, *SOUND_KEYS.values(), "wallpapers", "panels"}
    return [f"{key} = {toml_string(value)}" for key, value in (look_on_disk() or {}).items()
            if key not in known and re.fullmatch(r"[A-Za-z0-9_-]+", key)
            and (isinstance(value, (str, bool, int)) or (isinstance(value, list) and all(isinstance(v, str) for v in value)))]


def kept_apart():
    """The look, when it cannot be read, in a file beside it: which one, or "". The one of another time stays too."""
    if look_on_disk() is None:
        with contextlib.suppress(OSError, ThemeError), open(LOOK_FILE, "rb") as f:
            return copy_in(os.path.dirname(LOOK_FILE), f"{os.path.basename(LOOK_FILE)}.broken", f.read())
    return ""


def write_look(look):
    """The look in its file. One that cannot be read is kept apart before."""
    kept_apart()

    def q(value):
        """What could not be read back is left out."""
        return toml_string(value if can_be_written(value) else "")
    lines = [LOOK_HEADER]
    notes = {"interface_font": "   # e.g. \"Inter 11\"", "monospace_font": "   # editors and code",
             "palette": "   # one of the theme's palettes (kinobu-theme list)"}
    for key in LOOK_KEYS:
        lines.append(f"{key} = {q(look.get(key, ''))}{notes.get(key, '')}")
    walls = ", ".join(q(w) for w in look.get("wallpapers", [])[:WALL_SLOTS])
    lines.append(f"wallpapers = [{walls}]   # four, one per workspace (repeated on more); the first is also the lock screen")
    for key in SOUND_KEYS.values():
        lines.append(f'{key} = {q(look.get(key, ""))}   # "" Kinobu\'s sound, "off", or a sound file of your own')
    lines.append(f'panels = {q(look.get("panels", ""))}   # "" the theme\'s colours in GNOME\'s panels, or "off"')
    write_if_changed(LOOK_FILE, "\n".join([*lines, *newer_keys()]) + "\n")


def current():
    """(theme id, palette id), None for what was not chosen."""
    look = read_look()
    return (look["theme"] or None), (look["palette"] or None)


def effective(look, theme, pid):
    """What will be applied: the user's picks, or the theme's."""
    mode = mode_of(theme, pid)
    pictures = backgrounds(theme, mode) or backgrounds(theme, "dark") or backgrounds(theme, "light")
    walls = [mine if mine and os.path.isfile(mine) else pictures[i % len(pictures)] if pictures else ""
             for i, mine in enumerate(four_of(look["wallpapers"]))]
    return {
        "icons": look["icons"] or theme_value(theme, "icons", pid, "Yaru"),
        "cursor": look["cursor"] or theme_value(theme, "cursor", pid, "Yaru"),
        "interface_font": look["interface_font"] or theme_value(theme, "interface_font", pid),
        "monospace_font": look["monospace_font"] or theme_value(theme, "monospace_font", pid),
        "wallpapers": walls,
    }


def in_use(look, theme, pid):
    """What the desktop has: what `effective` gives, but for what the person chose in GNOME's own Settings."""
    use = effective(look, theme, pid)
    interface = settings("org.gnome.desktop.interface")
    if interface:
        use.update(icons=icon_family(interface.get_string("icon-theme").split("-kinobu-")[0]), cursor=interface.get_string("cursor-theme"),
                   interface_font=interface.get_string("font-name"), monospace_font=interface.get_string("monospace-font-name"))
    now = [*current_wallpapers(), *[""] * WALL_SLOTS]
    use["wallpapers"] = [there if there not in use["wallpapers"] and os.path.isfile(there) else one
                         for one, there in zip(use["wallpapers"], now, strict=False)]
    return use


# Where a file does not stay: a USB stick, a phone, a network folder, what is thrown away at the next start
PASSING = ("/media/", "/run/", "/tmp/", "/var/tmp/")
PICTURE_MAX_MB, SOUND_MAX_MB = 100, 10


def taken(source, most):
    """The name that a copy of the user's file can have, and its bytes. `source` is its path, or its address when it has none (a phone)."""
    from gi.repository import Gio, GLib
    file = Gio.File.new_for_commandline_arg(source)
    try:
        info = file.query_info("standard::size,standard::display-name", Gio.FileQueryInfoFlags.NONE, None)
        if info.get_size() > most << 20:
            raise ThemeError(say("too_big", name=source, n=most))
        raw = file.load_contents(None)[1]
    except GLib.Error as e:
        raise ThemeError(say("unread", name=source, why=e.message)) from e
    name = os.fsencode(file.get_basename() if file.get_path() else info.get_display_name())
    return name.decode(errors="replace").replace("\ufffd", "_").replace("/", "_"), raw


def copy_in(folder, name, raw):
    """The path of a file with these bytes in a folder of Kinobu's: the one that is there, or a new one with a name of its own."""
    stem, ending = os.path.splitext(name)
    for n in itertools.count(1):
        path = os.path.join(folder, f"{stem}-{n}{ending}" if n > 1 else stem + ending)
        if not os.path.lexists(path):
            break
        with contextlib.suppress(OSError), open(path, "rb") as f:
            if f.read() == raw:
                return path
    try:
        whole.write(path, raw)
    except OSError as e:
        raise ThemeError(say("not_copied", name=name, why=e.strerror)) from e
    return path


def drawn(name, stream):
    """Stops when GNOME cannot draw this as a picture: the desktop would be left of one plain colour."""
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    try:
        GdkPixbuf.Pixbuf.new_from_stream_at_scale(stream, 64, 64, True, None)
    except GLib.Error as e:
        raise ThemeError(say("not_a_picture", name=name)) from e


def lasting(picture, chosen=True):
    """A picture as the look can keep it: itself, or a copy when it would go away with its disk or its name cannot be written. One that
    has just been `chosen` has to be a picture."""
    if not picture:
        return ""
    from gi.repository import Gio, GLib
    file = Gio.File.new_for_commandline_arg(picture)
    path = file.get_path() or ""
    if path and not os.path.isfile(path):
        raise ThemeError(say("gone", name=path))
    real = os.path.realpath(path)
    if path and can_be_written(path) and (real.startswith(os.path.realpath(HOME) + os.sep) or not real.startswith(PASSING)):
        if chosen:
            try:
                drawn(path, file.read(None))
            except GLib.Error as e:
                raise ThemeError(say("unread", name=path, why=e.message)) from e
        return path
    name, raw = taken(picture, PICTURE_MAX_MB)
    if chosen:
        drawn(name, Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(raw)))
    return copy_in(WALLPAPERS_DIR, name, raw)


def lasting_if_any(picture):
    """The same for one that nobody has just chosen: "" when it is not there."""
    try:
        return lasting(picture, chosen=False)
    except ThemeError:
        return ""


def own_wallpapers(look):
    """The four wallpapers as the user's own: those that there are."""
    try:
        theme = load(look["theme"])
        pid = resolve(theme, look["palette"] or None)
        known, walls = effective(look, theme, pid)["wallpapers"], in_use(look, theme, pid)["wallpapers"]
    except (ThemeError, KeyError):
        known, walls = [], four_of(current_wallpapers())
    return [one if one in known else lasting_if_any(one) for one in walls]
