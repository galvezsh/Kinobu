# Kinobu themes: the engine behind Seasons and the kinobu-theme command.
#
# A theme is a folder with a theme.toml (its choices and its palettes, each one dark or light) and,
# optionally, backgrounds/.
# Factory themes live in the running version's files/themes, the user's own in ~/.config/kinobu/themes (the
# same id overrides a factory theme). Applying one fills Kinobu's templates with its colours
# (the GTK CSS, a Ptyxis palette) and sets GNOME's settings; nothing runs in the background.
# Design: specs/themes.md in Kinobu's repository.
#
# Usage: kinobu-theme list | current | set <id> [--palette P | --mode dark|light]
#        | validate [--strict] [<id>...] | refresh | pick ... | sound login|logout
#        | css <id> [--palette P] [--gtk3]
import argparse
import configparser
import contextlib
import fcntl
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import tomllib

from kinobu import unseen, whole
from kinobu.apps.i18n import texts
from kinobu.apps.left import Left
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
TEMPLATES = os.path.join(FILES, "themes", "templates")
DETAILS = {4: os.path.join(FILES, "desktop", "gtk4.css"), 3: os.path.join(FILES, "desktop", "gtk3.css")}
LOOK_FILE = os.path.join(CONFIG, "kinobu", "look.toml")
SHELL_CSS = os.path.join(DATA, "kinobu", "shell-{mode}.css")   # read by Kinobu's GNOME extension
KINOBU_SOUNDS = os.path.join(FILES, "branding", "sounds")
# Four wallpapers, one per workspace; more workspaces repeat them in order (the extension's list is
# filled to EXTENSION_SLOTS, so new or dynamic workspaces always have one). Themes' wallpapers from
# Wallhaven are downloaded here, by the user, when the theme is applied.
WALL_SLOTS = 4
EXTENSION_SLOTS = 12
WALLPAPERS_DIR = os.path.join(DATA, "kinobu", "wallpapers")
PTYXIS_PALETTES = os.path.join(DATA, "org.gnome.Ptyxis", "palettes")

MODES = ("dark", "light")
# What a good palette reads like (WCAG ratios): text on every surface, secondary text, and the
# accent against the window. validate --strict holds the factory themes to them.
QUALITY = {"text": 7.0, "muted": 4.5, "accent": 3.0}
COLOURS = ("accent", "background", "view", "sidebar", "card", "foreground", "muted",
           "success", "warning", "error")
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
)
# GNOME's accents and the Yaru variant Ubuntu pairs with each ("" is plain Yaru)
GNOME_ACCENTS = {
    "blue": ("#3584E4", "blue"), "teal": ("#2190A4", "prussiangreen"),
    "green": ("#3A944A", "olive"), "yellow": ("#C88800", "yellow"),
    "orange": ("#ED5B00", ""), "red": ("#E62D42", "red"), "pink": ("#D56199", "magenta"),
    "purple": ("#9141AC", "purple"), "slate": ("#6F8396", "sage"),
    "brown": ("#B5835A", "wartybrown"),
}
BEGIN, END = f"/* >>> {APP_ID} >>> */", f"/* <<< {APP_ID} <<< */"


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


# --- Colours ----------------------------------------------------------------------------------
def rgb(hex_colour):
    h = hex_colour.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def to_hex(c):
    return "#" + "".join(f"{round(max(0, min(1, v)) * 255):02X}" for v in c)


def mix(a, b, amount):
    """a mixed with amount (0-1) of b."""
    ca, cb = rgb(a), rgb(b)
    return to_hex(tuple(x + (y - x) * amount for x, y in zip(ca, cb)))


def luminance(hex_colour):
    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb(hex_colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def text_on(background):
    """White on strong colours (as GNOME does on its blue), black on light ones."""
    if contrast(background, "#FFFFFF") >= 3.0:
        return "#FFFFFF"
    return "#000000" if contrast(background, "#000000") >= contrast(background, "#FFFFFF") else "#FFFFFF"


def readable(colour, background, foreground, minimum=4.5):
    """The colour moved towards the text colour until it reads on the background."""
    out, step = colour, 0
    while contrast(out, background) < minimum and step < 20:
        step += 1
        out = mix(colour, foreground, step * 0.05)
    return out


# The ANSI colours that carry text in a terminal (red to cyan, normal and bright); black and white
# are meant to sit near the background or the text, so they are left as they are.
ANSI_TEXT = [f"Color{i}" for i in (*range(1, 7), *range(9, 15))]


def legible(colour, background, minimum=4.5):
    """The colour darkened (on a light background) or lightened (on a dark one), its hue kept,
    until it reads on the background like text does."""
    towards = "#000000" if luminance(background) > 0.18 else "#FFFFFF"
    out, step = colour, 0
    while contrast(out, background) < minimum and step < 20:
        step += 1
        out = mix(colour, towards, step * 0.05)
    return out


def oklab(hex_colour):
    """A colour in OKLab (lightness, a, b): distances there match what the eye sees."""
    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb(hex_colour))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def nearest(hex_colour, choices, weights=(0.3, 1, 1)):
    """The key of choices ({key: "#RRGGBB"}) closest to a colour; hue and chroma matter more than
    lightness (a and b weigh more)."""
    x = oklab(hex_colour)
    return min(choices, key=lambda k: sum(w * (p - q) ** 2 for w, p, q in zip(weights, x, oklab(choices[k]))))


def nearest_accent(hex_colour):
    return nearest(hex_colour, {k: v[0] for k, v in GNOME_ACCENTS.items()})


# --- Themes -----------------------------------------------------------------------------------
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
FONTS = ("interface_font", "monospace_font")
BY_MODE = ("icons", "cursor", "folders", *FONTS)
OWN_COLOURS = ("headerbar", "terminal_background", "terminal_foreground")
SIGNS = re.compile(r"[\x00-\x1f\x7f-\x9f]")      # they draw nothing: they end a text, or are orders for a terminal
FONT_SIZES, INTENSITIES = (6, 32), (0, 2)         # a letter of 500 leaves a desktop where nothing can be put right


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
    return theme["palettes"][pid].get("mode", "dark")


def pair_of(theme, pid):
    """The palette of the other mode that goes with this one (the dark-style switch), or None."""
    mode = mode_of(theme, pid)
    wanted = theme["palettes"][pid].get("pair")
    if wanted in theme["palettes"] and mode_of(theme, wanted) != mode:
        return wanted
    return next((p for p in theme["palettes"] if mode_of(theme, p) != mode), None)


def palette_name(theme, pid):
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


def fill(template, values):
    return re.sub(r"@([A-Za-z_]+)@", lambda m: values.get(m.group(1), m.group(0)), template)


def read(path):
    """A text as it is in its file: `write_if_changed` puts back each byte, also those that are not UTF-8."""
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def gtk4_css(theme, pid):
    """Layer 1 (the palette and its pair, one block per mode) and layer 2 (Kinobu's details). The
    pair answers GNOME's dark-style switch at once; a palette without a pair is used in both modes."""
    template = read(os.path.join(TEMPLATES, "gtk4-palette.css"))
    name = aside(f"{theme.get('name', theme['id'])} {palette_name(theme, pid)}")
    out = [f"/* Written by Kinobu from the theme '{name}': rewritten "
           "whenever a theme is applied. Put your own CSS in gtk.css, outside the kinobu block. */\n"]
    pair = pair_of(theme, pid)
    if pair:
        for one in (pid, pair):
            out.append(f"@media (prefers-color-scheme: {mode_of(theme, one)}) {{\n:root {{\n"
                       f"{fill(template, colours_for(theme, one))}}}\n}}\n")
    else:
        out.append(f":root {{\n{fill(template, colours_for(theme, pid))}}}\n")
    details = read(DETAILS[4])
    details = re.sub(r"^\s*--kinobu-intensity:.*$\n?", "", details, flags=re.M)   # the theme's
    # Who asks for "High contrast" wants GNOME's lines, thick and dark, and no tints: only the palette is the theme's then
    out.append(f"@media not (prefers-contrast: more) {{\n{details}\n}}\n")
    return "\n".join(out)


def gtk3_css(theme, pid):
    palette = fill(read(os.path.join(TEMPLATES, "gtk3-palette.css")), colours_for(theme, pid))
    return palette + "\n" + read(DETAILS[3])


def shell_css(theme, pid, mode):
    """GNOME's panels in the colours of a palette, over GNOME's style for a mode ("" when its style
    sheet is not one shellcss knows)."""
    from kinobu.apps import shellcss
    colours = colours_for(theme, pid)
    css = shellcss.recolour(shellcss.installed(mode == "dark"), colours)
    if not css:
        return ""
    r, g, b = (round(v * 255) for v in rgb(colours["background"]))
    colours["panel"] = f"rgba({r}, {g}, {b}, 0.78)"
    colours["surface"] = f"rgba({r}, {g}, {b}, {0.8 if mode == 'dark' else 0.9})"
    colours["accent_text"] = readable(colours["accent"], colours["background"], colours["foreground"])
    r, g, b = (round(v * 255) for v in rgb(colours["accent"]))
    colours["accent_soft"] = f"rgba({r}, {g}, {b}, 0.35)"
    name = aside(f"{theme.get('name', theme['id'])} {palette_name(theme, pid)}")
    return (f"/* Written by Kinobu from the theme '{name}': rewritten whenever a theme is applied. */\n"
            f"{css}\n{fill(read(os.path.join(TEMPLATES, 'shell-details.css')), colours)}")


def write_shell_css(theme, pid, wanted):
    """One file per mode (the palette and its pair, as in GTK), or none when the user turned it off.
    The extension follows the files, so an open session changes at once."""
    pair = pair_of(theme, pid)
    for mode in MODES:
        path = SHELL_CSS.format(mode=mode)
        one = pair if pair and mode_of(theme, pair) == mode else pid
        css = shell_css(theme, one, mode) if wanted else ""
        if css:
            write_if_changed(path, css)
        elif os.path.exists(path):
            os.unlink(path)
    blur_keeps_theme(wanted)


def blur_keeps_theme(wanted):
    """Blur my Shell paints the panels' buttons its own grey unless it is told to keep the theme's; the blur
    stays. Its own default comes back when the panels do not take the theme's colours."""
    popup = extension_settings(*BLUR_EXTENSION)
    if popup and popup.props.settings_schema.has_key("preserve-shell-theme"):
        if wanted:
            popup.set_boolean("preserve-shell-theme", True)
        else:
            popup.reset("preserve-shell-theme")


# --- Applying ---------------------------------------------------------------------------------
# --- The user's own themes: a copy of any theme, its colours changed in Seasons ----------------
def theme_slug(name):
    """A theme id from its name: lowercase letters, digits and dashes, never one in use."""
    import unicodedata
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:40] or "my-theme"
    taken, out, n = {*theme_ids(), *files_in(USER_THEMES)}, slug, 2
    while out in taken:
        out, n = f"{slug}-{n}", n + 1
    return out


def toml_string(value):
    """A text, or several, as TOML has them: JSON's way is valid in it but for one sign."""
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


# A text as TOML has them (of several lines too), and what may be after it in its line
TOML_TEXT = r'''(?:"""[\s\S]*?"""|\'{3}[\s\S]*?\'{3}|"(?:\\.|[^"\\\n])*"|'[^'\n]*')([ \t]*(?:#.*)?)$'''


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


def write_if_changed(path, text):
    """A file with this text, whole, and only when it has another."""
    with contextlib.suppress(OSError):
        if read(path) == text:
            return
    whole.write(path, text)


def import_block(gtk_css):
    """Adds Kinobu's managed block to gtk.css (the user's own CSS around it is kept). OSError when it cannot be read: it is not empty."""
    try:
        text = read(gtk_css)
    except FileNotFoundError:
        text = ""
    block = f'{BEGIN}\n@import url("{APP_ID}.css");\n{END}'
    if BEGIN in text and END in text:
        text = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda m: block, text, flags=re.S)
    else:
        text = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"
    write_if_changed(gtk_css, text)


def settings(schema):
    from gi.repository import Gio
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(schema, True) is None:
        return None
    return Gio.Settings.new(schema)


BLUR_EXTENSION = ("blur-my-shell@aunetx", "org.gnome.shell.extensions.blur-my-shell.popup")
WALLPAPERS_EXTENSION = ("workspace-wallpapers@jonathan.aljl.eu", "org.gnome.shell.extensions.workspace-wallpapers")
EACH_WALLPAPER = "workspace-wallpapers"        # its list


class PausedExtension:
    """A running GNOME Shell extension switched off while its settings change, then on again.

    The per-workspace wallpapers extension needs it: while it runs it takes any outside change
    of the desktop's wallpaper as the user's pick for the workspace on screen (applying a theme
    from the second workspace copied the first wallpaper onto it); switched off it captures
    nothing, and when it starts it shows the right wallpaper of the workspace on screen itself.

    GNOME Shell switches extensions off and on asynchronously (extensionSystem.js): an "on" sent
    before the "off" has finished is lost and the extension stays off (seen on 2026-11-19). So
    each step waits for GNOME to report the state, the extension gets a second before starting,
    and its start is checked and tried once more. It is put on again whatever happens in between,
    also when GNOME was slow to say that it was off; and when all of it is cut there, by who finishes
    it (`cut`: the last one was cut, so one that is off is off by that).
    Nothing happens in the tests (their own settings database is not the one GNOME reads) or
    when the extension is not switched on."""
    ACTIVE, INACTIVE = 1, 2           # ExtensionState in GNOME Shell

    def __init__(self, uuid, cut=False):
        self.uuid, self.cut, self.bus, self.paused = uuid, cut, None, False

    def __enter__(self):
        """Off, if it is on."""
        if os.environ.get("DCONF_PROFILE"):
            return self
        from gi.repository import Gio, GLib
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.paused = self.cut
            how = self.info()
            if how.get("enabled") and how.get("state") == self.ACTIVE:      # one that failed, or is not for this GNOME, never says that it is off
                self.paused = True                     # from here on it may be off, whatever the answer is
                self.call("DisableExtension", "(b)")
                self.wait(self.INACTIVE)
        except GLib.Error:
            pass
        return self

    def __exit__(self, *_error):
        """On again. `paused` stays when it did not start."""
        self.paused = self.paused and not self.resume()

    def call(self, method, reply):
        from gi.repository import Gio, GLib
        return self.bus.call_sync("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions",
                                  "org.gnome.Shell.Extensions", method, GLib.Variant("(s)", (self.uuid,)),
                                  GLib.VariantType(reply), Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]

    def info(self):
        return self.call("GetExtensionInfo", "(a{sv})")

    def wait(self, state, seconds=3.0):
        import time
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.info().get("state") == state:
                return True
            time.sleep(0.1)
        return False

    def resume(self):
        """Switches it on again and checks that it started (True)."""
        import time

        from gi.repository import Gio, GLib
        Gio.Settings.sync()           # it must read the settings just written
        try:
            for _again in range(2):
                time.sleep(1.0)
                self.call("EnableExtension", "(b)")
                if self.wait(self.ACTIVE):
                    return True
                self.call("DisableExtension", "(b)")   # lost "on": off for real, then on again
                self.wait(self.INACTIVE)
            self.call("EnableExtension", "(b)")
        except GLib.Error:
            try:
                self.call("EnableExtension", "(b)")
            except GLib.Error:
                pass
        return False


def wallpapers_of_each():
    """The settings of the extension with a wallpaper for each workspace, or None: without it, or with one that keeps them in another way
    (GNOME renews it by itself, and to ask GLib for a key that is not there ends the program)."""
    place = extension_settings(*WALLPAPERS_EXTENSION)
    return place if place and place.props.settings_schema.has_key(EACH_WALLPAPER) else None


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


def current_wallpapers():
    """The wallpaper of each workspace now (paths; "" where there is none)."""
    count = workspaces()
    walls = []
    if per_workspace := wallpapers_of_each():
        walls = per_workspace.get_strv(EACH_WALLPAPER)
    if not any(walls):
        background = settings("org.gnome.desktop.background")
        walls = [background.get_string("picture-uri")] if background else []
    from gi.repository import GLib
    paths = []
    for i in range(count):
        uri = walls[i] if i < len(walls) else (walls[0] if len(walls) == 1 else "")
        try:
            paths.append(GLib.filename_from_uri(uri)[0] if uri.startswith("file://") else uri)
        except Exception:
            paths.append("")
    return paths


SEEN_BY_ALL = "/usr/share/icons/"
LINKS_FILE = os.path.join(STATE, "kinobu", "icon-links")
CURSOR_LINKS_FILE = os.path.join(STATE, "kinobu", "cursor-links")


def link_into_home(icons, cursor, before=()):
    """Links the packs in use into the home folder, for the apps that do not look where they are:
    ~/.local/share/icons for sandboxed (Flatpak) and older ones, and ~/.icons for the cursor of X11
    apps (Spotify, VLC…): their library only looks there and in /usr/share/icons, and draws a tiny
    emergency cursor when it finds nothing. What is in /usr/share/icons is seen by all of them, and a link
    to it would go before Kinobu's own icon for Ubuntu's Show Apps button (in /usr/local)."""
    link_packs([icons, cursor], os.path.join(DATA, "icons"), LINKS_FILE, before)
    seen = os.path.isdir(os.path.join("/usr/share/icons", cursor, "cursors"))
    link_packs([] if seen else [cursor], os.path.join(HOME, ".icons"), CURSOR_LINKS_FILE, before)


def link_packs(names, folder, record, before):
    """Links these packs into a folder of the home. Links Kinobu made before (the record) and no
    longer needed are removed; anything else there is the user's and is left alone. The packs in
    use until now (before) keep theirs until the next change: an open GTK 3 app still reads them
    for a moment, and it closes itself when an icon it had found is gone (Geary did)."""
    try:
        with open(record, encoding="utf-8") as f:
            old = [line.strip() for line in f if line.strip()]
    except OSError:
        old = []
    made, ours = [], {}
    for name in dict.fromkeys(n for n in names if n):
        found, link = find_dir(name, "icons"), os.path.join(folder, name)
        target = os.path.realpath(found) if found else ""
        if not target or target.startswith((os.path.realpath(folder) + os.sep, SEEN_BY_ALL)):
            continue   # not installed, a real folder in this one, or seen by every app already
        if os.path.lexists(link) and name not in old:
            continue   # the user's own folder or link: never touched
        ours[name] = target
    write_if_changed(record, "".join(f"{n}\n" for n in dict.fromkeys((*old, *ours))))       # first: a link that is not in it is nobody's
    for name, target in ours.items():
        link = os.path.join(folder, name)
        if os.path.islink(link) and os.readlink(link) != target:
            os.unlink(link)
        if not os.path.lexists(link):
            os.makedirs(folder, exist_ok=True)
            os.symlink(target, link)
        made.append(name)
    for name in old:
        link = os.path.join(folder, name)
        if name not in made and os.path.islink(link):
            if name in before and not os.readlink(link).startswith(SEEN_BY_ALL):
                made.append(name)
            else:
                os.unlink(link)
    write_if_changed(record, "".join(f"{n}\n" for n in made))


CURSOR_MARK = "# Written by Kinobu (Seasons)"


def default_cursor(cursor):
    """~/.icons/default: the cursor for apps that do not read GNOME's setting (X11 ones)."""
    path = os.path.join(HOME, ".icons", "default", "index.theme")
    try:
        if CURSOR_MARK not in read(path):
            return   # the user's own
    except OSError:
        pass
    write_if_changed(path, f"{CURSOR_MARK}\n[Icon Theme]\nName=Default\nInherits={cursor}\n")


def find_dir(name, kind):
    """Path of an installed icon or GTK theme, or None."""
    bases = {"icons": [os.path.join(DATA, "icons"), os.path.join(HOME, ".icons"),
                       "/usr/local/share/icons", "/usr/share/icons"],
             "themes": [os.path.join(DATA, "themes"), os.path.join(HOME, ".themes"),
                        "/usr/local/share/themes", "/usr/share/themes"]}[kind]
    for base in bases:
        path = os.path.join(base, name) if name else ""
        # an icon or cursor theme has an index.theme or a cursors folder: Kinobu's own
        # /usr/local/share/icons/Yaru only adds one icon (the dock's Show Apps button) to Ubuntu's Yaru
        if path and os.path.isdir(path) and (kind != "icons" or any(
                os.path.exists(os.path.join(path, f)) for f in ("index.theme", "cursors"))):
            return path
    return None


def users_pack(name):
    """True when an icon pack or cursor theme is the user's own (its folder is in the home
    folder), False for the system's. The links Kinobu makes in ~/.local/share/icons point to the
    system's packs, so they count as the system's."""
    found = find_dir(name, "icons")
    return bool(found) and os.path.realpath(found).startswith(os.path.realpath(HOME) + os.sep)


def gnome_accent(theme, pid):
    """GNOME's accent for a palette: the palette's, the theme's, or the nearest to its colour."""
    return (theme["palettes"][pid].get("gnome_accent") or theme.get("gnome_accent")
            or nearest_accent(theme["palettes"][pid]["accent"]))


def icon_theme(family, mode, yaru):
    """The installed icon theme of a family for a mode (Papirus → Papirus-Dark), or None."""
    dark = mode == "dark"
    if family == "Yaru":
        candidates = ["Yaru" + (f"-{yaru}" if yaru else "") + ("-dark" if dark else ""), "Yaru"]
    else:
        suffixes = ["-Dark", "-dark"] if dark else ["-Light", "-light", ""]
        candidates = [family + s for s in suffixes] + [family]
    return next((c for c in candidates if find_dir(c, "icons")), None)


ICON_BASES = lambda: [os.path.join(DATA, "icons"), os.path.join(HOME, ".icons"),  # noqa: E731
                      "/usr/local/share/icons", "/usr/share/icons"]
NOT_ICON_THEMES = {"hicolor", "locolor", "default", "HighContrast", "ContrastHigh", "gnome",
                   "ubuntu-mono-dark", "ubuntu-mono-light", "Humanity", "Humanity-Dark", "LoginIcons"}


def index_theme(path):
    """What an icon pack or a cursor theme says of itself: its [Icon Theme], without the hundreds of folders that come after it."""
    index, text = os.path.join(path, "index.theme"), ""
    with contextlib.suppress(OSError):
        if os.path.isfile(index):
            with open(index, encoding="utf-8", errors="replace") as f:
                text = f.read(1 << 20)
    own = re.search(r"^\[Icon Theme\][ \t]*\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    return dict(re.findall(r"^[ \t]*([^#;=\s][^=\n]*?)[ \t]*=[ \t]*(.*?)[ \t]*$", own[1], re.M)) if own else {}


def icon_family(name):
    if name.startswith("Yaru"):
        return "Yaru"
    return re.sub(r"-(dark|Dark|light|Light)$", "", name)


def icon_families():
    """Installed icon packs, one entry per family (Papirus covers Papirus-Dark and -Light)."""
    families = {}
    for base in ICON_BASES():
        for name in files_in(base):
            path = os.path.join(base, name)
            if name in NOT_ICON_THEMES or not os.path.isdir(path) or not can_be_written(name):
                continue
            info = index_theme(path)
            # Hidden ones are not full packs: GNOME 50's Adwaita has no app icons of its own
            if not info.get("Directories") or info.get("Hidden", "").lower() == "true":
                continue
            family = icon_family(name)
            families.setdefault(family, info.get("Name", family) if family == name else family)
    return sorted(families.items(), key=lambda f: (f[0] != "Yaru", f[1].lower()))


OLD_CURSORS = {"default", "handhelds", "redglass", "whiteglass", "DMZ-Black", "DMZ-White"}   # X11's


def cursor_themes():
    """Installed cursor themes: (id, name)."""
    found = {}
    for base in ICON_BASES():
        for name in files_in(base):
            path = os.path.join(base, name)
            if name not in OLD_CURSORS and os.path.isdir(os.path.join(path, "cursors")) and can_be_written(name):
                found.setdefault(name, index_theme(path).get("Name", name))
    return sorted(found.items(), key=lambda c: (c[0] != "Yaru", c[1].lower()))


def cursor_file(theme_id, names):
    """The file of the first of the cursor names that a cursor theme has."""
    for base in ICON_BASES():
        for name in names:
            path = os.path.join(base, theme_id, "cursors", name)
            if os.path.isfile(path):               # neither a pipe nor a device: nobody waits for them
                return path
    return None


ANY_FONT = ("Sans", "Serif", "Monospace", "System-ui")         # fontconfig's own names: which one each is, the computer says


def font_families():
    """The fonts that there are, by the names that GNOME gives them."""
    try:
        out = subprocess.run(["fc-list", "--format", "%{family}\n"], capture_output=True, text=True, errors="replace", timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {*ANY_FONT, *(f.strip() for line in out.splitlines() for f in line.split(",") if f.strip())}


def font_family(font):
    """'Inter 11' → 'Inter'."""
    parts = font.rsplit(" ", 1)
    return parts[0] if len(parts) == 2 and re.fullmatch(r"[\d.]+", parts[1]) else font


def font_can_be_read(font):
    """False when it says a size that nobody could read, or that does not fit in the screen."""
    try:
        size = font[len(font_family(font)):].strip()
        return not size or FONT_SIZES[0] <= float(size) <= FONT_SIZES[1]
    except ValueError:
        return False


def not_there(what, value):
    """Why a pick cannot be put on, or "": a pack or a font that is not installed, with those that are."""
    if what == "icons" and not any(icon_theme(value, mode, "") for mode in MODES):
        return say("no_icons", name=value, there=", ".join(pack for pack, _name in icon_families()))
    if what == "cursor" and not find_dir(value, "icons"):
        return say("no_cursor", name=value, there=", ".join(pack for pack, _name in cursor_themes()))
    if what in FONTS and not font_can_be_read(value):
        return say("font_sizes", least=FONT_SIZES[0], most=FONT_SIZES[1])
    if what in FONTS and font_family(value).casefold() not in map(str.casefold, font_families()):
        return say("no_font", name=font_family(value))
    return ""


PALETTES = {}                                  # each one is a process, and Seasons asks for them all


def ptyxis_palette(name):
    """A palette that ships inside Ptyxis, parsed ({} when it does not exist)."""
    if name in PALETTES:
        return PALETTES[name]
    try:
        raw = subprocess.run(["gresource", "extract", "/usr/bin/ptyxis",
                              f"/org/gnome/Ptyxis/palettes/{name}.palette"],
                             capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    try:
        parser.read_string(raw)
    except configparser.Error:
        return {}
    PALETTES[name] = {s: dict(parser[s]) for s in parser.sections()}
    return PALETTES[name]


def terminal_side(theme, pid):
    """The terminal colours of a palette: its Ptyxis palette (the side of its mode when that has
    two), with the theme's own background and text when it gives them."""
    table = theme["palettes"][pid]
    name = table.get("terminal") or ""
    sections = ptyxis_palette(name) if name else {}
    mode = mode_of(theme, pid).capitalize()
    colours = sections.get(mode) or {k: v for k, v in sections.get("Palette", {}).items()
                                     if k not in ("Name", "Primary")}
    colours = dict(colours)
    if colours:
        for key in ("background", "foreground"):
            if table.get(f"terminal_{key}"):
                colours[key.capitalize()] = table[f"terminal_{key}"]
        # Many terminal palettes, the light ones above all, have colours too pale to read on
        # their background (yellow, the bright ones): they are made legible here
        background = colours.get("Background", "")
        if re.fullmatch(r"#[0-9A-Fa-f]{6}", background):
            for key in ANSI_TEXT:
                if re.fullmatch(r"#[0-9A-Fa-f]{6}", colours.get(key, "")):
                    colours[key] = legible(colours[key], background)
            if re.fullmatch(r"#[0-9A-Fa-f]{6}", colours.get("Foreground", "")):   # text, as in the apps
                colours["Foreground"] = legible(colours["Foreground"], background, 7)
    return colours


def terminal_palette(theme, pid):
    """(palette id for Ptyxis, its file): the palette in its mode's side and its pair in the
    other, so the terminal follows the dark-style switch like the apps. (None, None) without one."""
    pair = pair_of(theme, pid) or pid
    sides = {}
    for one in (pid, pair):
        colours = terminal_side(theme, one)
        if not colours:
            return None, None
        sides.setdefault(mode_of(theme, one).capitalize(), colours)
    for mode in ("Dark", "Light"):   # a palette without a pair fills both sides
        sides.setdefault(mode, sides.get("Dark") or sides.get("Light"))
    lines = ["[Palette]", f"Name={theme.get('name', theme['id'])} ({APP_ID.capitalize()})", ""]
    for mode in ("Dark", "Light"):
        lines.append(f"[{mode}]")
        lines += [f"{k}={v}" for k, v in sides[mode].items()]
        lines.append("")
    return f"{APP_ID}-{theme['id']}", "\n".join(lines)


TERMINAL_ACCENT = os.path.join(STATE, "kinobu", "terminal-{mode}")


def terminal_accents(theme, pid):
    """For each mode, the colours Kinobu's terminal output takes from the palette (fastfetch and
    the setup): "accent ring1 ring2" as r;g;b, the accent made legible on the terminal's
    background and the rings near its text with a faint tint of the accent."""
    out = {}
    for one in (pid, pair_of(theme, pid) or pid):
        table, term = theme["palettes"][one], terminal_side(theme, one)
        background = term.get("Background") or table["background"]
        foreground = term.get("Foreground") or table["foreground"]
        accent = legible(table["accent"], background)
        rings = (mix(foreground, accent, 0.12), mix(mix(foreground, background, 0.4), accent, 0.12))
        line = " ".join(";".join(str(round(v * 255)) for v in rgb(c)) for c in (accent, *rings))
        out.setdefault(mode_of(theme, one), line)
    for mode in MODES:   # a palette without a pair gives both modes
        out.setdefault(mode, out.get("dark") or out.get("light"))
    return out


def terminal_colours(theme, pid):
    """The 16 ANSI colours, background and foreground of a palette's terminal (for previews)."""
    return {k: v for k, v in terminal_side(theme, pid).items()
            if k.startswith("Color") or k in ("Background", "Foreground")}


def theme_wallhaven(theme, mode):
    """The Wallhaven ids of a theme's wallpapers ("wallhaven:<id>"; one list, or one per mode), as many as are used."""
    value = theme.get("wallpapers", [])
    if isinstance(value, dict):
        value = value.get(mode) or next(iter(value.values()), [])
    return [w.split(":", 1)[1] for w in value if isinstance(w, str) and w.startswith("wallhaven:")][:WALL_SLOTS]


def wallhaven_file(wallhaven_id):
    """The downloaded file of a Wallhaven id, or None."""
    for ext in (".jpg", ".png", ".jpeg", ".webp"):
        path = os.path.join(WALLPAPERS_DIR, f"wallhaven-{wallhaven_id}{ext}")
        if os.path.isfile(path) and os.path.getsize(path):         # one that a power cut left empty comes again
            return path
    return None


def wallpapers_to_download(theme, pid):
    """The theme's Wallhaven wallpapers not downloaded yet, when it has none of its own (Seasons warns that they take a while)."""
    mode = mode_of(theme, pid)
    return [] if in_its_folder(theme, mode) else [w for w in theme_wallhaven(theme, mode) if not wallhaven_file(w)]


def fetch_wallpapers(missing):
    """Downloads these, all at once. Returns notes. Set KINOBU_NO_DOWNLOAD=1 to skip it (the tests do)."""
    if not missing or os.environ.get("KINOBU_NO_DOWNLOAD") == "1":
        return []
    from concurrent.futures import ThreadPoolExecutor

    from kinobu.apps import wallhaven

    def one(wallhaven_id):
        try:
            wallhaven.download(wallhaven.picture(wallhaven_id), WALLPAPERS_DIR)
            return True
        except wallhaven.WallhavenError:
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        failed = list(pool.map(one, missing)).count(False)
    return [say("no_pictures", n=failed)] if failed else []


def bring_wallpapers():
    """The pictures of the theme in use that are not on this computer, brought and hung. It may take minutes, and nobody has to wait
    for it: whoever holds the look (`alone`) lets it go before. Returns notes."""
    try:
        look, theme, _chosen, seen = wanted(None, None, None)
    except ThemeError:
        return []
    missing = [] if all(four_of(look["wallpapers"])) else wallpapers_to_download(theme, seen)
    notes = fetch_wallpapers(missing)
    if len(wallpapers_to_download(theme, seen)) == len(missing):        # not one came, or none was missing
        return notes
    with alone():
        look, now, _chosen, seen = wanted(None, None, None)
        if now["id"] == theme["id"]:                                    # and no other theme was put on meanwhile
            left = Left(LEFT, True)
            notes += hang_wallpapers(effective(look, now, seen)["wallpapers"], left, True)
            left.save()
    return notes


def four_of(pictures):
    """One for each of the first four workspaces, "" where there is none."""
    return [*pictures, *[""] * WALL_SLOTS][:WALL_SLOTS]


def backgrounds(theme, mode):
    """The theme's wallpapers on this computer: its backgrounds/ folder, or those of Wallhaven, each one in its place ("": it has not
    come); [] when there is none."""
    own = in_its_folder(theme, mode)
    found = own or [wallhaven_file(w) or "" for w in theme_wallhaven(theme, mode)]
    return found if any(found) else []


def in_its_folder(theme, mode):
    """The pictures that a theme brings with it."""
    folder = os.path.join(theme["path"], "backgrounds")
    return pictures_in(os.path.join(folder, mode)) or pictures_in(folder)


def pictures_in(folder):
    """The pictures that a folder has, also as links to pictures."""
    paths = [os.path.join(folder, name) for name in files_in(folder)]
    return [one for one in paths if os.path.isfile(one) and all(name.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
                                                               for name in (one, os.path.realpath(one)))]


# --- Folders in the theme's colour (Papirus) -------------------------------------------------
# Papirus draws its folders in many colours. Its own tool (papirus-folders) changes them in
# /usr/share with sudo, for every user at once; Kinobu makes a small hidden icon theme of the
# user's own instead, in ~/.local/share/icons: links to the folders of one colour, everything else
# inherited from Papirus. A theme may name its colour (folders = "violet"); otherwise the one
# nearest to the palette's accent is used.
PAPIRUS_DEFAULT = "blue"
# The front of each colour's folder, as Papirus 20250501 draws it (folder-<colour>.svg)
PAPIRUS_FOLDERS = {
    "blue": "#5294E2", "bluegrey": "#607D8B", "brown": "#AE8E6C", "carmine": "#A30002",
    "cyan": "#00BCD4", "darkcyan": "#45ABB7", "deeporange": "#EB6637", "green": "#87B158",
    "grey": "#8E8E8E", "indigo": "#5C6BC0", "magenta": "#CA71DF", "nordic": "#81A1C1",
    "orange": "#EE923A", "pink": "#F06292", "red": "#E25252", "teal": "#16A085",
    "violet": "#7E57C2", "yellow": "#F9BD30",
    # named by a theme only, never chosen from the accent
    "adwaita": "#93C0EA", "black": "#4F4F4F", "breeze": "#57B8EC", "palebrown": "#D1BFAE",
    "paleorange": "#EECA8F", "white": "#CCCCCC", "yaru": "#676767",
}
PAPIRUS_BY_ACCENT = ("blue", "bluegrey", "brown", "carmine", "cyan", "darkcyan", "deeporange", "green",
                     "grey", "indigo", "magenta", "nordic", "orange", "pink", "red", "teal", "violet", "yellow")
FOLDERS_MARK = "# Written by Kinobu (Seasons): Papirus' folders in the theme's colour. Do not edit it."


def folder_colour(theme, pid):
    """The colour of Papirus' folders for a palette: the theme's choice, or the accent's nearest."""
    own = theme_value(theme, "folders", pid)
    return own if own in PAPIRUS_FOLDERS else accent_folders(theme["palettes"][pid]["accent"])


def accent_folders(accent):
    """Papirus' folder colour nearest to an accent (the hue counts, the lightness barely)."""
    return nearest(accent, {c: PAPIRUS_FOLDERS[c] for c in PAPIRUS_BY_ACCENT}, weights=(0.06, 1, 1))


def folder_links(base, colour):
    """The links of the folders' icons in a colour, {folder/name: target}, and the index.theme
    sections they need. A pack without coloured folders gives none."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        parser.read(os.path.join(base, "index.theme"), encoding="utf-8")
        folders = parser.get("Icon Theme", "Directories", fallback="").split(",")
    except (configparser.Error, UnicodeDecodeError):
        return {}, {}
    links, sections = {}, {}
    for folder in (f.strip() for f in folders):
        real = os.path.realpath(os.path.join(base, folder))
        if not folder.endswith("/places") or not parser.has_section(folder) or not os.path.isdir(real):
            continue
        for name in sorted(os.listdir(real)):
            target = os.readlink(os.path.join(real, name)) if os.path.islink(os.path.join(real, name)) else ""
            # folder.svg -> folder-blue.svg, folder-documents.svg -> folder-blue-documents.svg, user-home…
            if re.match(rf"^(folder|user)-{PAPIRUS_DEFAULT}[-.]", target):
                coloured = target.replace(f"-{PAPIRUS_DEFAULT}", f"-{colour}", 1)
                if os.path.isfile(os.path.join(real, coloured)):
                    links[f"{folder}/{name}"] = os.path.join(real, coloured)
        if any(k.startswith(folder + "/") for k in links):
            sections[folder] = dict(parser[folder])
    return links, sections


def ours(path):
    try:
        return read(os.path.join(path, "index.theme")).startswith(FOLDERS_MARK)
    except OSError:
        return False


def coloured_folders(icons, colour, before=""):
    """The icon theme to use for a Papirus pack with its folders in a colour: Kinobu's hidden one
    over it (made or updated here), or the pack itself (another pack, Papirus' own colour, or no
    coloured folders). Kinobu's others are removed, except the one in use until now (before),
    which open apps still read for a moment (see link_into_home)."""
    import shutil
    home_icons = os.path.join(DATA, "icons")
    name, links, sections = icons, {}, {}
    base = find_dir(icons, "icons")
    if icons.startswith("Papirus") and base and colour != PAPIRUS_DEFAULT:
        links, sections = folder_links(base, colour)
        if links:
            name = f"{icons}-kinobu-{colour}"
    try:
        others = [d for d in os.listdir(home_icons) if d not in (name, before) and "-kinobu-" in d]
    except OSError:
        others = []
    for other in others:
        if ours(os.path.join(home_icons, other)):
            shutil.rmtree(os.path.join(home_icons, other), ignore_errors=True)
    if name == icons:
        return icons
    folder = os.path.join(home_icons, name)
    lines = [FOLDERS_MARK, f"# {len(links)} links to {colour} folders", "[Icon Theme]",
             f"Name={icons} ({colour} folders)", f"Inherits={icons}", "Hidden=true",
             "Directories=" + ",".join(sections), ""]
    for section, keys in sections.items():
        lines += [f"[{section}]"] + [f"{k}={v}" for k, v in keys.items()] + [""]
    index = "\n".join(lines)
    if os.path.isdir(folder) and not ours(folder):
        return icons   # a folder of the user's with that name: never touched
    if ours(folder) and read(os.path.join(folder, "index.theme")) == index:
        return name
    # Made apart and swapped in whole: the one it replaces may be in use. Its index goes first, to be known if it is cut
    new, old = folder + ".new", folder + ".old"
    for leftover in (new, old):
        shutil.rmtree(leftover, ignore_errors=True)
    write_if_changed(os.path.join(new, "index.theme"), index)
    for path, target in links.items():
        os.makedirs(os.path.join(new, os.path.dirname(path)), exist_ok=True)
        os.symlink(target, os.path.join(new, path))
    if os.path.isdir(folder):
        os.rename(folder, old)
    os.rename(new, folder)
    shutil.rmtree(old, ignore_errors=True)
    return name


# --- The user's look ------------------------------------------------------------------------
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


def workspaces():
    wm = settings("org.gnome.desktop.wm.preferences")
    return max(1, wm.get_int("num-workspaces")) if wm else 4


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


def can_be_written(text):
    """False for the name of a file that is not UTF-8, as an old disk may have."""
    try:
        return bool(text.encode()) or not text
    except UnicodeEncodeError:
        return False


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


# Each pick, in GNOME: over what was chosen there before
PICTURE_KEYS = ("picture-uri", "picture-uri-dark")
PICKED = {"icons": {"icon-theme"}, "cursor": {"cursor-theme"}, "interface_font": {"font-name", "document-font-name"},
          "monospace_font": {"monospace-font-name"}, **dict.fromkeys(("wallpapers", "wallpaper_everywhere"), {*PICTURE_KEYS, *range(EXTENSION_SLOTS)})}


def pick(**changes):
    """Changes the user's picks (icons, cursor, fonts, wallpapers; "" goes back to the theme's)
    and applies the look again. Changing one wallpaper makes all four the user's own."""
    picked = set()                             # what of GNOME this is about: its settings, and the places of the wallpapers
    with alone():
        look = look_to_change()
        for key, value in changes.items():
            picked |= PICKED.get(key, set())
            if key == "wallpaper":
                index, path = value
                picked |= {index % WALL_SLOTS, *(PICTURE_KEYS if index % WALL_SLOTS == 0 else ())}
                chosen, walls = lasting(path), own_wallpapers(look)
                walls[index % WALL_SLOTS] = chosen
                look["wallpapers"] = walls
            elif key == "wallpaper_everywhere":
                look["wallpapers"] = [lasting(value)] * WALL_SLOTS if value else []
            elif key == "wallpapers":
                look["wallpapers"] = [lasting_if_any(one) for one in value[:WALL_SLOTS]]
            elif key in LOOK_KEYS or key == "panels":
                if why := not_there(key, value) if value else "":
                    raise ThemeError(why)
                look[key] = value
        write_look(look)
    return apply(quiet=True, picked=picked)


# --- Session sounds ----------------------------------------------------------------------------
# Kinobu's sound when the session starts and ends (kinobu-launch sound login|logout), the user's
# own, or none: chosen in Seasons and kept in look.toml. A file of the user's is copied into
# ~/.local/share/kinobu/sounds, so it keeps playing when the original is moved or deleted.
SOUND_TYPES = (".oga", ".ogg", ".opus", ".wav", ".flac", ".mp3")   # what pw-play reads
OWN_SOUNDS = os.path.join(DATA, "kinobu", "sounds")


def kinobu_sound(which):
    return os.path.join(KINOBU_SOUNDS, f"{which}.oga")


def own_sound(which):
    """The user's own sound kept for login or logout (the copy), or ""."""
    folder = os.path.join(OWN_SOUNDS, which)
    try:
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith(SOUND_TYPES))
    except OSError:
        return ""
    return os.path.join(folder, files[0]) if files else ""


def sound_choice(which, look=None):
    """"kinobu", "off" or "own": what plays for login or logout (an own sound whose file is gone
    falls back to Kinobu's)."""
    value = (look or read_look())[SOUND_KEYS[which]]
    if value == "off":
        return "off"
    return "own" if value and os.path.isfile(value) else "kinobu"


def sound_file(which):
    """The file to play for login or logout, or "" when the user turned it off."""
    choice = sound_choice(which)
    if choice == "off":
        return ""
    return read_look()[SOUND_KEYS[which]] if choice == "own" else kinobu_sound(which)


def pick_sound(which, value):
    """Login or logout: "kinobu" (Kinobu's sound), "off", "own" (the copy kept before) or an audio
    file, copied into the user's folder. Nothing else changes, so no theme is applied again."""
    if which not in SOUND_KEYS:
        raise ThemeError("a session sound is login or logout")
    if value in ("kinobu", "theme", ""):
        chosen = ""
    elif value == "off":
        chosen = "off"
    elif value == "own":
        chosen = own_sound(which)
        if not chosen:
            raise ThemeError(say("no_own_sound"))
    else:
        name, raw = taken(os.path.expanduser(value), SOUND_MAX_MB)
        if not name.lower().endswith(SOUND_TYPES):
            raise ThemeError(say("not_a_sound", kinds=", ".join(SOUND_TYPES)))
        look_to_change()                       # before anything is written: it may not be possible
        chosen = copy_in(os.path.join(OWN_SOUNDS, which), name, raw)
    with alone():
        write_look({**look_to_change(), SOUND_KEYS[which]: chosen})
    if chosen not in ("", "off"):              # the new one is in its place, and in the look: the others go
        folder = os.path.dirname(chosen)
        for one in files_in(folder):
            if os.path.join(folder, one) != chosen:
                unlink(os.path.join(folder, one))
    return []


def wanted(theme_id, palette, mode, now=""):
    """What is asked for: the look as it is, the theme, its palette, and the palette that is seen. They are the same, but for the theme
    in use put on again (no `theme_id`): in the mode where GNOME's own dark-style switch has it (`now`), the pair is seen and the choice stays."""
    again = not theme_id
    look = look_to_change() if again else read_look()
    if again and not look["theme"]:
        raise ThemeError("No theme applied yet: choose one first")
    theme = load(theme_id or look["theme"])
    problems = validate(theme)
    if problems:
        raise ThemeError(f"{theme['id']}: " + "; ".join(problems))
    chosen = resolve(theme, palette, mode, look["palette"] if look["theme"] == theme["id"] else None)
    return look, theme, chosen, seen_palette(theme, chosen, now) if again else chosen


def seen_palette(theme, chosen, now=""):
    """The palette in use as GNOME shows it: its pair, when the dark-style switch is in the other mode (`now`, if it was already asked)."""
    pair = pair_of(theme, chosen)
    return pair if pair and mode_of(theme, pair) == (now or mode_now()) else chosen


def mode_now():
    """The mode GNOME is in, "" when it cannot be known."""
    interface = settings("org.gnome.desktop.interface")
    return "" if not interface else "dark" if interface.get_string("color-scheme") == "prefer-dark" else "light"


def apply(theme_id=None, palette=None, mode=None, quiet=False, picked=None):
    """Applies a theme in one of its palettes (or the one of a mode), or the one in use again, with the user's picks on top (`picked`:
    those that they have just made). What they chose in GNOME's own Settings stays until another theme is put on, or this one once more by
    its name. Returns notes for the user (what could not be used and why); quiet leaves out what the user already knows (a theme without
    wallpapers)."""
    notes = []
    with alone():
        if broken := kept_apart():
            notes.append(say("kept_apart", file=broken))
        now = "" if theme_id else mode_now()                    # asked once: whoever presses GNOME's switch meanwhile is seen by the extension
        look, theme, chosen, seen = wanted(theme_id, palette, mode, now)
        left = Left(LEFT, not theme_id or (look["theme"] == theme["id"] and (bool(mode) or look["palette"] != chosen)), picked or ())
        look["theme"], look["palette"] = theme["id"], chosen
        use = effective(look, theme, seen)
        if gone := sum(1 for one in look["wallpapers"] if one and not os.path.isfile(one)):
            notes.append(say("pictures_gone", n=gone))
        # Everything is generated first, so a failing template changes nothing
        sheets = {"4.0": gtk4_css(theme, chosen), "3.0": gtk3_css(theme, seen)}
        terminal = terminal_palette(theme, chosen)
        cut = os.path.exists(APPLYING)
        write_if_changed(APPLYING, "")
        write_look(look)                                       # what is finished at the next login, if this is cut, is what was chosen
        notes += dress_apps(sheets, bool(theme_id))
        write_shell_css(theme, chosen, look["panels"] != "off")
        notes += dress_gnome(theme, seen, use, now, left)
        notes += hang_wallpapers(use["wallpapers"], left, quiet or bool(wallpapers_to_download(theme, seen)), cut)
        dress_terminal(theme, chosen, *terminal, left)
        from gi.repository import Gio
        Gio.Settings.sync()
        left.save()
        os.unlink(APPLYING)
        write_if_changed(MODE, f"{now or mode_of(theme, seen)}\n")
    if not getattr(HOLDS, "it", False) and (picked is None or picked & {*range(WALL_SLOTS)}):
        notes += bring_wallpapers()                            # who holds the look asks for them when it lets it go
    return notes


def dress_apps(sheets, asked):
    """The colours of the windows, for each version of GTK. Returns what could not be written: a gtk.css that is a link to a theme
    of the whole computer, or a folder that is not theirs. The rest of the look goes on without it."""
    notes = []
    for version, css in sheets.items():
        sheet, theirs = (os.path.join(CONFIG, f"gtk-{version}", name) for name in (f"{APP_ID}.css", "gtk.css"))
        try:
            if asked or not os.path.exists(sheet):             # who took the block out of gtk.css has it so until they apply a theme
                import_block(theirs)
            write_if_changed(sheet, css)                       # the last one: a cut between them does not pass for that
        except OSError as e:
            notes.append(say("css_kept", version=version[0], file=theirs, why=e.strerror))
    return notes


def dress_gnome(theme, pid, use, mode, left):
    """GNOME's settings for a palette and what is used with it: the mode (the one it is in, when `mode` says it), the accent, the icons,
    the cursor, the fonts and the window buttons; but for what the person put in one of them (`left`). Returns what could not be used."""
    notes = []
    accent = gnome_accent(theme, pid)
    yaru = GNOME_ACCENTS.get(accent, ("", ""))[1]
    scheme = mode or mode_of(theme, pid)
    interface = settings("org.gnome.desktop.interface")
    if interface:
        before = [interface.get_string("icon-theme"), interface.get_string("cursor-theme")]
        if not mode:
            interface.set_string("color-scheme", f"prefer-{scheme}")
        schema = interface.props.settings_schema
        if schema.has_key("accent-color") and accent in schema.get_key("accent-color").get_range().unpack()[1]:      # "brown" is only Ubuntu's
            left.put(interface, "accent-color", accent)
        yarus = interface.get_string("gtk-theme")              # Ubuntu's dark-style switch writes the icons with the same name: not the person
        gtk_theme = "Yaru" + (f"-{yaru}" if yaru else "") + ("-dark" if scheme == "dark" else "")
        if find_dir(gtk_theme, "themes"):
            left.put(interface, "gtk-theme", gtk_theme)
        # A pack that is not installed falls back to Yaru in the theme's accent, never to the
        # icons of the theme before
        icons = icon_theme(use["icons"], scheme, yaru)
        if not icons:
            notes.append(say("icons_yaru", name=use["icons"]))
            icons = icon_theme("Yaru", scheme, yaru)
        if icons:
            icons = left.put(interface, "icon-theme", coloured_folders(icons, folder_colour(theme, pid), before[0]), (yarus,)).split("-kinobu-")[0]
        cursor = use["cursor"]
        if not find_dir(cursor, "icons"):
            notes.append(say("cursor_yaru", name=cursor))
            cursor = "Yaru"
        if find_dir(cursor, "icons"):
            cursor = left.put(interface, "cursor-theme", cursor)
        link_into_home(icons, cursor, before)
        default_cursor(cursor)
        notes += set_fonts(interface, use, left)
    wm = settings("org.gnome.desktop.wm.preferences")
    if wm and theme.get("button_layout"):
        left.put(wm, "button-layout", theme["button_layout"])
    elif wm:
        left.take_back(wm, "button-layout")                    # that of the theme before
    return notes


def set_fonts(interface, use, left):
    """The fonts: the pick, or the theme's, or GNOME's own (a theme without fonts resets them). Returns those not installed."""
    notes = []
    families = {one.casefold() for one in font_families()} if use["interface_font"] or use["monospace_font"] else set()
    for value, keys in ((use["interface_font"], ("font-name", "document-font-name")),
                        (use["monospace_font"], ("monospace-font-name",))):
        if value and not font_can_be_read(value):              # written by hand in look.toml
            notes.append(say("font_size_kept", name=value, least=FONT_SIZES[0], most=FONT_SIZES[1]))
            value = ""
        elif value and font_family(value).casefold() not in families:
            notes.append(say("font_kept", name=font_family(value)))
            value = ""
        for key in keys:
            left.put(interface, key, value or None)
    return notes


def hang_wallpapers(pictures, left, quiet, cut=False):
    """The four wallpapers ("": the one that there is), one per workspace and repeated in order on more; the first is also the desktop of
    both modes and the lock screen. Those that the person put on a workspace stay. Returns what has to be told."""
    from gi.repository import GLib
    background = settings("org.gnome.desktop.background")
    # GNOME reads an address, where some signs of a name (#, %, ?) mean something else
    four = [GLib.filename_to_uri(one, None) if one else "" for one in pictures]
    if not background:
        return []
    notes = [] if quiet or any(four) else [say("no_wallpapers")]
    uris = [four[i % WALL_SLOTS] for i in range(EXTENSION_SLOTS)]
    per_workspace = wallpapers_of_each()
    if not per_workspace:
        first_wallpaper(background, uris[0], left)
        return notes
    old = per_workspace.get_strv(EACH_WALLPAPER)
    uris = left.each(per_workspace.props.path + EACH_WALLPAPER, old, uris)
    if uris == [*old, *[""] * EXTENSION_SLOTS][:EXTENSION_SLOTS] and background.get_string("picture-uri") in uris and not cut:
        lock_screen(uris[0], left)                             # the same: it is not turned off for nothing
        return notes
    with PausedExtension(WALLPAPERS_EXTENSION[0], cut) as paused:       # off while the wallpapers change
        per_workspace.set_strv(EACH_WALLPAPER, uris)
        first_wallpaper(background, uris[0], left, old)
    if paused.paused:
        notes.append(say("extension_off"))
    return notes


def first_wallpaper(background, uri, left, each=()):
    """The first workspace's is also the lock screen's, and the desktop's without the extension, which puts there that of each one (`each`)."""
    for key in PICTURE_KEYS:
        if uri:
            left.put(background, key, uri, each)
        else:
            left.leave(background, key)
    if uri:
        seen_at_all(background, left)
    lock_screen(uri, left)


def seen_at_all(place, left):
    """Who had a plain colour behind (GNOME Tweaks) would not see the theme's picture; how it fills the screen is theirs."""
    way = place.get_string("picture-options")
    left.put(place, "picture-options", "zoom" if way == "none" else way)


def lock_screen(uri, left):
    """Its picture."""
    screensaver = settings("org.gnome.desktop.screensaver")
    if screensaver and uri:
        left.put(screensaver, "picture-uri", uri)
        seen_at_all(screensaver, left)
    elif screensaver:
        left.leave(screensaver, "picture-uri")


def dress_terminal(theme, pid, palette, palette_file, left):
    """The accent of Kinobu's own output (fastfetch, the installer), then the palette of every Ptyxis profile."""
    for mode, line in terminal_accents(theme, pid).items():
        write_if_changed(TERMINAL_ACCENT.format(mode=mode), line + "\n")
    if not palette:
        return
    write_if_changed(os.path.join(PTYXIS_PALETTES, f"{palette}.palette"), palette_file)
    ptyxis = settings("org.gnome.Ptyxis")
    if not ptyxis:
        return
    from gi.repository import Gio
    # Ptyxis is always dark by default: let it follow the palette's mode (and the
    # quick settings dark-style switch)
    left.put(ptyxis, "interface-style", "system")
    uuids = ptyxis.get_strv("profile-uuids")
    if not uuids:   # Ptyxis makes its default profile on first start: make it now
        import uuid
        uuids = [uuid.uuid4().hex]
        ptyxis.set_strv("profile-uuids", uuids)
        ptyxis.set_string("default-profile-uuid", uuids[0])
    for one in uuids:
        left.put(Gio.Settings.new_with_path("org.gnome.Ptyxis.Profile", f"/org/gnome/Ptyxis/Profiles/{one}/"), "palette", palette)


# --- Command line -----------------------------------------------------------------------------
# --- Leaving Kinobu -----------------------------------------------------------------------------
def own_files():
    """What the user made or chose themselves inside Kinobu's folders: their themes, wallpapers and sounds."""
    factory = set()
    for name in sorted(os.listdir(SYSTEM_THEMES)):
        try:
            theme = tomllib.loads(read(os.path.join(SYSTEM_THEMES, name, "theme.toml")))
        except (OSError, tomllib.TOMLDecodeError):
            continue
        factory.update(f"wallhaven-{w}" for mode in MODES for w in theme_wallhaven(theme, mode))
    themes = [os.path.join(USER_THEMES, d) for d in files_in(USER_THEMES) if os.path.isdir(os.path.join(USER_THEMES, d))]
    pictures = [os.path.join(WALLPAPERS_DIR, f) for f in files_in(WALLPAPERS_DIR) if os.path.splitext(f)[0] not in factory]
    sounds = [os.path.join(OWN_SOUNDS, which, f) for which in SOUND_KEYS for f in files_in(os.path.join(OWN_SOUNDS, which))]
    return themes + pictures + sounds


def files_in(folder):
    """The names in a folder, in order ([] when there is none)."""
    try:
        return sorted(os.listdir(folder))
    except OSError:
        return []


def remove_files():
    """Takes out the files of the look that are outside Kinobu's own folders: the CSS, the links in the home
    folder, the coloured folders and the terminal's palettes. GNOME's settings are not touched, and what is
    the user's stays as it is."""
    import shutil
    for version in ("gtk-4.0", "gtk-3.0"):
        unlink(os.path.join(CONFIG, version, f"{APP_ID}.css"))
        without_import(os.path.join(CONFIG, version, "gtk.css"))
    icons, home_icons = os.path.join(DATA, "icons"), os.path.join(HOME, ".icons")
    for record, folder in ((LINKS_FILE, icons), (CURSOR_LINKS_FILE, home_icons)):
        for name in read(record).splitlines() if os.path.isfile(record) else []:
            link = os.path.join(folder, name.strip())
            if os.path.dirname(link) == folder and os.path.islink(link):
                os.unlink(link)
    default = os.path.join(home_icons, "default", "index.theme")
    if os.path.isfile(default) and CURSOR_MARK in read(default):
        os.unlink(default)
    for name in files_in(icons):
        if ours(os.path.join(icons, name)) and not os.path.islink(os.path.join(icons, name)):
            shutil.rmtree(os.path.join(icons, name))
    for name in files_in(PTYXIS_PALETTES):
        if name.startswith(f"{APP_ID}-") and name.endswith(".palette"):
            unlink(os.path.join(PTYXIS_PALETTES, name))
    for folder in (os.path.dirname(default), home_icons, PTYXIS_PALETTES):
        if os.path.isdir(folder) and not os.path.islink(folder) and not os.listdir(folder):
            os.rmdir(folder)


def unlink(path):
    """Removes a file, when it is there."""
    if os.path.lexists(path):
        os.unlink(path)


def without_import(gtk_css):
    """Takes Kinobu's block out of gtk.css, with the blank line import_block() put before it; the file goes
    when nothing else is in it, unless it is a link to where the person keeps it."""
    if not os.path.isfile(gtk_css) or BEGIN not in (text := read(gtk_css)):
        return
    text = re.sub(r"(\A|\n)\n*" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", r"\1", text, flags=re.S)
    if text.strip() or os.path.islink(gtk_css):
        write_if_changed(gtk_css, text)
    else:
        os.unlink(gtk_css)


def typed(picture):
    """A picture as somebody writes it in the terminal: whole, an address as it is, "" for the theme's."""
    return "" if picture in (None, "", "theme") else picture if "://" in picture else os.path.abspath(os.path.expanduser(picture))


def main(argv):
    parser = argparse.ArgumentParser(prog="kinobu-theme", description="Kinobu's themes")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="the themes, the active one marked")
    sub.add_parser("current", help="the active theme, palette and mode")
    p = sub.add_parser("set", help="apply a theme")
    p.add_argument("theme")
    p.add_argument("--palette", help="one of its palettes (kinobu-theme list)")
    p.add_argument("--mode", choices=MODES,
                   help="its palette for this mode (the one in use, or its pair)")
    p = sub.add_parser("validate", help="check themes (all when none is named)")
    p.add_argument("--strict", action="store_true", help="also fail on contrast below Kinobu's bar")
    p.add_argument("themes", nargs="*")
    sub.add_parser("refresh", help="write the active theme again (after an update)")
    p = sub.add_parser("new", help="your own copy of a theme, to change its colours")
    p.add_argument("name", help="the new theme's name")
    p.add_argument("--from", dest="source", default="kinobu", help="the theme to copy (kinobu)")
    p = sub.add_parser("colour", help="change colours of a palette of your own theme")
    p.add_argument("theme")
    p.add_argument("palette")
    p.add_argument("colours", nargs="+", metavar="KEY=#RRGGBB", help=", ".join(COLOURS))
    p = sub.add_parser("buttons", help="the window buttons of your own theme on the left or the right")
    p.add_argument("theme")
    p.add_argument("side", choices=tuple(BUTTON_LAYOUTS))
    p = sub.add_parser("delete", help="send your own theme to the Trash")
    p.add_argument("theme")
    p = sub.add_parser("pick", help="your own icons, cursor, fonts or wallpaper over the theme's "
                       "('theme' goes back to the theme's), and the login and logout sounds")
    p.add_argument("what", choices=("icons", "cursor", "interface-font", "monospace-font", "wallpaper",
                                     "wallpapers", "login-sound", "logout-sound", "panels"))
    p.add_argument("value", help="a name, a font like 'Inter 11', for a wallpaper: N PATH (1-4), "
                   "for wallpapers: PATH on all four, for a sound: kinobu, off or an audio FILE, for "
                   "GNOME's panels: theme (its colours) or off")
    p.add_argument("path", nargs="?")
    p = sub.add_parser("sound", help="the file to play when the session starts or ends (none when off)")
    p.add_argument("which", choices=tuple(SOUND_KEYS))
    sub.add_parser("packs", help="the icon packs and cursors installed, by the name that pick wants")
    sub.add_parser("look", help="your look: the theme and what you picked")
    sub.add_parser("own", help="your own themes, wallpapers and sounds: the files")
    sub.add_parser("remove", help="take the look's files out of your folders (kinobu remove uses it)")
    p = sub.add_parser("css", help="print the GTK CSS a theme makes")
    p.add_argument("theme")
    p.add_argument("--palette")
    p.add_argument("--gtk3", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.command == "list":
            active, palette = current()
            for t in load_all(lambda why: print(f"✘ {why}")):
                mark = "●" if t["id"] == active else " "
                own = " (yours)" if t["own"] else ""
                names = ", ".join(("●" if t["id"] == active and p == palette else "") + f"{p} ({mode_of(t, p)})"
                                  for p in t["palettes"])
                print(f"{mark} {t['id']:<14} {t.get('name', t['id'])}{own} · {names}")
        elif args.command == "current":
            (active, palette), mode = current(), None
            if active and palette:
                try:
                    mode = mode_of(load(active), palette)
                except (ThemeError, KeyError):
                    pass
            print("\t".join((active, palette or "-", mode or "-")) if active else "none")        # the folder of a theme may have a space
        elif args.command in ("set", "refresh"):
            if args.command == "refresh" and not look_to_change()["theme"]:
                print("No theme applied yet")
                return 0
            for note in apply(args.theme, args.palette, args.mode) if args.command == "set" else apply():
                print(f"· {note}")
            theme_id, palette = current()
            theme = load(theme_id)
            print(f"✔ {theme.get('name', theme_id)} ({palette_name(theme, palette)}) applied. "
                  "Open apps take it when they open again.")
        elif args.command == "validate":
            bad = 0
            for theme_id in args.themes or theme_ids():
                try:
                    theme = load(theme_id)
                    problems = validate(theme)
                    notes = quality(theme) if not problems else []
                except ThemeError as e:
                    problems, notes = [str(e)], []
                failed = bool(problems) or (args.strict and bool(notes))
                bad += failed
                print(("✘ " if failed else "✔ ") + theme_id + "".join(f"\n    {p}" for p in problems)
                      + "".join(f"\n    ! {n}" for n in notes))
            return 1 if bad else 0
        elif args.command == "new":
            theme_id = new_theme(args.source, args.name)
            print(f"✔ {theme_id}: {os.path.join(USER_THEMES, theme_id, 'theme.toml')}")
        elif args.command == "colour":
            if odd := [c for c in args.colours if "=" not in c]:
                raise ThemeError(f"{odd[0]}: a colour is written as accent=#D08770")
            for note in set_colours(args.theme, args.palette, dict(c.split("=", 1) for c in args.colours)):
                print(f"· {note}")
            print("✔ Done (kinobu-theme refresh shows it when it is the theme in use)")
        elif args.command == "buttons":
            set_buttons(args.theme, args.side)
            print("✔ Done (kinobu-theme refresh shows it when it is the theme in use)")
        elif args.command == "delete":
            delete_theme(args.theme)
            print("✔ In the Trash")
        elif args.command == "pick":
            value = "" if args.value == "theme" else args.value
            if args.what == "panels" and value not in ("", "off"):
                raise ThemeError("GNOME's panels are theme or off")
            if args.what in ("login-sound", "logout-sound"):
                notes = pick_sound(args.what.split("-")[0], args.value)
            elif args.what == "wallpaper":
                if not args.value.isdigit():
                    raise ThemeError("wallpaper needs a workspace number: pick wallpaper 2 ~/picture.jpg")
                if not 1 <= int(args.value) <= WALL_SLOTS:
                    raise ThemeError(f"there are {WALL_SLOTS} wallpapers: 1 to {WALL_SLOTS}")
                notes = pick(wallpaper=(int(args.value) - 1, typed(args.path)))
            elif args.what == "wallpapers":
                notes = pick(wallpaper_everywhere=typed(args.value))
            else:
                notes = pick(**{args.what.replace("-", "_"): value})
            for note in notes:
                print(f"· {note}")
            print("✔ Done")
        elif args.command == "sound":
            print(sound_file(args.which))
        elif args.command == "packs":
            for what, there in (("Icons", icon_families()), ("Cursors", cursor_themes())):
                print(f"{what}:")
                for pack, name in there:           # what `pick` wants is first
                    print(unseen.without(f"  {pack}" + (f"  ({name})" if name != pack else "")))
        elif args.command == "look":
            print(read(LOOK_FILE) if os.path.isfile(LOOK_FILE) else "No look chosen yet")
        elif args.command == "own":
            print("".join(f"{path}\n" for path in own_files()), end="")
        elif args.command == "remove":
            remove_files()
        elif args.command == "css":
            theme = load(args.theme)
            pid = resolve(theme, args.palette)
            print(gtk3_css(theme, pid) if args.gtk3 else gtk4_css(theme, pid))
    except ThemeError as e:
        print(f"✘ {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"✘ {e.filename or 'a file'}: {e.strerror or e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
