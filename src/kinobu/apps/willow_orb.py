"""Willow's orb: the shape that moves with the assistant's state and with the voice."""
import colorsys
import math
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Gdk, Graphene, Gsk, Gtk  # noqa: E402


def rgba(rgb, a):
    """A colour, for GTK."""
    color = Gdk.RGBA()
    color.red, color.green, color.blue, color.alpha = *rgb, a
    return color


def stops(*pairs):
    """The colours of a gradient, each in its place."""
    out = []
    for offset, color in pairs:
        stop = Gsk.ColorStop()
        stop.offset, stop.color = offset, color
        out.append(stop)
    return out


def point(x, y):
    """A point, for GTK."""
    return Graphene.Point().init(x, y)


def square(cx, cy, r):
    """The square round a circle, for GTK."""
    return Graphene.Rect().init(cx - r, cy - r, 2 * r, 2 * r)


def shift(rgb, hue=0.0, light=0.0, sat=1.0):
    """A colour with another hue, light or strength."""
    h, l, s = colorsys.rgb_to_hls(*rgb)
    return colorsys.hls_to_rgb((h + hue) % 1, min(max(l + light, 0), 1), min(s * sat, 1))


def blob(cx, cy, radius, amp, phase, seed):
    """Closed wobbly shape: a circle whose radius waves with three slow harmonics."""
    builder = Gsk.PathBuilder.new()
    for i in range(97):
        a = 2 * math.pi * i / 96
        wave_ = (0.55 * math.sin(2 * a + phase * 1.3 + seed) + 0.30 * math.sin(3 * a - phase * 1.7 + seed * 2)
                 + 0.15 * math.sin(5 * a + phase * 2.3 + seed * 3))
        r = radius * (1 + amp * wave_)
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        if i == 0:
            builder.move_to(x, y)
        else:
            builder.line_to(x, y)
    builder.close()
    return builder.to_path()


# How each state moves the orb: size, wobble, speed, how much the sound level counts, swirl
STYLE = {
    "listening": (0.95, 0.05, 1.0, 0.18, 0.0),
    "writing":   (0.84, 0.04, 3.0, 0.00, 0.0),
    "thinking":  (0.88, 0.10, 2.2, 0.00, 0.14),
    "looking":   (0.88, 0.10, 2.2, 0.00, 0.14),
    "doing":     (0.88, 0.10, 2.2, 0.00, 0.14),
    "speaking":  (0.95, 0.07, 1.4, 0.24, 0.0),
    "asking":    (0.95, 0.05, 1.0, 0.18, 0.0),
    "paused":    (0.80, 0.02, 0.3, 0.00, 0.0),
    "muted":     (0.80, 0.02, 0.3, 0.00, 0.0),
}


CALM = 0.03                                    # seconds between two frames of the orb at rest: 30 in a second
QUIET = 0.06                                   # a level that the wave does not show either


class Sphere(Gtk.Widget):
    """A soft, living orb: three translucent layers in the accent colour and its neighbours
    that wobble and swirl with the assistant's state and with the voice (the person's, or its own)."""

    def __init__(self, size):
        """Listening, and with no voice yet."""
        super().__init__(width_request=size, height_request=size)
        self.state, self.level, self.shown, self.phase = "listening", 0.0, 0.0, 0.0
        self.last = time.monotonic()
        self.style = list(STYLE["listening"])

    def follow(self, level):
        """One more frame, with the voice as loud as this. Each one that is drawn costs the same, however little moves in it, and
        with nobody speaking the outline goes 1 px in a second: half of them are enough."""
        self.level = level
        if not self.calm() or time.monotonic() - self.last > CALM:
            self.queue_draw()

    def calm(self):
        """Nothing under way, nobody heard, and it has come to rest."""
        return (self.state in ("listening", "paused", "muted") and max(self.level, self.shown) < QUIET
                and all(abs(cur - goal) < 0.002 for cur, goal in zip(self.style, STYLE[self.state], strict=True)))

    def accent(self):
        """The accent of the theme, which its CSS gives to the orb as the colour of its text."""
        c = self.get_color()
        return c.red, c.green, c.blue

    def do_snapshot(self, snap):
        """One moment of it: each value goes a little towards the ones of its state."""
        now = time.monotonic()
        dt, self.last = min(now - self.last, 0.1), now
        self.style = [cur + (goal - cur) * 0.08 for cur, goal in zip(self.style, STYLE[self.state])]
        size, wobble, speed, react, swirl = self.style
        self.shown += (self.level - self.shown) * 0.25
        self.phase += dt * speed
        w, h = self.get_width(), self.get_height()
        cx, cy = w / 2, h / 2
        radius = min(w, h) * 0.30 * (size + react * self.shown)
        amp = wobble + react * 0.8 * self.shown
        accent = self.accent()
        if self.state in ("paused", "muted"):
            accent = shift(accent, sat=0.15)
        fade = 0.45 if self.state in ("paused", "muted") else 1.0

        halo = radius * 1.7                                   # soft light around the orb
        snap.append_radial_gradient(square(cx, cy, halo), point(cx, cy), halo, halo, 0.35, 1,
                                    stops((0, rgba(accent, 0.28 * fade)), (1, rgba(accent, 0))))
        if self.state in ("speaking", "asking"):                # rings leaving the orb
            for k in range(2):
                p = (self.phase * 0.5 + k / 2) % 1
                snap.append_stroke(blob(cx, cy, radius * (1.08 + 0.5 * p), amp * 0.5, self.phase, k),
                                   Gsk.Stroke.new(1.5), rgba(accent, 0.30 * (1 - p)))

        layers = ((shift(accent, hue=0.10, light=0.05), 0.55, 1.00, 0.0),
                  (shift(accent, hue=-0.09, light=0.02), 0.55, 0.96, 2.1),
                  (shift(accent, light=0.08), 0.75, 0.86, 4.2))
        for i, (color, alpha, scale, seed) in enumerate(layers):
            angle = self.phase * (0.6 + i * 0.25) + seed
            ox = cx + radius * swirl * math.cos(angle)
            oy = cy + radius * swirl * math.sin(angle)
            r = radius * scale
            snap.push_fill(blob(ox, oy, r, amp, self.phase + seed, seed), Gsk.FillRule.WINDING)
            snap.append_radial_gradient(square(ox, oy, r * 1.4), point(ox - r * 0.25, oy - r * 0.3),
                                        r * 1.3, r * 1.3, 0, 1,
                                        stops((0, rgba(shift(color, light=0.22), alpha * fade)),
                                              (0.6, rgba(color, alpha * 0.85 * fade)),
                                              (1, rgba(shift(color, light=-0.12), alpha * 0.55 * fade))))
            snap.pop()
        glint = radius * 0.55                                 # a gentle light inside, not a hard shine
        gx, gy = cx - radius * 0.22, cy - radius * 0.28
        snap.append_radial_gradient(square(gx, gy, glint), point(gx, gy), glint, glint, 0, 1,
                                    stops((0, rgba((1, 1, 1), 0.22 * fade)), (1, rgba((1, 1, 1), 0))))
