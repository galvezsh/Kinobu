"""The theme's colours for GNOME's own panels: the top bar, the calendar with the notifications and
the quick settings (the dialogs share their buttons, so they follow too).

GNOME's style sheet is read as it is installed, and only its colours are written again, in the same
rules: its greys become the same step between the theme's background and its text, its accent the
theme's. No size, shape or spacing is touched, and nothing of GNOME's is changed: Kinobu's extension
(files/extension) loads the result on top, and without it GNOME is GNOME again."""

import json
import os
import re

MODE_FILE = "/usr/share/gnome-shell/modes/ubuntu.json"
DATA = "/usr/share/gnome-shell"
# The parts that take the theme's colours; a selector that names anything of NOT_OURS is left alone
OURS = re.compile(r"#panel|\.panel-|\.popup-|\.quick-|\.calendar|\.datemenu|\.message|\.notification|\.events-|"
                  r"\.world-clocks|\.weather-|\.background-app|\.device-|\.slider|\.toggle-switch|\.check-box|"
                  r"\.button|\.icon-button|\.modal-dialog|\.dialog-|\.workspace-dot|\.dnd-")
NOT_OURS = re.compile(r"login|unlock|screenshot|#dash|\.dash|dashtodock|keyboard|:overview|search|\.lg-|#LookingGlass|"
                      r"screen-(recording|sharing)|switcher|\.osd|magnifier|\.app-folder|\.tile")
COLOUR_PROPERTY = re.compile(r"^(color|background|background-color|background-gradient-(start|end)|border(-[a-z]+)?|"
                             r"border-color|box-shadow|-slider-[a-z-]*color|-barlevel-[a-z-]*color|-arrow-[a-z-]*color)$")
NOT_COLOUR = re.compile(r"radius|width|spacing|image")
LITERAL = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\([^()]*\)|\bwhite\b|\bblack\b")


def installed(dark: bool) -> str:
    """GNOME's style sheet on this computer for a mode, "" when it is not where Ubuntu has it."""
    from gi.repository import Gio, GLib
    try:
        with open(MODE_FILE, encoding="utf-8") as f:
            mode = json.load(f)
        resource = Gio.Resource.load(os.path.join(DATA, mode["themeResourceName"]))
    except (OSError, ValueError, KeyError, GLib.Error):
        return ""
    name = mode.get("stylesheetName", "gnome-shell.css")
    for candidate in (name.replace(".css", "-dark.css" if dark else "-light.css"), name):
        try:
            return resource.lookup_data(f"/org/gnome/shell/theme/{candidate}", 0).get_data().decode()
        except GLib.Error:
            continue
    return ""


def rules(css: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """(selector, [(property, value)]) in order; the sheet has no nested blocks."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = []
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        pairs = [tuple(" ".join(part.split()) for part in line.split(":", 1)) for line in body.split(";") if ":" in line]
        out.append((" ".join(selector.split()), pairs))
    return out


def channels(literal: str) -> tuple[float, float, float, float] | None:
    """A CSS colour as red, green, blue (0–255) and alpha."""
    literal = {"white": "#ffffff", "black": "#000000"}.get(literal, literal)
    if literal.startswith("#"):
        digits = literal[1:] if len(literal) == 7 else "".join(c * 2 for c in literal[1:])
        return (*(int(digits[i:i + 2], 16) for i in (0, 2, 4)), 1.0)
    numbers = [n.strip() for n in literal[literal.index("(") + 1:-1].split(",")]
    try:
        values = [float(n) for n in numbers]
    except ValueError:
        return None
    return (*values[:3], values[3] if len(values) == 4 else 1.0) if len(values) in (3, 4) else None


def recolour(css: str, colours: dict[str, str]) -> str:
    """The colour rules of GNOME's sheet for its panels, in the theme's colours. "" when the sheet is
    not the one this knows how to read: GNOME's own look is better than half a theme."""
    sheet = rules(css)
    first = {}
    for selector, pairs in sheet:
        for part in selector.split(","):
            for name, value in pairs:
                first.setdefault((part.strip(), name), value)
    surface = channels(first.get((".popup-menu-content", "background-color"), "") or "x()")
    text = channels(first.get((".message", "color"), "") or "x()")
    if not surface or not text:
        return ""
    back, fore = channels(colours["background"])[:3], channels(colours["foreground"])[:3]
    # Greys are steps from a surface to its text. The bar is black with white text in GNOME's light
    # style too, so it has a frame of its own.
    frames = {False: (sum(surface[:3]) / 3, sum(text[:3]) / 3), True: (0.0, 255.0)}

    def themed(value: str, bar: bool) -> str:
        """A value with GNOME's greys as the theme's; a real colour (a red warning) stays."""
        base, ink = frames[bar]
        edge = 0.0 if base < ink else 255.0              # beyond the surface: black or white

        def theirs(match: re.Match) -> str:
            """One colour."""
            colour = channels(match.group(0))
            if colour is None or max(colour[:3]) - min(colour[:3]) > 8:
                return match.group(0)
            grey, alpha = sum(colour[:3]) / 3, colour[3]
            if alpha < 1 and grey < 1:
                return match.group(0)                    # a shadow
            step = (grey - base) / (ink - base)
            towards, amount = (fore, step) if step >= 0 else ((edge,) * 3, (grey - base) / (edge - base or 1.0))
            r, g, b = (round(x + (y - x) * min(amount, 1.0)) for x, y in zip(back, towards, strict=True))
            return f"rgba({r}, {g}, {b}, {alpha:g})" if alpha < 1 else f"#{r:02x}{g:02x}{b:02x}"
        return LITERAL.sub(theirs, value)

    def lines(pairs: list[tuple[str, str]], bar: bool, on_accent: bool, flat: bool) -> list[str]:
        """The declarations of one rule; text on the accent takes the colour that reads on it, and a flat
        button, the same colour as its panel, is see-through (the panel may be glass)."""
        done = []
        for name, value in pairs:
            see_through = flat and LITERAL.fullmatch(value) and channels(value) == surface
            value = "transparent" if see_through else themed(value, bar)
            if name == "color" and on_accent:
                value = colours["accent_fg"] + (" !important" if "!important" in value else "")
            value = value.replace("-st-accent-fg-color", colours["accent_fg"])
            done.append(f"  {name}: {value.replace('-st-accent-color', colours['accent'])};")
        return done

    out = []
    for selector, pairs in sheet:
        ours = [s.strip() for s in selector.split(",") if OURS.search(s) and not NOT_OURS.search(s)]
        kept = [(n, v) for n, v in pairs if COLOUR_PROPERTY.match(n) and not NOT_COLOUR.search(n)]
        if not ours or not kept:
            continue
        on_accent = any(n.startswith("background") and "-st-accent-color" in v and "st-mix" not in v for n, v in kept)
        flat = any(".flat" in s for s in ours)
        for bar in (True, False):
            parts = [p for p in ours if ("#panel" in p) == bar]
            if parts:
                out.append(",\n".join(parts) + " {\n" + "\n".join(lines(kept, bar, on_accent, flat)) + "\n}")
    return "\n".join(out)
