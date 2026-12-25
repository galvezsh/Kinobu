"""What the look's page draws: a theme's preview from its colours, the wallpapers small, and an icon pack's cursors."""

from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gsk, Gtk  # noqa: E402

from kinobu import look as engine  # noqa: E402
from kinobu.apps.seasons_parts import black, box, point, rgba, rounded_box  # noqa: E402


class Painter:
    """Shapes on a GtkSnapshot (no cairo needed)."""

    def __init__(self, snapshot, widget):
        """What is drawn on, and the widget it is for."""
        self.s, self.widget = snapshot, widget

    def rect(self, x, y, w, h, colour, radius=0):
        """A filled rectangle, with round corners if it is told."""
        if radius:
            self.s.push_rounded_clip(rounded_box(x, y, w, h, radius))
        self.s.append_color(colour, box(x, y, w, h))
        if radius:
            self.s.pop()

    def circle(self, cx, cy, r, colour):
        """A filled circle."""
        self.rect(cx - r, cy - r, 2 * r, 2 * r, colour, r)

    def ring(self, cx, cy, r, width, colour):
        """A circle's line."""
        self.s.append_border(rounded_box(cx - r, cy - r, 2 * r, 2 * r, r), [width] * 4, [colour] * 4)

    def gradient(self, x, y, w, h, start, end):
        """A rectangle from one colour to another, from top to bottom."""
        stops = []
        for offset, colour in ((0.0, start), (1.0, end)):
            stop = Gsk.ColorStop()
            stop.offset, stop.color = offset, colour
            stops.append(stop)
        self.s.append_linear_gradient(box(x, y, w, h), point(x, y), point(x + w, y + h), stops)

    def texture(self, texture, x, y, w, h):
        """A picture."""
        self.s.append_texture(texture, box(x, y, w, h))

    def clip(self, x, y, w, h, radius):
        """From now on, only inside of this."""
        self.s.push_rounded_clip(rounded_box(x, y, w, h, radius))

    def unclip(self):
        """The end of the last clip."""
        self.s.pop()


class Look:
    """What a preview needs from a theme and palette: its colours, terminal and wallpaper."""
    _terminals = {}

    def __init__(self, theme, palette):
        """The colours of a theme in one of its palettes, and those of its terminal."""
        self.theme, self.palette = theme, palette
        self.mode = engine.mode_of(theme, palette)
        self.c = engine.colours_for(theme, palette)
        key = (theme["id"], palette)
        if key not in Look._terminals:
            Look._terminals[key] = engine.terminal_colours(theme, palette)
        self.term = Look._terminals[key]
        self.wallpaper = next(filter(None, engine.backgrounds(theme, self.mode)), None)
        self.left_buttons = theme.get("button_layout", "").startswith("close")

    def ansi(self, n, fallback):
        """One of the 16 colours of the terminal."""
        return self.term.get(f"Color{n}", fallback)


WIDEST = 1024                                  # a card at twice its size: a photo of 4K takes 33 MB, and 35 ms to be read


def smaller(path):
    """A picture as a card draws it: the way up that its camera says, and no larger than it is seen."""
    picture = GdkPixbuf.Pixbuf.new_from_file(path)
    up = picture.get_option("orientation")
    if (most := max(picture.get_width(), picture.get_height())) > WIDEST:
        picture = picture.scale_simple(max(1, picture.get_width() * WIDEST // most), max(1, picture.get_height() * WIDEST // most),
                                       GdkPixbuf.InterpType.BILINEAR)
        if up:                                 # what is made smaller forgets it
            picture.set_option("orientation", up)
    picture = picture.apply_embedded_orientation() or picture
    kind = Gdk.MemoryFormat.R8G8B8A8 if picture.get_has_alpha() else Gdk.MemoryFormat.R8G8B8
    return Gdk.MemoryTexture.new(picture.get_width(), picture.get_height(), kind, picture.read_pixel_bytes(), picture.get_rowstride())


class Pictures:
    """The wallpapers that the cards draw, read apart from the window: a card is drawn without its own, and again when it comes."""

    def __init__(self):
        """None yet, and two readers."""
        self.there, self.waiting, self.readers = {}, {}, ThreadPoolExecutor(2)

    def get(self, path, widget):
        """The picture for a widget, or None: it has not come yet, or it cannot be read."""
        if path in self.there:
            return self.there[path]
        if path not in self.waiting:
            self.waiting[path] = set()
            self.readers.submit(self.read, path)
        self.waiting[path].add(widget)
        return None

    def read(self, path):
        """In a thread of its own."""
        texture = None
        try:
            texture = smaller(path)
        except GLib.Error:                     # it is broken, or it is gone
            pass
        finally:
            GLib.idle_add(self.came, path, texture)

    def came(self, path, texture):
        """Who was waiting for it is drawn again."""
        self.there[path] = texture
        for widget in self.waiting.pop(path):
            widget.queue_draw()


PICTURES = Pictures()


def draw_wallpaper(look, p, w, h):
    """The theme's wallpaper, or the rings of the tree on a soft gradient of its colours."""
    c = look.c
    texture = PICTURES.get(look.wallpaper, p.widget) if look.wallpaper else None
    if texture:
        p.texture(texture, 0, 0, w, h)
    else:
        p.gradient(0, 0, w, h, rgba(engine.mix(c["view"], c["accent"], 0.30)),
                   rgba(engine.mix(c["view"], look.ansi(5, c["accent"]), 0.18)))
        cx, cy = w * 0.82, h * 0.30
        for i in range(1, 9):
            p.ring(cx, cy, i * w * 0.07, w * 0.012, rgba(c["foreground"], 0.06 if i % 2 else 0.035))
        p.circle(cx, cy, w * 0.025, rgba(c["accent"], 0.55))


def draw_preview(look, p, w, h):
    """A small desktop in the theme: wallpaper, top bar, a Files window, a terminal, the dock."""
    c = look.c
    dark = look.mode == "dark"
    draw_wallpaper(look, p, w, h)

    # Top bar
    p.rect(0, 0, w, h * 0.06, black(0.55))
    p.rect(w * 0.46, h * 0.018, w * 0.08, h * 0.024, Gdk.RGBA(red=1, green=1, blue=1, alpha=0.75), h * 0.012)

    def window(x, y, ww, wh, head, body):
        """One of the little windows of the desktop."""
        p.rect(x + 2, y + 3, ww, wh, black(0.28 if dark else 0.16), 7)
        p.clip(x, y, ww, wh, 7)
        p.rect(x, y, ww, wh, rgba(body))
        p.rect(x, y, ww, wh * 0.13, rgba(head))
        # window buttons, on the side the theme puts them
        bx = x + ww * 0.05 if look.left_buttons else x + ww - ww * 0.05
        step = ww * 0.045 * (1 if look.left_buttons else -1)
        for i in range(3):
            close = i == 0
            p.circle(bx + i * step, y + wh * 0.065, wh * 0.022,
                     rgba(c["error"] if close else c["muted"], 0.95 if close else 0.5))
        p.unclip()

    # Files: header bar, sidebar with the current place, folders in the view
    x, y, ww, wh = w * 0.06, h * 0.13, w * 0.60, h * 0.66
    window(x, y, ww, wh, c["headerbar"], c["view"])
    side = ww * 0.30
    p.rect(x, y + wh * 0.13, side, wh * 0.87, rgba(c["sidebar"]))
    for i in range(5):
        ry = y + wh * (0.20 + i * 0.12)
        if i == 1:
            p.rect(x + side * 0.08, ry - wh * 0.035, side * 0.84, wh * 0.09, rgba(c["accent"], 0.25), 4)
        p.circle(x + side * 0.18, ry + wh * 0.01, wh * 0.022, rgba(c["accent_text"]))
        p.rect(x + side * 0.30, ry, side * (0.50 - 0.05 * (i % 3)), wh * 0.022, rgba(c["foreground"], 0.75), 2)
    gx, gy = x + side + ww * 0.06, y + wh * 0.22
    for row in range(2):
        for col in range(3):
            fx, fy = gx + col * ww * 0.20, gy + row * wh * 0.36
            p.rect(fx, fy, ww * 0.12, wh * 0.16, rgba(c["accent"] if (row + col) % 3 else c["muted"], 0.9), 4)
            p.rect(fx, fy + wh * 0.20, ww * 0.12, wh * 0.025, rgba(c["foreground"], 0.6), 2)

    # Terminal: the theme's palette
    bg = look.term.get("Background", c["view"])
    fg = look.term.get("Foreground", c["foreground"])
    x, y, ww, wh = w * 0.50, h * 0.44, w * 0.44, h * 0.42
    window(x, y, ww, wh, engine.mix(bg, fg, 0.08), bg)
    lines = [[(4, 0.22), (2, 0.30)], [(7, 0.55)], [(3, 0.25), (6, 0.18), (7, 0.2)], [(4, 0.22), (2, 0.12)]]
    for i, parts in enumerate(lines):
        lx = x + ww * 0.06
        for n, length in parts:
            p.rect(lx, y + wh * (0.25 + i * 0.15), ww * length, wh * 0.06,
                   rgba(fg if n == 7 else look.ansi(n, fg), 0.9), 2)
            lx += ww * (length + 0.03)
    for n in range(1, 7):
        p.rect(x + ww * (0.06 + (n - 1) * 0.14), y + wh * 0.84, ww * 0.11, wh * 0.07, rgba(look.ansi(n, fg)), 2)

    # Dock
    p.rect(w * 0.34, h * 0.905, w * 0.32, h * 0.075, black(0.45), h * 0.03)
    for i in range(5):
        p.circle(w * (0.38 + i * 0.06), h * 0.9425, h * 0.022,
                 rgba(c["accent"] if i == 1 else c["foreground"], 0.9 if i == 1 else 0.7))


def draw_swatches(look, p, w, h):
    """A strip with the colours of a theme."""
    c = look.c
    colours = [c["accent"], c["background"], c["view"], c["card"], c["success"], c["warning"],
               c["error"]] + [look.ansi(n, c["accent"]) for n in (1, 2, 3, 4, 5, 6)]
    for i, colour in enumerate(colours):
        cx = h / 2 + i * (h + 5)
        p.circle(cx, h / 2, h / 2, rgba(c["foreground"], 0.18))
        p.circle(cx, h / 2, h / 2 - 1, rgba(colour))


def draw_chip(look, p, w, h):
    """A palette as a small round button: its window colour, a ring of its text and its accent."""
    c = look.c
    r = min(w, h) / 2
    p.circle(w / 2, h / 2, r, rgba(c["foreground"], 0.35))
    p.circle(w / 2, h / 2, r - 1.5, rgba(c["background"]))
    p.circle(w / 2, h / 2, r * 0.42, rgba(c["accent"]))


class Canvas(Gtk.Widget):
    """A widget drawn by a function (painter, width, height)."""

    def __init__(self, draw, width, height, **kwargs):
        """The function that draws it, and its size at least."""
        super().__init__(**kwargs)
        self.draw = draw
        self.set_size_request(width, height)

    def do_snapshot(self, snapshot):
        """GTK asks for it."""
        self.draw(Painter(snapshot, self), self.get_width(), self.get_height())


def xcursor_texture(path, size=40):
    """The image of an X cursor file nearest to a size, as a texture (None if unreadable)."""
    import struct
    try:
        with open(path, "rb") as f:
            data = f.read(16 << 20)
        if data[:4] != b"Xcur":
            return None
        header, _, ntoc = struct.unpack_from("<III", data, 4)
        images = []
        for i in range(ntoc):
            kind, subtype, pos = struct.unpack_from("<III", data, 16 + i * 12)
            if kind == 0xFFFD0002:
                images.append((abs(subtype - size), pos))
        _, pos = min(images)
        _, _, _, _, width, height, _, _, _ = struct.unpack_from("<9I", data, pos)
        pixels = data[pos + 36: pos + 36 + width * height * 4]
        if not pixels or len(pixels) < width * height * 4:     # its file was cut
            return None
        return Gdk.MemoryTexture.new(width, height, Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED,
                                     GLib.Bytes.new(pixels), width * 4)
    except (OSError, struct.error, ValueError):
        return None
