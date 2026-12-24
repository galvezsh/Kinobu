"""The terminal's palette (Ptyxis) and the accent of what Kinobu writes in it."""

import configparser
import os
import re
import subprocess

from kinobu.look.base import APP_ID, DATA, STATE, settings, write_if_changed
from kinobu.look.colours import MODES, legible, mix, rgb
from kinobu.look.themes import mode_of, pair_of

PTYXIS_PALETTES = os.path.join(DATA, "org.gnome.Ptyxis", "palettes")
# The ANSI colours that carry text in a terminal (red to cyan, normal and bright); black and white
# are meant to sit near the background or the text, so they are left as they are.
ANSI_TEXT = [f"Color{i}" for i in (*range(1, 7), *range(9, 15))]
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
