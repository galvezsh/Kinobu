"""Colours: mixing them, how well one reads on another, and the nearest of GNOME's accents."""

MODES = ("dark", "light")
# What a good palette reads like (WCAG ratios): text on every surface, secondary text, and the
# accent against the window. validate --strict holds the factory themes to them.
QUALITY = {"text": 7.0, "muted": 4.5, "accent": 3.0}
COLOURS = ("accent", "background", "view", "sidebar", "card", "foreground", "muted",
           "success", "warning", "error")
# GNOME's accents and the Yaru variant Ubuntu pairs with each ("" is plain Yaru)
GNOME_ACCENTS = {
    "blue": ("#3584E4", "blue"), "teal": ("#2190A4", "prussiangreen"),
    "green": ("#3A944A", "olive"), "yellow": ("#C88800", "yellow"),
    "orange": ("#ED5B00", ""), "red": ("#E62D42", "red"), "pink": ("#D56199", "magenta"),
    "purple": ("#9141AC", "purple"), "slate": ("#6F8396", "sage"),
    "brown": ("#B5835A", "wartybrown"),
}


def rgb(hex_colour):
    """"#RRGGBB" as three numbers from 0 to 1."""
    h = hex_colour.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def to_hex(c):
    """Three numbers from 0 to 1 as "#RRGGBB"."""
    return "#" + "".join(f"{round(max(0, min(1, v)) * 255):02X}" for v in c)


def mix(a, b, amount):
    """a mixed with amount (0-1) of b."""
    ca, cb = rgb(a), rgb(b)
    return to_hex(tuple(x + (y - x) * amount for x, y in zip(ca, cb, strict=True)))


def linear(v):
    """How much light one of the three numbers of a colour gives (sRGB)."""
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def luminance(hex_colour):
    """How light a colour is, from 0 to 1 (WCAG)."""
    r, g, b = (linear(v) for v in rgb(hex_colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """How well a colour is read over another, from 1 to 21 (WCAG)."""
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
    r, g, b = (linear(v) for v in rgb(hex_colour))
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
    return min(choices, key=lambda k: sum(w * (p - q) ** 2 for w, p, q in zip(weights, x, oklab(choices[k]), strict=True)))


def nearest_accent(hex_colour):
    """The accent of GNOME's that looks most like it."""
    return nearest(hex_colour, {k: v[0] for k, v in GNOME_ACCENTS.items()})
