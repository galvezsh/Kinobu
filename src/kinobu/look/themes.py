"""A theme: a folder with a theme.toml (its choices and its palettes, each one dark or light) and, optionally, backgrounds/. The factory's
are in the running version's files/themes, the person's own in ~/.config/kinobu/themes (the same id takes the place of a factory's)."""

import os
import re
import tomllib

from kinobu.look.base import SYSTEM_THEMES, USER_THEMES, ThemeError, can_be_written, files_in
from kinobu.look.colours import (
    COLOURS,
    GNOME_ACCENTS,
    MODES,
    QUALITY,
    contrast,
    nearest_accent,
    readable,
    text_on,
)
from kinobu.look.packs import (
    FONT_SIZES,
    FONTS,
    INTENSITIES,
    PAPIRUS_FOLDERS,
    accent_folders,
    font_can_be_read,
)


def theme_dirs():
    """Where themes live, the user's first (their copy of a factory theme wins)."""
    extra = [d for d in os.environ.get("KINOBU_THEME_DIRS", "").split(":") if d]
    return extra + [USER_THEMES, SYSTEM_THEMES]


def theme_ids():
    """The ids of the themes, which are the names of their folders. A hidden one is a copy that is being made."""
    seen = []
    for base in theme_dirs():
        for name in files_in(base):
            if name not in seen and name[0] != "." and can_be_written(name) and not SIGNS.search(name) and os.path.isfile(os.path.join(base, name, "theme.toml")):
                seen.append(name)
    return seen


def load(theme_id):
    """A theme, with everything that is taken from it of the kind that it has to be: if not, the error says what is wrong."""
    for base in theme_dirs():
        path = os.path.join(base, theme_id)
        toml = os.path.join(path, "theme.toml")
        if os.path.isfile(toml):
            try:
                with open(toml, "rb") as f:
                    data = tomllib.load(f)
            except (OSError, ValueError) as e:
                raise ThemeError(f"{theme_id}: theme.toml cannot be read ({e})") from e
            if wrong := faults(data):
                raise ThemeError(f"{theme_id}: " + "; ".join(wrong))
            data["id"], data["path"] = theme_id, path
            data["own"] = os.path.realpath(base) == os.path.realpath(USER_THEMES)
            return data
    raise ThemeError(f"No theme called '{theme_id}'")


# What a theme.toml has: texts, texts that may be one per mode ({ dark = "…", light = "…" }), and the colours a palette may add
TEXTS = ("name", "author", "button_layout", "gnome_accent", "wallhaven", "wallhaven_colour")
BY_MODE = ("icons", "cursor", "folders", *FONTS)
OWN_COLOURS = ("headerbar", "terminal_background", "terminal_foreground")
SIGNS = re.compile(r"[\x00-\x1f\x7f-\x9f]")      # they draw nothing: they end a text, or are orders for a terminal


def faults(theme):
    """What makes a theme.toml of no use, as plain sentences: something is of another kind, or a colour is missing."""
    def each(value, right):
        """True when a value is right, or each one of a table by mode."""
        return all(map(right, value.values())) if isinstance(value, dict) else right(value)

    def line(value):
        """A text of one line, that can be read."""
        return isinstance(value, str) and not SIGNS.search(value)

    out = [f"{key} must be a text in quotes, of one line" for key in TEXTS if not line(theme.get(key, ""))]
    if not isinstance(about := theme.get("description", ""), str) or SIGNS.search(re.sub(r"[\n\t]", "", about)):
        out.append("description must be a text in quotes")
    out += [f"{key} must be a text in quotes, of one line" for key in BY_MODE if not each(theme.get(key, ""), line)]
    if not each(theme.get("wallpapers", []), lambda some: isinstance(some, list) and all(map(line, some))):
        out.append("wallpapers must be a list of texts in quotes")
    intensity = theme.get("intensity", 1)
    if type(intensity) not in (int, float) or not INTENSITIES[0] <= intensity <= INTENSITIES[1]:
        out.append("intensity must be a number from {} to {}".format(*INTENSITIES))
    out += [f"{key} must have a size from {FONT_SIZES[0]} to {FONT_SIZES[1]}" for key in FONTS
            if not each(theme.get(key, ""), lambda one: not isinstance(one, str) or font_can_be_read(one))]
    palettes = theme.get("palettes")
    if not isinstance(palettes, dict) or not palettes or not all(isinstance(table, dict) for table in palettes.values()):
        return [*out, "it needs at least one palette: a [palettes.<id>] table"]
    if any(map(SIGNS.search, palettes)):
        return [*out, "the name of a palette must be of one line"]
    for pid, table in palettes.items():
        where = f"[palettes.{pid}]"
        out += [f"{where} {key} must be a text in quotes, of one line" for key in ("name", "mode", "pair", "terminal", "gnome_accent", *BY_MODE)
                if not line(table.get(key, ""))]
        out += [f"{where} {key} must have a size from {FONT_SIZES[0]} to {FONT_SIZES[1]}" for key in FONTS
                if isinstance(table.get(key), str) and not font_can_be_read(table[key])]
        out += [f"{where} {key} must be a colour like #A7C080" for key in (*COLOURS, *(key for key in OWN_COLOURS if table.get(key)))
                if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(table.get(key, "")))]
        if table.get("mode", "dark") not in MODES:
            out.append(f"{where} mode must be dark or light")
    return out


def mode_of(theme, pid):
    """"dark" or "light"."""
    return theme["palettes"][pid].get("mode", "dark")


def pair_of(theme, pid):
    """The palette of the other mode that goes with this one (the dark-style switch), or None."""
    mode = mode_of(theme, pid)
    wanted = theme["palettes"][pid].get("pair")
    if wanted in theme["palettes"] and mode_of(theme, wanted) != mode:
        return wanted
    return next((p for p in theme["palettes"] if mode_of(theme, p) != mode), None)


def palette_name(theme, pid):
    """As it is shown."""
    return theme["palettes"][pid].get("name", pid)


def resolve(theme, palette=None, mode=None, before=None):
    """The palette to apply: the one asked for; for a mode, the one in use if it has that mode,
    else its pair, else the first of that mode; with neither, the one in use (before) or the first."""
    palettes = theme["palettes"]
    if not palettes:
        raise ThemeError(f"{theme.get('name', theme['id'])} has no palettes")
    if palette:
        if palette not in palettes:
            raise ThemeError(f"{theme.get('name', theme['id'])} has no palette '{palette}' "
                             f"(it has: {', '.join(palettes)})")
        return palette
    before = before if before in palettes else None
    if mode:
        if before and mode_of(theme, before) == mode:
            return before
        if before and pair_of(theme, before) and mode_of(theme, pair_of(theme, before)) == mode:
            return pair_of(theme, before)
        found = next((p for p in palettes if mode_of(theme, p) == mode), None)
        if not found:
            raise ThemeError(f"{theme.get('name', theme['id'])} has no {mode} palette")
        return found
    return before or next(iter(palettes))


def load_all(tell=lambda _why: None):
    """Every theme that can be shown; of one that cannot, `tell` is told why."""
    themes = []
    for theme_id in theme_ids():
        try:
            themes.append(load(theme_id))
        except ThemeError as e:
            tell(str(e))
    order = ["kinobu"]   # Kinobu's own first, then by name
    return sorted(themes, key=lambda t: (t["id"] not in order, t.get("name", t["id"]).lower()))


def validate(theme):
    """Problems of a loaded theme that stop it, as plain sentences (an empty list is a good theme)."""
    problems = []
    for where, table in (("", theme), *((f"[palettes.{pid}] ", table) for pid, table in theme["palettes"].items())):
        for key, those in (("folders", PAPIRUS_FOLDERS), ("gnome_accent", GNOME_ACCENTS)):
            if isinstance(value := table.get(key), str) and value and value not in those:
                problems.append(f"{where}{key} must be one of these: {', '.join(those)}")
    for pid, colours in theme["palettes"].items():
        where = f"[palettes.{pid}]"
        for surface in ("background", "view", "card", "sidebar"):
            ratio = contrast(colours["foreground"], colours[surface])
            if ratio < 4.5:
                problems.append(f"{where} text on {surface} is hard to read (contrast {ratio:.1f}, 4.5 needed)")
    return problems


def quality(theme):
    """Where a valid theme reads worse than QUALITY asks (warnings, not problems)."""
    notes = []
    for pid, c in theme["palettes"].items():
        where = f"[palettes.{pid}]"
        text = min(contrast(c["foreground"], c[s]) for s in ("background", "view", "card", "sidebar"))
        muted = min(contrast(c["muted"], c[s]) for s in ("background", "view"))
        accent = contrast(c["accent"], c["background"])
        for what, ratio in (("text", text), ("muted", muted), ("accent", accent)):
            if ratio < QUALITY[what]:
                notes.append(f"{where} {what} contrast {ratio:.1f} ({QUALITY[what]:g} wanted)")
    return notes


def colours_for(theme, pid):
    """Every colour the templates need for one palette, derived where the theme is silent."""
    c = {k: v for k, v in theme["palettes"][pid].items() if isinstance(v, str)}
    dark = mode_of(theme, pid) == "dark"
    c.setdefault("headerbar", c["background"])
    c["accent_fg"] = text_on(c["accent"])
    c["accent_text"] = readable(c["accent"], c["view"], c["foreground"])
    for key in ("success", "warning", "error"):
        c[f"{key}_fg"] = text_on(c[key])
        c[f"{key}_text"] = readable(c[key], c["view"], c["foreground"])
    # rgba() with commas: GTK 3 does not read the CSS 4 form, GTK 4 reads both
    c["shade"] = "rgba(0,0,6,0.25)" if dark else "rgba(0,0,6,0.07)"
    c["shade_strong"] = "rgba(0,0,6,0.45)" if dark else "rgba(0,0,6,0.15)"
    c["intensity"] = str(theme.get("intensity", 1))
    c["VARIANT"] = aside(f"{c.get('name', pid)}, {'dark' if dark else 'light'}")
    return c


def aside(text):
    """A text for a comment of a style sheet: it cannot end it."""
    return text.replace("*/", "* /")


def gnome_accent(theme, pid):
    """GNOME's accent for a palette: the palette's, the theme's, or the nearest to its colour."""
    return (theme["palettes"][pid].get("gnome_accent") or theme.get("gnome_accent")
            or nearest_accent(theme["palettes"][pid]["accent"]))


def folder_colour(theme, pid):
    """The colour of Papirus' folders for a palette: the theme's choice, or the accent's nearest."""
    own = theme_value(theme, "folders", pid)
    return own if own in PAPIRUS_FOLDERS else accent_folders(theme["palettes"][pid]["accent"])


def theme_value(theme, key, pid, default=""):
    """A setting of the theme for a palette: the palette's own, or the theme's, which may be one
    value or one per mode ({dark = …, light = …})."""
    own = theme["palettes"].get(pid, {}).get(key)
    if isinstance(own, str) and own:
        return own
    value = theme.get(key, default)
    if isinstance(value, dict):
        value = value.get(mode_of(theme, pid)) or next(iter(value.values()), default)
    return value or default
