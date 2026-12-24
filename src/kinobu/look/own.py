"""The person's own themes: a copy of any theme, its colours and its window buttons changed (Seasons)."""

import os
import re
import shutil
import tomllib

from kinobu.look.base import (
    APP_ID,
    TOML_TEXT,
    USER_THEMES,
    ThemeError,
    files_in,
    read,
    say,
    toml_string,
    unlink,
    write_if_changed,
)
from kinobu.look.choice import current
from kinobu.look.colours import COLOURS, MODES, nearest_accent
from kinobu.look.packs import accent_folders
from kinobu.look.terminal import PTYXIS_PALETTES
from kinobu.look.themes import load, quality, theme_ids, theme_value, validate
from kinobu.look.wallpapers import pictures_in


def theme_slug(name):
    """A theme id from its name: lowercase letters, digits and dashes, never one in use."""
    import unicodedata
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:40] or "my-theme"
    taken, out, n = {*theme_ids(), *files_in(USER_THEMES)}, slug, 2
    while out in taken:
        out, n = f"{slug}-{n}", n + 1
    return out


def set_top_key(text, key, value):
    """theme.toml with a top-level key (before the first table) set to a string; its comment stays."""
    table = re.search(r"^[ \t]*\[", text, re.M)
    head, tables = (text[:table.start()], text[table.start():]) if table else (text, "")
    line = f"{key} = {toml_string(value)}"
    head, there = re.subn(rf"^[ \t]*{key}[ \t]*=[ \t]*{TOML_TEXT}", lambda found: line + found[1], head, count=1, flags=re.M)
    return (head if there else f"{head.rstrip()}\n{line}\n\n".lstrip()) + tables


def new_theme(from_id, name, description=None):
    """Makes the user's own copy of a theme under a new name; returns its id. The copy keeps
    everything (palettes, terminal, icons, wallpapers); Seasons then changes its colours."""
    source = load(from_id)
    name = " ".join(name.split()) or f"{source.get('name', from_id)} 2"
    theme_id = theme_slug(name)
    folder, new = os.path.join(USER_THEMES, theme_id), os.path.join(USER_THEMES, f".{theme_id}.new")
    text = read(os.path.join(source["path"], "theme.toml"))
    text = re.sub(r"\A(?:#.*\n)+\n?", "", text)          # the source's opening comments are about it
    text = set_top_key(text, "name", name)
    text = set_top_key(text, "author", f"You, from {source.get('name', from_id)}")
    if description:
        text = set_top_key(text, "description", description)
    shutil.rmtree(new, ignore_errors=True)               # another one that was cut
    try:
        for sub in ("", *MODES):                         # its pictures and no more: a link in there may go to anything of the person's
            for one in pictures_in(os.path.join(source["path"], "backgrounds", sub)):
                os.makedirs(os.path.join(new, "backgrounds", sub), exist_ok=True)
                shutil.copyfile(one, os.path.join(new, "backgrounds", sub, os.path.basename(one)))
        rewrite(new, f"# Made in Seasons from {' '.join(source.get('name', from_id).split())}\n" + text, lambda made: made["name"] == name,
                source["path"])
        os.rename(new, folder)                           # a theme from now on, and whole
    except OSError as e:
        raise ThemeError(say("no_copy", why=e.strerror or e)) from e
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return theme_id


def rewrite(folder, text, right, source=""):
    """The theme.toml of a theme with another text, when it says what was meant (`right`, over what is read in it): the user may have
    written theirs in a way that is not understood here, and then it stays as it is. `source`: the folder of the one that it is copied from."""
    path = os.path.join(folder, "theme.toml")
    try:
        meant = right(tomllib.loads(text))
    except (ValueError, KeyError, TypeError):
        meant = False
    if not meant:
        raise ThemeError(say("by_hand", file=os.path.join(source or folder, "theme.toml")))
    write_if_changed(path, text)


def own_theme(theme_id):
    """One of the person's themes; an error for one of Kinobu's."""
    theme = load(theme_id)
    if not theme["own"]:
        raise ThemeError(f"'{theme_id}' is a theme of Kinobu: make your own copy first (kinobu-theme new)")
    return theme


def set_colours(theme_id, pid, colours):
    """Changes colours of one palette of the user's own theme (COLOURS keys, "#RRGGBB")."""
    return change_theme(theme_id, {pid: colours})


def change_theme(theme_id, edits, side=""):
    """Changes colours of the user's own theme ({palette: colours}) and the side of its window buttons, all of it or nothing. Refused
    when the text would be hard to read, as validate does; the file keeps its comments."""
    theme = own_theme(theme_id)
    text = read(os.path.join(theme["path"], "theme.toml"))
    meant = {pid: palette_change(theme, pid, colours) for pid, colours in edits.items()}
    for pid, colours in meant.items():
        text = set_palette_keys(text, pid, colours)
    if side:
        text = set_top_key(text, "button_layout", BUTTON_LAYOUTS[side])
    rewrite(theme["path"], text, lambda made: all(colours.items() <= made["palettes"][pid].items() for pid, colours in meant.items())
            and (not side or made["button_layout"] == BUTTON_LAYOUTS[side]))
    return quality(load(theme_id))


def palette_change(theme, pid, colours):
    """What has to be written in a palette for these colours: they, and what follows them."""
    if pid not in theme["palettes"]:
        raise ThemeError(f"'{theme['id']}' has no palette '{pid}'")
    for key, value in colours.items():
        if key not in COLOURS or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise ThemeError(f"{key} = {value}: a colour key ({', '.join(COLOURS)}) and #RRGGBB")
    trial = dict(theme, palettes=dict(theme["palettes"], **{pid: dict(theme["palettes"][pid], **colours)}))
    problems = [p for p in validate(trial) if f"[palettes.{pid}]" in p]
    if problems:
        raise ThemeError("; ".join(problems))
    if "accent" in colours:   # GNOME's own accent (and Yaru's colour) follow the new one
        colours = dict(colours, gnome_accent=nearest_accent(colours["accent"]))
        if theme_value(theme, "folders", pid):   # and Papirus' folders, when the theme names a colour
            colours["folders"] = accent_folders(colours["accent"])
    return {key: value.upper() if value.startswith("#") else value for key, value in colours.items()}


def set_palette_keys(text, pid, values):
    """theme.toml with some keys of a palette set to these strings, in their lines or after the last one of its table."""
    header = re.compile(rf"""\s*\[\s*palettes\s*\.\s*(["']?){re.escape(pid)}\1\s*\]\s*(#.*)?""")
    lines, left, last = text.split("\n"), dict(values), None
    for i, line in enumerate(lines):
        if line.lstrip().startswith("["):
            if last is not None:
                break                      # the next table
            last = i if header.fullmatch(line) else None
        elif last is not None and (found := re.match(r"\s*(\w+)\s*=\s*", line)):
            last = i
            if found[1] in left:
                note = re.fullmatch(r"""(?:"[^"]*"|'[^']*')(\s*#.*)""", line[found.end():])
                lines[i] = f"{found[1]} = {toml_string(left.pop(found[1]))}{note[1] if note else ''}"
    if last is not None:
        lines[last + 1:last + 1] = [f"{key} = {toml_string(value)}" for key, value in left.items()]
    return "\n".join(lines)


BUTTON_LAYOUTS = {"left": "close,minimize,maximize:appmenu", "right": "appmenu:minimize,maximize,close"}


def button_side(theme):
    """Where a theme puts the window buttons: "left" (as macOS) or "right" (GNOME's default)."""
    return "left" if theme.get("button_layout", "").startswith("close") else "right"


def set_buttons(theme_id, side):
    """Puts the window buttons of the user's own theme on the left or the right."""
    if side not in BUTTON_LAYOUTS:
        raise ThemeError("the window buttons go on the left or the right")
    change_theme(theme_id, {}, side)


def delete_theme(theme_id):
    """Sends the user's own theme to the Trash (not the one in use)."""
    theme = own_theme(theme_id)
    if current()[0] == theme_id:
        raise ThemeError(say("in_use"))
    from gi.repository import Gio, GLib
    try:
        Gio.File.new_for_path(theme["path"]).trash(None)
    except GLib.Error as e:
        raise ThemeError(say("no_trash", why=e.message, name=theme["path"])) from e
    unlink(os.path.join(PTYXIS_PALETTES, f"{APP_ID}-{theme_id}.palette"))      # it would stay in the terminal's list
