# Seasons, Kinobu's themes app. Written by Kinobu: rewritten on every run and --update.
# A gallery of the themes (factory and the user's own): a preview of each one drawn from its
# colours, its palettes and Apply; then icons, cursors, fonts and wallpapers, each with a switch
# to follow the theme or choose your own; and the login and logout sounds. The work is done by
# theme.py (the kinobu-theme command).
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

from kinobu.apps import theme as engine  # noqa: E402
from kinobu.apps import wallhaven  # noqa: E402
from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.apps.player import Player  # noqa: E402

APP_ID = "os.kinobu.Themes"
T, SENTENCES = texts("seasons"), texts("look")


def t(key, **values):
    text = T.get(key, key)
    return text.format(**values) if values else text   # some texts hold braces (code)


def told(what):
    """What the engine says, a note or an error, in the person's language when it is one of its sentences."""
    said = what.args[0] if isinstance(what, Exception) and what.args else what
    if isinstance(what, wallhaven.WallhavenError):
        return t(what.key)
    if isinstance(what, OSError) and what.strerror:
        return f"{what.strerror}: {what.filename}" if what.filename else what.strerror
    return SENTENCES[said.key].format(**said.values) if isinstance(said, engine.Said) else str(what)


def named(widget, text):
    """What a screen reader says of a control that has no text, or one that many others have too ("Use")."""
    target = widget.get_first_child() if isinstance(widget, Gtk.MenuButton) else widget
    target.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return widget


def next_to(widget):
    """The keyboard goes to the control that is nearest to one that cannot have it any more."""
    while widget and not isinstance(widget, Gtk.Window):
        for step in (Gtk.Widget.get_next_sibling, Gtk.Widget.get_prev_sibling):
            other = step(widget)
            while other:
                if other.child_focus(Gtk.DirectionType.TAB_FORWARD):
                    return
                other = step(other)
        widget = widget.get_parent()


def rgba(colour, alpha=1.0):
    r, g, b = engine.rgb(colour)
    return Gdk.RGBA(red=r, green=g, blue=b, alpha=alpha)


def black(alpha):
    return Gdk.RGBA(red=0, green=0, blue=0, alpha=alpha)


def box(x, y, w, h):
    rect = Graphene.Rect()
    rect.init(x, y, w, h)   # in place: PyGObject's copy of the return value is not usable
    return rect


def rounded_box(x, y, w, h, radius):
    out = Gsk.RoundedRect()
    out.init_from_rect(box(x, y, w, h), min(radius, w / 2, h / 2))
    return out


def point(x, y):
    out = Graphene.Point()
    out.init(x, y)
    return out


class Painter:
    """Shapes on a GtkSnapshot (no cairo needed)."""

    def __init__(self, snapshot, widget):
        self.s, self.widget = snapshot, widget

    def rect(self, x, y, w, h, colour, radius=0):
        if radius:
            self.s.push_rounded_clip(rounded_box(x, y, w, h, radius))
        self.s.append_color(colour, box(x, y, w, h))
        if radius:
            self.s.pop()

    def circle(self, cx, cy, r, colour):
        self.rect(cx - r, cy - r, 2 * r, 2 * r, colour, r)

    def ring(self, cx, cy, r, width, colour):
        self.s.append_border(rounded_box(cx - r, cy - r, 2 * r, 2 * r, r), [width] * 4, [colour] * 4)

    def gradient(self, x, y, w, h, start, end):
        stops = []
        for offset, colour in ((0.0, start), (1.0, end)):
            stop = Gsk.ColorStop()
            stop.offset, stop.color = offset, colour
            stops.append(stop)
        self.s.append_linear_gradient(box(x, y, w, h), point(x, y), point(x + w, y + h), stops)

    def texture(self, texture, x, y, w, h):
        self.s.append_texture(texture, box(x, y, w, h))

    def clip(self, x, y, w, h, radius):
        self.s.push_rounded_clip(rounded_box(x, y, w, h, radius))

    def unclip(self):
        self.s.pop()


class Look:
    """What a preview needs from a theme and palette: its colours, terminal and wallpaper."""
    _terminals = {}

    def __init__(self, theme, palette):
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
        super().__init__(**kwargs)
        self.draw = draw
        self.set_size_request(width, height)

    def do_snapshot(self, snapshot):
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


def badge(text, css="season-badge"):
    return Gtk.Label(label=text, css_classes=[css, "caption-heading"], valign=Gtk.Align.CENTER)


def page_box(intro):
    """A scrolling page: a short explanation, then its content (returned)."""
    scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    clamp = Adw.Clamp(maximum_size=1180, margin_top=18, margin_bottom=24, margin_start=18, margin_end=18)
    scroll.set_child(clamp)
    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    clamp.set_child(page)
    page.append(Gtk.Label(label=intro, xalign=0, wrap=True, margin_start=6, margin_end=6))
    return scroll, page


def section(title, hint=None):
    """A small heading over a group of cards (System, User), and a hint when the group is empty."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_start=6, margin_top=6)
    box.append(Gtk.Label(label=title, xalign=0, css_classes=["heading", "season-section"]))
    if hint:
        box.append(Gtk.Label(label=hint, xalign=0, wrap=True, css_classes=["dim-label"]))
    return box


def notice(toasts, text, seconds=5):
    """A notice at the bottom of a window. The text is what it is: a theme called "Rock & Roll" is no markup."""
    toast = Adw.Toast(title=text, timeout=seconds, use_markup=False)
    toasts.add_toast(toast)
    return toast


def whereabouts(file):
    """A file that somebody chose, for the engine: its path, or its address when it has none (it is in a phone)."""
    return file.get_path() or file.get_uri()


def flow():
    return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=1,
                       max_children_per_line=3, column_spacing=18, row_spacing=18)


# --- Themes -----------------------------------------------------------------------------------
class ThemeCard(Gtk.Box):
    """A theme: its preview, its palettes to choose from (`palette`: the one that was chosen in the card before this one) and Apply."""

    def __init__(self, win, theme, palette=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", "season"])
        self.win, self.theme = win, theme
        self.palette = palette if palette in theme["palettes"] else engine.resolve(theme)
        self.used = None                       # the palette in use, when it is this theme's: the card moves to it when it changes
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.preview = Canvas(lambda p, w, h: draw_preview(self.look(), p, w, h), 300, 180)
        self.append(self.preview)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=12,
                       margin_bottom=14, margin_start=14, margin_end=14)
        self.append(body)
        title_row = Gtk.Box(spacing=8)
        self.name = theme.get("name", theme["id"])
        title_row.append(Gtk.Label(label=self.name, xalign=0, css_classes=["title-4"], hexpand=True, ellipsize=Pango.EllipsizeMode.END,
                                   tooltip_text=self.name))
        if theme.get("own"):
            title_row.append(Gtk.Label(label=t("yours"), css_classes=["dim-label", "caption"]))
        self.badge = badge(t("in_use"))
        title_row.append(self.badge)
        self.more = self.menu()
        title_row.append(self.more)
        body.append(title_row)
        body.append(Gtk.Label(label=T.get(f"theme.{theme['id']}", theme.get("description", "")), xalign=0, wrap=True,
                              lines=2, ellipsize=3, css_classes=["dim-label"], max_width_chars=28))
        self.swatches = Canvas(lambda p, w, h: draw_swatches(self.look(), p, w, h), 220, 16, margin_top=2)
        body.append(self.swatches)

        # The palettes: one round button each, the chosen one named below
        chips = Gtk.Box(spacing=6, margin_top=4)
        self.chips, first = {}, None
        for pid in theme["palettes"]:
            look = Look(theme, pid)
            chip = Gtk.ToggleButton(css_classes=["palette-chip", "flat", "circular"], group=first,
                                    tooltip_text=self.palette_label(pid), valign=Gtk.Align.CENTER,
                                    child=Canvas(lambda p, w, h, lk=look: draw_chip(lk, p, w, h), 22, 22,
                                                 can_target=False))
            named(chip, f"{self.name}: {self.palette_label(pid)}")
            chip.connect("toggled", self.on_palette, pid)
            chips.append(chip)
            self.chips[pid] = chip
            first = first or chip
        self.chips[self.palette].set_active(True)
        chips.append(Gtk.Box(hexpand=True))
        self.button = Gtk.Button(label=t("apply"), css_classes=["pill", "suggested-action"],
                                 valign=Gtk.Align.CENTER)
        self.button.connect("clicked", lambda b: self.win.run(
            lambda: engine.apply(self.theme["id"], self.palette),
            t("applied", name=f"{self.theme.get('name', self.theme['id'])} · "
                              f"{engine.palette_name(self.theme, self.palette)}"),
            waiting=self.waiting()))
        chips.append(self.button)
        self.palette_text = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"])
        body.append(self.palette_text)
        body.append(chips)
        self.palette_text.set_label(self.palette_label(self.palette))

    def menu(self):
        """Duplicate (any theme); Edit colours, Open the file and Delete (the user's own)."""
        items = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        popover = Gtk.Popover(child=items)
        entries = [("duplicate", lambda: DuplicateDialog(self.win, self.theme).present(self.win))]
        if self.theme.get("own"):
            entries += [("edit_colours", lambda: ColourEditor(self.win, self.theme, self.palette).present(self.win)),
                        ("open_file", lambda: Gio.AppInfo.launch_default_for_uri(
                            GLib.filename_to_uri(os.path.join(self.theme["path"], "theme.toml")), None)),
                        ("delete", lambda: self.win.delete_theme(self.theme))]
        for key, action in entries:
            button = Gtk.Button(child=Gtk.Label(label=t(key), xalign=0), css_classes=["flat"])
            button.connect("clicked", lambda _b, a=action: (popover.popdown(), a()))
            items.append(button)
        return named(Gtk.MenuButton(icon_name="view-more-symbolic", popover=popover, tooltip_text=t("more"),
                                    css_classes=["flat", "circular"], valign=Gtk.Align.CENTER), f"{t('more')}: {self.name}")

    def waiting(self):
        """What to say while it is applied: the first time, its wallpapers are downloaded."""
        own = all(self.win.state["look"]["wallpapers"][i] if i < len(self.win.state["look"]["wallpapers"]) else ""
                  for i in range(engine.WALL_SLOTS))
        if not own and engine.wallpapers_to_download(self.theme, self.palette):
            return t("downloading_walls")
        return None

    def palette_label(self, pid):
        return f"{engine.palette_name(self.theme, pid)} · {t(engine.mode_of(self.theme, pid))}"

    def look(self):
        return Look(self.theme, self.palette)

    def on_palette(self, chip, pid):
        if not chip.get_active() or pid == self.palette:
            return
        self.palette = pid
        self.palette_text.set_label(self.palette_label(pid))
        self.preview.queue_draw()
        self.swatches.queue_draw()
        self.refresh(self.win.state, self.win.working > 0)

    def refresh(self, state, busy=False):
        """What is in use, and what can be pressed."""
        here = state["theme"] == self.theme["id"]
        self.badge.set_visible(here)
        before, self.used = self.used, state["palette"] if here else None
        if self.used in self.chips and self.used not in (before, self.palette):
            self.chips[self.used].set_active(True)
        in_use = here and state["palette"] == self.palette
        self.more.set_sensitive(not busy)
        self.button.set_sensitive(not in_use and not busy)
        self.button.set_label(t("in_use") if in_use else t("apply"))
        named(self.button, f"{t('in_use') if in_use else t('apply')}: {self.name}")
        (self.button.remove_css_class if in_use else self.button.add_css_class)("suggested-action")


# --- The user's own themes: a copy of any theme, and its colours ------------------------------
class DuplicateDialog(Adw.AlertDialog):
    """Asks the name of the copy, makes it and opens its colours."""

    def __init__(self, win, theme):
        name = theme.get("name", theme["id"])
        super().__init__(heading=t("duplicate_title", name=name), body=t("duplicate_body", name=name))
        self.win, self.theme = win, theme
        self.entry = Gtk.Entry(text=t("copy_name", name=name), activates_default=True, max_length=60)
        self.set_extra_child(self.entry)
        self.add_response("cancel", t("cancel"))
        self.add_response("create", t("create"))
        self.set_response_appearance("create", Adw.ResponseAppearance.SUGGESTED)
        self.set_default_response("create")
        self.connect("response", self.on_response)

    def on_response(self, _dialog, response):
        if response != "create":
            return
        name = self.theme.get("name", self.theme["id"])
        try:
            new_id = engine.new_theme(self.theme["id"], self.entry.get_text(),
                                      description=t("own_description", name=name))
        except (engine.ThemeError, OSError) as e:
            notice(self.win.toasts, t("failed", error=told(e)), 8)
            return
        self.win.reload_themes()
        theme = engine.load(new_id)
        notice(self.win.toasts, t("created", name=theme["name"]))
        ColourEditor(self.win, theme, engine.resolve(theme)).present(self.win)


# The colours a palette has, in the order the editor shows them
EDIT_COLOURS = ("background", "view", "sidebar", "card", "foreground", "muted", "accent",
                "success", "warning", "error")


class ColourEditor(Adw.Dialog):
    """The colours of each palette of the user's own theme: a live preview, one colour button per
    colour and how well it reads. Save writes theme.toml (and applies it when it is in use)."""

    def __init__(self, win, theme, palette):
        super().__init__(title=t("edit_title", name=theme.get("name", theme["id"])),
                         content_width=860, content_height=640)
        self.win, self.theme, self.palette = win, theme, palette
        self.edits = {pid: {} for pid in theme["palettes"]}
        self.loading = False

        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        content = Gtk.Box(spacing=24, margin_start=24, margin_end=24, margin_top=6, margin_bottom=12)
        view.set_content(content)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, width_request=320)
        left.append(Gtk.Label(label=t("edit_intro"), xalign=0, wrap=True, max_width_chars=36,
                              css_classes=["dim-label"]))
        self.ids = list(theme["palettes"])
        names = [f"{engine.palette_name(theme, pid)} · {t(engine.mode_of(theme, pid))}" for pid in self.ids]
        self.choice = Gtk.DropDown.new_from_strings(names)
        self.choice.set_selected(self.ids.index(palette))
        self.choice.connect("notify::selected", self.on_palette)
        left.append(self.choice)
        frame = Gtk.Box(css_classes=["card"], overflow=Gtk.Overflow.HIDDEN)
        self.preview = Canvas(lambda p, w, h: draw_preview(self.look(), p, w, h), 320, 192)
        frame.append(self.preview)
        left.append(frame)
        self.verdict = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left.append(self.verdict)

        # The window buttons: for the whole theme, not one palette
        self.side = engine.button_side(theme)
        sides = Gtk.Box(css_classes=["linked"], valign=Gtk.Align.CENTER)
        self.side_buttons, first = {}, None
        for side in ("left", "right"):
            button = Gtk.ToggleButton(label=t(f"buttons_{side}"), group=first, active=side == self.side)
            button.connect("toggled", self.on_side, side)
            sides.append(button)
            self.side_buttons[side], first = button, first or button
        buttons_row = Gtk.Box(spacing=12, margin_top=6)
        buttons_row.append(Gtk.Label(label=t("window_buttons"), xalign=0, hexpand=True, wrap=True))
        buttons_row.append(sides)
        left.append(buttons_row)
        left.append(Gtk.Label(label=t("edit_more_hint"), xalign=0, wrap=True, max_width_chars=36,
                              css_classes=["dim-label", "caption"], margin_top=6))
        content.append(Gtk.ScrolledWindow(child=left, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_width=True))

        group = Adw.PreferencesGroup()
        self.buttons = {}
        for key in EDIT_COLOURS:
            button = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)
            button.connect("notify::rgba", self.on_colour, key)
            row = Adw.ActionRow(title=t(f"col_{key}"), subtitle=t(f"col_{key}_desc"))
            row.add_suffix(button)
            row.set_activatable_widget(button)
            group.add(row)
            self.buttons[key] = button
        scroll = Gtk.ScrolledWindow(child=group, hexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        content.append(scroll)

        bar = Gtk.Box(spacing=12, margin_start=24, margin_end=24, margin_top=6, margin_bottom=18)
        self.status = Gtk.Label(xalign=0, hexpand=True, wrap=True, css_classes=["dim-label"])
        bar.append(self.status)
        self.save = Gtk.Button(label=t("save"), css_classes=["pill", "suggested-action"])
        self.save.connect("clicked", self.on_save)
        bar.append(self.save)
        view.add_bottom_bar(bar)
        self.set_child(view)
        self.connect("close-attempt", self.on_leave)
        self.show_palette()

    def on_leave(self, _dialog):
        """Closed with changes that are not saved: it asks. While they are being saved, it waits."""
        if not self.get_child().get_sensitive():
            return
        ask = Adw.AlertDialog(heading=t("unsaved_title"), body=t("unsaved_body", name=self.theme.get("name", self.theme["id"])))
        ask.add_response("keep", t("keep_editing"))
        ask.add_response("discard", t("discard"))
        ask.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
        ask.set_default_response("keep")
        ask.connect("response", lambda _ask, response: self.force_close() if response == "discard" else None)
        ask.present(self)

    def look(self):
        return Look(self.edited(), self.palette)

    def edited(self):
        """The theme with the changes not saved yet (colours and the window buttons)."""
        palettes = {pid: dict(table, **self.edits[pid]) for pid, table in self.theme["palettes"].items()}
        return dict(self.theme, palettes=palettes,
                    button_layout=engine.BUTTON_LAYOUTS[getattr(self, "side", engine.button_side(self.theme))])

    def show_palette(self):
        self.loading = True
        colours = self.edited()["palettes"][self.palette]
        for key, button in self.buttons.items():
            rgba = Gdk.RGBA()
            rgba.parse(colours.get(key, "#000000"))
            button.set_rgba(rgba)
        self.loading = False
        self.update()

    def on_side(self, button, side):
        if button.get_active():
            self.side = side
            self.update()

    def on_palette(self, dropdown, _pspec):
        self.palette = self.ids[dropdown.get_selected()]
        self.show_palette()

    def on_colour(self, button, _pspec, key):
        if self.loading:
            return
        c = button.get_rgba()
        value = "#" + "".join(f"{round(v * 255):02X}" for v in (c.red, c.green, c.blue))
        if value.upper() != str(self.theme["palettes"][self.palette].get(key, "")).upper():
            self.edits[self.palette][key] = value
        else:
            self.edits[self.palette].pop(key, None)
        self.update()

    def update(self):
        """The preview, how well this palette reads, and whether every palette can be saved."""
        self.preview.queue_draw()
        theme, c = self.edited(), self.edited()["palettes"][self.palette]
        surfaces = ("background", "view", "card", "sidebar")
        ratios = [("text", min(engine.contrast(c["foreground"], c[s]) for s in surfaces), 4.5),
                  ("muted", min(engine.contrast(c["muted"], c[s]) for s in ("background", "view")), 0),
                  ("accent", engine.contrast(c["accent"], c["background"]), 0)]
        child = self.verdict.get_first_child()
        while child:
            self.verdict.remove(child)
            child = self.verdict.get_first_child()
        for what, ratio, minimum in ratios:
            good = ratio >= engine.QUALITY[what]
            row = Gtk.Box(spacing=8)
            row.append(Gtk.Image(icon_name="object-select-symbolic" if good else "dialog-warning-symbolic",
                                 css_classes=["success" if good else ("error" if ratio < minimum else "warning")]))
            row.append(Gtk.Label(label=t(f"reads_{what}", ratio=f"{ratio:.1f}", wanted=f"{engine.QUALITY[what]:g}"),
                                 xalign=0))
            self.verdict.append(row)
        blocked = [pid for pid in self.ids if engine.validate(dict(theme, palettes={pid: theme["palettes"][pid]}))]
        changed = any(self.edits.values()) or self.side != engine.button_side(self.theme)
        self.save.set_sensitive(changed and not blocked)
        self.set_can_close(not changed)
        if blocked:
            self.status.set_label(t("hard_to_read", palettes=", ".join(engine.palette_name(theme, p) for p in blocked)))
        elif changed:
            self.status.set_label(t("unsaved"))
        else:
            self.status.set_label("")

    def on_save(self, _button):
        """It closes when they are saved: what cannot be stays here, with the reason."""
        theme_id, name = self.theme["id"], self.theme.get("name", self.theme["id"])
        edits = {pid: dict(e) for pid, e in self.edits.items() if e}
        side = self.side if self.side != engine.button_side(self.theme) else ""
        in_use = self.win.state["theme"] == theme_id

        def work():
            engine.change_theme(theme_id, edits, side)
            saved.append(True)
            Look._terminals.clear()
            return engine.apply() if in_use else []            # as it is: GNOME's mode is not the colours'

        def done(error):
            self.win.reload_themes(refresh=False)
            self.get_child().set_sensitive(True)
            if saved:
                self.force_close()
            else:
                self.status.set_label(t("failed", error=error))
        saved = []
        self.get_child().set_sensitive(False)
        self.set_can_close(False)
        self.win.run(work, t("saved_applied" if in_use else "saved", name=name), done=done)


# --- Icons and cursors: a card per pack, with a sample of its own pictures ----------------------
# Each sample is the first name the pack has (packs name some icons differently)
SAMPLE_ICONS = [["folder"], ["folder-download"], ["user-home", "folder-home"],
                ["utilities-terminal", "org.gnome.Terminal", "org.gnome.Ptyxis", "terminal"],
                ["web-browser", "firefox", "org.mozilla.firefox"],
                ["preferences-system", "org.gnome.Settings", "gnome-control-center"],
                ["image-x-generic"], ["text-x-generic"], ["audio-x-generic"], ["user-trash"]]
SAMPLE_CURSORS = [["left_ptr", "default", "arrow"], ["hand2", "pointer", "hand1"],
                  ["xterm", "text", "ibeam"], ["watch", "wait"], ["fleur", "move", "all-scroll"]]


class FollowRow:
    """The switch at the top of a page: on, the theme chooses (and the choices below rest); off,
    what the theme gives now is kept as your own choice, to change as you like."""

    def __init__(self, win, kinds, intro):
        self.win, self.kinds = win, kinds
        self.group = Adw.PreferencesGroup()
        self.row = Adw.SwitchRow(title=t("follow_theme"), subtitle=intro)
        self.row.connect("notify::active", self.on_switch)
        self.group.add(self.row)
        self.quiet = False

    def following(self, state):
        look = state["look"]
        return not any(any(look[k]) if k == "wallpapers" else look[k] for k in self.kinds)

    def on_switch(self, row, _pspec):
        if self.quiet:
            return
        if row.get_active():
            self.win.run(lambda: engine.pick(**{k: ([] if k == "wallpapers" else "") for k in self.kinds}),
                         t("back_to_theme"))
        else:
            own = {k: self.win.state["use"][k] for k in self.kinds}
            self.win.run(lambda: engine.pick(**own), t("now_yours"))

    def refresh(self, state, busy=False):
        """What the look says. While something is being changed the switch stays where it was put."""
        if not busy:
            self.quiet = True
            self.row.set_active(self.following(state))
            self.quiet = False
        self.row.set_sensitive(not busy)
        return self.following(state)


class PackCard(Gtk.Box):
    """One icon pack or cursor theme: its name, a sample and Use."""

    def __init__(self, win, kind, pack_id, name):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, css_classes=["card", "season"])
        self.win, self.kind, self.pack_id = win, kind, pack_id
        top = Gtk.Box(spacing=8, margin_top=14, margin_start=14, margin_end=14)
        top.append(Gtk.Label(label=name, xalign=0, css_classes=["title-4"], hexpand=True,
                             ellipsize=3))
        self.theirs = badge(t("from_theme"), "season-tag")
        self.badge = badge(t("in_use"))
        top.append(self.theirs)
        top.append(self.badge)
        self.append(top)
        self.sample = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=5,
                                  max_children_per_line=5, homogeneous=True, margin_start=10,
                                  margin_end=10, can_target=False)
        self.append(self.sample)
        self.button = Gtk.Button(label=t("use"), css_classes=["pill"], halign=Gtk.Align.END,
                                 margin_end=14, margin_bottom=14)
        named(self.button, f"{t('use')}: {name}")
        self.button.connect("clicked", lambda b: self.win.run(
            lambda: engine.pick(**{self.kind: self.pack_id}), t("now_using", name=name)))
        self.append(self.button)
        self.drawn_for = None

    def draw_sample(self, state):
        """Its icons or its cursors, as they are in this mode. False when they were there."""
        mode = state["mode"]
        key = (self.kind, mode, state["yaru"])
        if self.drawn_for == key:
            return False
        self.drawn_for = key
        while child := self.sample.get_first_child():
            self.sample.remove(child)
        if self.kind == "icons":
            name = engine.icon_theme(self.pack_id, mode, state["yaru"]) or self.pack_id
            theme = Gtk.IconTheme()
            theme.set_theme_name(name)
            for names in SAMPLE_ICONS:
                icon = next((n for n in names if theme.has_icon(n)), None)
                if not icon:
                    continue
                paintable = theme.lookup_icon(icon, None, 40, 1, Gtk.TextDirection.NONE, 0)
                self.sample.append(Gtk.Image(paintable=paintable, pixel_size=40, margin_top=4, margin_bottom=4))
        else:
            for names in SAMPLE_CURSORS:
                path = engine.cursor_file(self.pack_id, names)
                texture = xcursor_texture(path) if path else None
                image = Gtk.Image(pixel_size=40, margin_top=6, margin_bottom=6)
                if texture:
                    image.set_from_paintable(texture)
                self.sample.append(image)
        return True

    def refresh(self, state, busy=False):
        in_use = state["use"].get(self.kind) == self.pack_id
        self.badge.set_visible(in_use)
        self.theirs.set_visible(state["theme_" + self.kind] == self.pack_id and not in_use)
        self.button.set_visible(not in_use)
        self.button.set_sensitive(not busy and not state["follow_" + self.kind])


class PacksPage:
    def __init__(self, win, kind):
        self.win, self.kind = win, kind
        self.widget, page = page_box(t(f"{kind}_intro"))
        self.follow = FollowRow(win, [kind], t(f"follow_{kind}"))
        page.append(self.follow.group)
        packs = engine.icon_families() if kind == "icons" else engine.cursor_themes()
        self.cards = [PackCard(win, kind, pack_id, name) for pack_id, name in packs]
        system, mine = flow(), flow()
        users = {card: engine.users_pack(card.pack_id) for card in self.cards}
        page.append(section(t("section_system")))
        page.append(system)
        page.append(section(t("section_user"), None if any(users.values()) else t(f"user_{kind}_hint")))
        page.append(mine)
        for card in self.cards:
            (mine if users[card] else system).append(card)
            card.get_parent().set_focusable(False)
        self.drawing = 0
        self.widget.connect("map", lambda _page: self.draw_samples())

    def draw_samples(self):
        """Those of a page that is seen, a card each time that the window has nothing to do: all of them are 0.3 s."""
        if self.widget.get_mapped() and not self.drawing:
            self.drawing = GLib.idle_add(self.draw_one)

    def draw_one(self):
        """The first one that is not drawn, until they all are."""
        if any(card.draw_sample(self.win.state) for card in self.cards):
            return True
        self.drawing = 0
        return False

    def refresh(self, state, busy=False):
        state["follow_" + self.kind] = self.follow.refresh(state, busy)
        for card in self.cards:
            card.refresh(state, busy)
        self.draw_samples()


# --- Fonts -----------------------------------------------------------------------------------
INTERFACE_FONTS = ["Ubuntu Sans", "Adwaita Sans", "Cantarell", "Inter", "Noto Sans"]
MONOSPACE_FONTS = ["Ubuntu Sans Mono", "Adwaita Mono", "JetBrains Mono", "UbuntuSansMono Nerd Font Mono"]


class FontGroup:
    """One kind of font: a row per family (written in it), its size and any other font."""

    def __init__(self, win, kind, families, sample, installed):
        self.win, self.kind = win, kind
        self.group = Adw.PreferencesGroup(title=t(kind), description=t(kind + "_desc"))
        if kind == "monospace_font":   # every Nerd Font installed, after the usual ones
            families = families + sorted(f for f in installed if f.endswith("Nerd Font Mono") and f not in families)
        self.rows, first = {}, None
        for family in families:
            if family not in installed:
                continue
            row = Adw.ActionRow(title=f'<span font_family="{GLib.markup_escape_text(family)}" size="large">'
                                      f'{GLib.markup_escape_text(family)}</span>',
                                subtitle=f'<span font_family="{GLib.markup_escape_text(family)}">{sample}</span>',
                                use_markup=True, activatable=True)
            check = Gtk.CheckButton(group=first, valign=Gtk.Align.CENTER)
            first = first or check
            row.add_prefix(check)
            row.set_activatable_widget(check)
            check.connect("toggled", self.on_family, family)
            self.group.add(row)
            self.rows[family] = check
        self.other = Adw.ActionRow(title=t("other_font"))
        dialog = Gtk.FontDialog(title=t("other_font"))
        self.chooser = Gtk.FontDialogButton(dialog=dialog, level=Gtk.FontLevel.FAMILY, valign=Gtk.Align.CENTER)
        self.chooser.connect("notify::font-desc", self.on_other)
        self.other.add_suffix(self.chooser)
        self.group.add(self.other)
        self.size = Adw.SpinRow.new_with_range(*engine.FONT_SIZES, 1)
        self.size.set_title(t("size"))
        self.size.connect("notify::value", self.on_size)
        self.group.add(self.size)
        self.quiet = False

    def current(self, state):
        value = state["use"][self.kind]
        return engine.font_family(value), (value.rsplit(" ", 1)[-1] if value != engine.font_family(value) else "11")

    def choose(self, family):
        _, size = self.current(self.win.state)
        self.win.run(lambda: engine.pick(**{self.kind: f"{family} {size}"}), t("now_using", name=family))

    def on_family(self, check, family):
        if check.get_active() and not self.quiet:
            self.choose(family)

    def on_other(self, button, _pspec):
        desc = button.get_font_desc()
        if desc and not self.quiet:
            self.choose(desc.get_family())

    def on_size(self, row, _pspec):
        if self.quiet:
            return
        family, _ = self.current(self.win.state)
        size = int(row.get_value())
        self.win.run(lambda: engine.pick(**{self.kind: f"{family} {size}"}), t("font_size", size=size))

    def refresh(self, state, busy=False):
        """The family and the size in use. While something is being changed they stay as they were put."""
        self.group.set_sensitive(not busy and not state["follow_fonts"])
        if busy:
            return
        self.quiet = True
        family, size = self.current(state)
        if family in self.rows:
            self.rows[family].set_active(True)
        else:   # a font not in the list: no row ticked
            for check in self.rows.values():
                check.set_active(False)
        self.other.set_subtitle(family if family not in self.rows else "")
        try:
            self.size.set_value(float(size))
        except ValueError:
            pass
        self.quiet = False


class FontsPage:
    def __init__(self, win):
        page = Adw.PreferencesPage(description=t("fonts_intro"))
        self.follow = FollowRow(win, ["interface_font", "monospace_font"], t("follow_fonts"))
        page.add(self.follow.group)
        installed = engine.font_families()
        self.groups = [FontGroup(win, "interface_font", INTERFACE_FONTS, t("sample"), installed),
                       FontGroup(win, "monospace_font", MONOSPACE_FONTS, t("code_sample"), installed)]
        for g in self.groups:
            page.add(g.group)
        self.widget = page

    def refresh(self, state, busy=False):
        state["follow_fonts"] = self.follow.refresh(state, busy)
        for g in self.groups:
            g.refresh(state, busy)


# --- Wallpapers ------------------------------------------------------------------------------
class WallpaperCard(Gtk.Box):
    def __init__(self, win, index):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", "season"])
        self.win, self.index = win, index
        self.set_overflow(Gtk.Overflow.HIDDEN)
        # Drawn at the card's size: a Gtk.Picture asks for the photo's own size and would leave
        # one card per row
        self.path = ""
        self.canvas = Canvas(self.draw, 300, 180)
        self.append(self.canvas)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=12,
                       margin_bottom=14, margin_start=14, margin_end=14)
        self.append(body)
        title = Gtk.Box(spacing=8)
        title.append(Gtk.Label(label=t("workspace", n=index + 1), xalign=0, css_classes=["title-4"], hexpand=True))
        self.theirs = badge(t("from_theme"), "season-tag")
        title.append(self.theirs)
        body.append(title)
        if index == 0:
            body.append(Gtk.Label(label=t("lock_screen"), xalign=0, css_classes=["dim-label", "caption"]))
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END, margin_top=4)
        everywhere = Gtk.Button(label=t("wh_everywhere"), css_classes=["flat"])
        menu = Gtk.Popover(child=everywhere)
        everywhere.connect("clicked", lambda b: (menu.popdown(), self.on_everywhere()))
        change = Adw.SplitButton(label=t("change"), popover=menu, css_classes=["pill"])
        change.connect("clicked", self.on_change)
        buttons.append(change)
        body.append(buttons)
        self.change = change

    def draw(self, p, w, h):
        texture = PICTURES.get(self.path, p.widget) if self.path else None
        if not texture:
            draw_wallpaper(self.win.look_preview(), p, w, h)
            return
        tw, th = texture.get_width(), texture.get_height()
        scale = max(w / tw, h / th)   # cover the card, cropping what is left over
        p.clip(0, 0, w, h, 0.01)
        p.texture(texture, (w - tw * scale) / 2, (h - th * scale) / 2, tw * scale, th * scale)
        p.unclip()

    def on_everywhere(self):
        path = self.path
        if path:
            self.win.run(lambda: engine.pick(wallpaper_everywhere=path), t("wh_all_set"))

    def on_change(self, _button):
        dialog = Gtk.FileDialog(title=t("choose_wallpaper", n=self.index + 1), modal=True)
        images = Gtk.FileFilter(name=t("images"))
        images.add_pixbuf_formats()            # those that GNOME can draw
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(images)
        dialog.set_filters(store)
        pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        if pictures:
            dialog.set_initial_folder(Gio.File.new_for_path(pictures))

        def done(d, result):
            try:
                path = whereabouts(d.open_finish(result))
            except GLib.Error:
                return
            self.win.run(lambda: engine.pick(wallpaper=(self.index, path)), t("wallpaper_set", n=self.index + 1))
        dialog.open(self.win, None, done)

    def refresh(self, state, busy=False):
        """The picture that there is: theirs, the theme's, or another one that they put in GNOME."""
        self.path = state["use"]["wallpapers"][self.index]
        self.canvas.queue_draw()
        self.theirs.set_label(t("current" if self.path and self.path not in state["theme_wallpapers"] else "from_theme"))
        self.theirs.set_visible(self.path not in state["look"]["wallpapers"])
        self.change.set_sensitive(not busy and not state["follow_wallpapers"])


class WallpapersPage:
    def __init__(self, win):
        self.win = win
        self.widget, page = page_box(t("wallpapers_intro"))
        self.follow = FollowRow(win, ["wallpapers"], t("follow_wallpapers"))
        page.append(self.follow.group)
        find = Gtk.Button(css_classes=["pill", "suggested-action"], halign=Gtk.Align.CENTER,
                          child=Adw.ButtonContent(icon_name="system-search-symbolic", label=t("wh_button")))
        find.connect("clicked", lambda b: WallhavenWindow(self.win).present())
        page.append(find)
        self.grid = flow()
        self.grid.set_min_children_per_line(2)   # 2 × 2, one card per workspace
        self.grid.set_max_children_per_line(2)
        page.append(self.grid)
        self.cards = []

    def refresh(self, state, busy=False):
        state["follow_wallpapers"] = self.follow.refresh(state, busy)
        count = len(state["use"]["wallpapers"])
        while len(self.cards) < count:
            card = WallpaperCard(self.win, len(self.cards))
            self.grid.append(card)
            card.get_parent().set_focusable(False)
            self.cards.append(card)
        for i, card in enumerate(self.cards):
            card.get_parent().set_visible(i < count)
            card.refresh(state, busy)


# --- Wallhaven: find wallpapers on wallhaven.cc ----------------------------------------------
def pictures_folder():
    pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or os.path.join(engine.HOME, "Pictures")
    return os.path.join(pictures, "Wallhaven")


def screen_size(widget):
    """The largest monitor, as Wallhaven's "at least" (1920x1080 when unknown)."""
    try:
        monitors = widget.get_display().get_monitors()
        sizes = []
        for i in range(monitors.get_n_items()):
            m = monitors.get_item(i)
            g, s = m.get_geometry(), m.get_scale()
            sizes.append((round(g.width * s), round(g.height * s)))
        w, h = max(sizes)
        return f"{w}x{h}" if w >= 1280 else "1920x1080"
    except Exception:
        return "1920x1080"


def use_button(window, picture, css):
    """Use ▾: a workspace, every workspace, or the picture's page on Wallhaven."""
    menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    popover = Gtk.Popover(child=menu)

    def item(label, action):
        button = Gtk.Button(label=label, css_classes=["flat"])
        button.get_child().set_xalign(0)
        button.connect("clicked", lambda b: (popover.popdown(), action()))
        menu.append(button)
    for i in range(engine.WALL_SLOTS):
        item(t("workspace", n=i + 1), lambda i=i: window.use(picture, i))
    item(t("wh_everywhere"), lambda: window.use(picture, None))
    menu.append(Gtk.Separator(margin_top=2, margin_bottom=2))
    item(t("wh_open"), lambda: Gtk.UriLauncher(uri=picture["url"]).launch(window, None, None, None))
    return named(Gtk.MenuButton(label=t("use"), popover=popover, css_classes=css, valign=Gtk.Align.CENTER), f"{t('use')}: {size_of(picture)}")


def size_of(picture):
    """How large it is, as it is written: 3840 × 2160."""
    return picture["resolution"].replace("x", " × ")


class WallhavenDetail(Adw.Dialog):
    """One picture, large: the thumbnail at once, the full picture when it has arrived."""

    def __init__(self, window, picture, texture):
        super().__init__(title=size_of(picture), content_width=1000, content_height=680)
        self.wanted = picture
        self.picture = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True, vexpand=True,
                                   paintable=texture)
        self.spinner = Adw.Spinner(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                                   width_request=40, height_request=40)
        overlay = Gtk.Overlay(child=self.picture)
        overlay.add_overlay(self.spinner)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        self.failed = Adw.Banner(button_label=t("try_again"))
        self.failed.connect("button-clicked", lambda _b: self.load())
        view.add_top_bar(self.failed)
        view.set_content(overlay)
        bar = Gtk.Box(spacing=12, margin_start=18, margin_end=18, margin_top=10, margin_bottom=14)
        size = picture.get("size") or 0
        bar.append(Gtk.Label(label=t("wh_info", resolution=size_of(picture), mb=f"{size / 1048576:.1f}"),
                             xalign=0, hexpand=True, css_classes=["dim-label"]))
        bar.append(use_button(window, picture, ["pill", "suggested-action"]))
        view.add_bottom_bar(bar)
        self.set_child(view)
        self.load()

    def load(self):
        """The full picture; when it does not come, why, and another try."""
        self.failed.set_revealed(False)
        self.spinner.set_visible(True)

        def work():
            texture = error = None
            try:
                texture = Gdk.Texture.new_from_filename(wallhaven.full(self.wanted))
            except (wallhaven.WallhavenError, GLib.Error) as e:
                error = told(e)
            GLib.idle_add(done, texture, error)

        def done(texture, error):
            self.spinner.set_visible(False)
            if texture:
                self.picture.set_paintable(texture)
            self.failed.set_title(error or "")
            self.failed.set_revealed(bool(error))
            return False
        threading.Thread(target=work, daemon=True).start()


class WallhavenCard(Gtk.Box):
    """One picture: its thumbnail, size, and a menu to use it on a workspace or on all of them."""

    def __init__(self, window, picture):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", "season"])
        self.window, self.picture, self.texture = window, picture, None
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.canvas = Canvas(self.draw, 280, 158)
        look = named(Gtk.Button(child=self.canvas, css_classes=["flat", "season-picture"], tooltip_text=t("wh_look"),
                                cursor=Gdk.Cursor.new_from_name("pointer")), f"{t('wh_look')}: {size_of(picture)}")
        look.connect("clicked", lambda _b: WallhavenDetail(window, picture, self.texture).present(window))
        self.append(look)
        row = Gtk.Box(spacing=6, margin_top=8, margin_bottom=8, margin_start=12, margin_end=8)
        row.append(Gtk.Label(label=size_of(picture), xalign=0, hexpand=True,
                             css_classes=["dim-label", "caption"]))
        row.append(use_button(window, picture, ["pill", "flat"]))
        self.append(row)

    def set_thumbnail(self, path):
        try:
            self.texture = Gdk.Texture.new_from_filename(path)
        except GLib.Error:
            self.texture = None
        self.canvas.queue_draw()

    def draw(self, p, w, h):
        if not self.texture:
            p.rect(0, 0, w, h, black(0.12))
            return
        tw, th = self.texture.get_width(), self.texture.get_height()
        scale = max(w / tw, h / th)
        p.clip(0, 0, w, h, 0.01)
        p.texture(self.texture, (w - tw * scale) / 2, (h - th * scale) / 2, tw * scale, th * scale)
        p.unclip()


class WallhavenWindow(Adw.Window):
    """Search on top, the pictures below: random ones when it opens, the theme's suggestion,
    the most popular, or what you type. Using one downloads it to Pictures/Wallhaven."""

    def __init__(self, win):
        super().__init__(transient_for=win, modal=False, title="Wallhaven",
                         default_width=1000, default_height=780)
        self.win, self.next, self.busy, self.generation = win, None, False, 0
        self.asked = dict.fromkeys(range(engine.WALL_SLOTS))      # the last picture asked for on each workspace
        theme, palette = win.state["theme_obj"], win.state["palette"]
        self.suggestion = (engine.theme_value(theme, "wallhaven", palette),
                           engine.theme_value(theme, "wallhaven_colour", palette))
        self.atleast = screen_size(win)

        view = Adw.ToolbarView()
        header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Wallhaven", subtitle=t("wh_subtitle")))
        view.add_top_bar(header)
        bar = Gtk.Box(spacing=10, margin_start=18, margin_end=18, margin_top=6, margin_bottom=10)
        self.entry = Gtk.SearchEntry(placeholder_text=t("wh_search"), hexpand=True)
        self.entry.connect("activate", lambda e: self.start("search"))
        bar.append(self.entry)
        self.modes = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
        self.modes.add(Adw.Toggle(name="random", label=t("wh_random")))
        if self.suggestion[0]:
            self.modes.add(Adw.Toggle(name="theme", label=t("wh_theme", name=theme.get("name", theme["id"]))))
        self.modes.add(Adw.Toggle(name="top", label=t("wh_top")))
        self.modes.add(Adw.Toggle(name="search", label=t("wh_results"), enabled=False))
        self.modes.connect("notify::active-name", lambda g, _p: self.start(g.get_active_name(), from_toggle=True))
        bar.append(self.modes)
        view.add_top_bar(bar)

        self.stack = Gtk.Stack()
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        clamp = Adw.Clamp(maximum_size=1180, margin_top=6, margin_bottom=18, margin_start=18, margin_end=18)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.grid = flow()
        self.grid.set_min_children_per_line(3)
        self.grid.set_max_children_per_line(4)
        self.grid.set_row_spacing(14)
        self.grid.set_column_spacing(14)
        box.append(self.grid)
        self.more = Gtk.Button(label=t("wh_more"), css_classes=["pill"], halign=Gtk.Align.CENTER)
        self.more.connect("clicked", lambda b: self.load())
        box.append(self.more)
        box.append(Gtk.Label(label=t("wh_note", folder=pictures_folder()), wrap=True, xalign=0.5,
                             css_classes=["dim-label", "caption"], justify=Gtk.Justification.CENTER))
        clamp.set_child(box)
        scroll.set_child(clamp)
        self.stack.add_named(scroll, "grid")
        self.stack.add_named(Adw.Spinner(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                                         width_request=48, height_request=48), "loading")
        self.again = Gtk.Button(label=t("try_again"), css_classes=["pill"], halign=Gtk.Align.CENTER)
        self.again.connect("clicked", lambda _b: self.start(self.mode, from_toggle=True))
        self.status = Adw.StatusPage(icon_name="image-x-generic-symbolic", child=self.again)
        self.stack.add_named(self.status, "status")
        self.toasts = Adw.ToastOverlay(child=self.stack)
        view.set_content(self.toasts)
        self.set_content(view)
        self.start("random")

    def query(self, mode):
        if mode == "theme":
            return self.suggestion[0], "relevance", self.suggestion[1]
        if mode == "top":
            return "", "toplist", ""
        if mode == "search":
            return self.entry.get_text(), "relevance", ""
        return "", "random", ""

    def start(self, mode, from_toggle=False):
        """A new search: empties the grid and loads the first page."""
        if mode == "search" and not self.entry.get_text().strip():
            return
        if not from_toggle and self.modes.get_active_name() != mode:
            self.modes.get_toggle_by_name("search").set_enabled(mode == "search")
            self.modes.set_active_name(mode)   # calls start again, from the toggle
            return
        self.mode, self.next = mode, (1, "")
        self.generation += 1
        while child := self.grid.get_first_child():
            self.grid.remove(child)
        self.stack.set_visible_child_name("loading")
        self.load()

    def load(self):
        if not self.next or self.busy:
            return
        self.busy = True
        self.more.set_sensitive(False)
        page, seed = self.next
        query, sorting, colour = self.query(self.mode)
        generation = self.generation

        def work():
            try:
                found, nxt = wallhaven.search(query, sorting, page, seed, colour, self.atleast)
                error = None
            except wallhaven.WallhavenError as e:
                found, nxt, error = [], None, t(e.key)
            GLib.idle_add(self.loaded, generation, found, nxt, error)
        threading.Thread(target=work, daemon=True).start()

    def loaded(self, generation, found, nxt, error):
        self.busy = False
        if generation != self.generation:   # a newer search started meanwhile and waited for this one
            self.load()
            return False
        if not error:                          # after a cut, the same page is asked for again
            self.next = nxt
        cards = [WallhavenCard(self, picture) for picture in found]
        for card in cards:
            self.grid.append(card)
            card.get_parent().set_focusable(False)
        self.again.set_visible(bool(error))
        if error and not self.grid.get_first_child():
            self.status.set_title(t("wh_error"))
            self.status.set_description(error)
            self.stack.set_visible_child_name("status")
        elif not self.grid.get_first_child():
            self.status.set_title(t("wh_empty"))
            self.status.set_description(t("wh_empty_desc"))
            self.stack.set_visible_child_name("status")
        else:
            self.stack.set_visible_child_name("grid")
        self.more.set_visible(bool(self.next))
        self.more.set_sensitive(True)
        if error and self.grid.get_first_child():
            notice(self.toasts, error, 6)

        def thumbs():   # one after another, in the background
            for card in cards:
                if generation != self.generation:
                    return
                try:
                    path = wallhaven.thumbnail(card.picture)
                except wallhaven.WallhavenError:
                    continue
                GLib.idle_add(card.set_thumbnail, path)
        threading.Thread(target=thumbs, daemon=True).start()
        return False

    def use(self, picture, workspace):
        """Downloads the picture and sets it on that workspace (None: on all of them), unless another one was asked for there
        meanwhile: of two, the last one stays, however long each one takes to come."""
        notice(self.toasts, t("wh_downloading"), 3)
        order = object()
        self.asked.update(dict.fromkeys(self.asked if workspace is None else [workspace], order))

        def work():
            path = wallhaven.download(picture, pictures_folder())
            still = [i for i, last in self.asked.items() if last is order]
            if len(still) == engine.WALL_SLOTS:
                return engine.pick(wallpaper_everywhere=path)
            notes = [engine.pick(wallpaper=(i, path)) for i in still]
            return notes[-1] if notes else False
        self.win.run(work, t("wh_all_set") if workspace is None else t("wallpaper_set", n=workspace + 1),
                     toasts=lambda: self.toasts if self.get_visible() else self.win.toasts)


# --- The window ------------------------------------------------------------------------------
# --- Sounds ----------------------------------------------------------------------------------
class SoundGroup:
    """One session sound (login or logout): on or off, Kinobu's or one of your own, and Listen."""

    def __init__(self, win, which):
        self.win, self.which = win, which
        self.group = Adw.PreferencesGroup(title=t(f"sound_{which}"))
        self.switch = Adw.SwitchRow(title=t(f"sound_{which}_on"), subtitle=t(f"sound_{which}_desc"))
        self.switch.connect("notify::active", self.on_switch)
        self.group.add(self.switch)
        self.kinobu = self.choice_row(t("sound_kinobu"), t(f"sound_kinobu_{which}"), "kinobu")
        self.own = self.choice_row(t("sound_own"), "", "own", group=self.kinobu.check)
        choose = Gtk.Button(label=t("sound_choose"), valign=Gtk.Align.CENTER)
        choose.connect("clicked", lambda _b: self.choose())
        self.own.add_suffix(choose)
        self.choose_button = choose
        self.quiet = False

    def choice_row(self, title, subtitle, choice, group=None):
        row = Adw.ActionRow(title=title, subtitle=subtitle, activatable=True, use_markup=False)      # the name of their file
        row.check = Gtk.CheckButton(group=group, valign=Gtk.Align.CENTER)
        row.check.connect("toggled", self.on_choice, choice)
        row.add_prefix(row.check)
        row.set_activatable_widget(row.check)
        row.listen = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text=t("listen"),
                                valign=Gtk.Align.CENTER, css_classes=["flat"])
        row.listen.connect("clicked", lambda _b: self.win.listen(
            engine.kinobu_sound(self.which) if choice == "kinobu" else engine.own_sound(self.which)))
        row.add_suffix(row.listen)
        self.group.add(row)
        return row

    def pick(self, value, message):
        self.win.run(lambda: engine.pick_sound(self.which, value), message)

    def on_switch(self, row, _pspec):
        if not self.quiet:
            self.pick("kinobu" if row.get_active() else "off",
                      t(f"sound_{self.which}_now_on") if row.get_active() else t(f"sound_{self.which}_now_off"))

    def on_choice(self, check, choice):
        if self.quiet or not check.get_active():
            return
        if choice == "own" and not engine.own_sound(self.which):
            self.choose()   # nothing of your own yet: pick a file first
        else:
            self.pick(choice, t("sound_now_kinobu") if choice == "kinobu" else t("sound_now_own"))

    def choose(self):
        dialog = Gtk.FileDialog(title=t("sound_choose_title"), modal=True)
        audio = Gtk.FileFilter(name=t("sound_files"))
        for suffix in engine.SOUND_TYPES:
            audio.add_suffix(suffix.lstrip("."))
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(audio)
        dialog.set_filters(filters)
        music = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC)
        if music and os.path.isdir(music):
            dialog.set_initial_folder(Gio.File.new_for_path(music))

        def chosen(dlg, result):
            try:
                path = whereabouts(dlg.open_finish(result))
            except GLib.Error:   # cancelled: the radio goes back to what is in use
                self.refresh(self.win.state)
                return
            self.pick(path, t("sound_now_own"))
        dialog.open(self.win, None, chosen)

    def refresh(self, state, busy=False):
        """The sound that is chosen. While something is being changed the controls stay as they were put."""
        choice = engine.sound_choice(self.which, state["look"])
        own = engine.own_sound(self.which)
        if not busy:
            self.quiet = True
            self.switch.set_active(choice != "off")
            if choice != "off":
                (self.own if choice == "own" else self.kinobu).check.set_active(True)
            self.quiet = False
        self.own.set_subtitle(os.path.basename(own) if own else t("sound_own_none"))
        self.own.listen.set_sensitive(bool(own))
        for row in (self.kinobu, self.own):
            row.set_sensitive(not busy and choice != "off")
        self.switch.set_sensitive(not busy)
        self.choose_button.set_sensitive(not busy and choice != "off")


class SoundsPage:
    def __init__(self, win):
        page = Adw.PreferencesPage(description=t("sounds_intro"))
        # GNOME's alert sounds off silence both: said here, with the way to Settings
        self.muted = Adw.PreferencesGroup()
        row = Adw.ActionRow(title=t("sounds_muted"), subtitle=t("sounds_muted_desc"))
        row.add_prefix(Gtk.Image(icon_name="audio-volume-muted-symbolic"))
        settings = Gtk.Button(label=t("sounds_settings"), valign=Gtk.Align.CENTER)
        settings.connect("clicked", lambda _b: Gio.AppInfo.create_from_commandline(
            "gnome-control-center sound", None, Gio.AppInfoCreateFlags.NONE).launch([], None))
        row.add_suffix(settings)
        self.muted.add(row)
        page.add(self.muted)
        self.groups = [SoundGroup(win, "login"), SoundGroup(win, "logout")]
        for g in self.groups:
            page.add(g.group)
        hint = Adw.PreferencesGroup(description=t("sounds_hint"))
        page.add(hint)
        self.widget = page

    def refresh(self, state, busy=False):
        sound = engine.settings("org.gnome.desktop.sound")
        self.muted.set_visible(bool(sound) and not sound.get_boolean("event-sounds"))
        for g in self.groups:
            g.refresh(state, busy)


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Seasons", default_width=1120, default_height=820)
        view = Adw.ToolbarView()
        header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Seasons"))
        folder = Gtk.Button(icon_name="folder-open-symbolic", tooltip_text=t("folder"))
        folder.connect("clicked", self.open_folder)
        header.pack_end(folder)
        view.add_top_bar(header)

        self.stack = Adw.ViewStack()
        self.player, self.working = Player(), 0            # the engine's calls that have not ended
        self.toasts = Adw.ToastOverlay(child=self.stack)
        view.set_content(self.toasts)
        view.add_bottom_bar(Adw.ViewSwitcherBar(stack=self.stack, reveal=True))
        self.set_content(view)

        threading.Thread(target=wallhaven.tidy, daemon=True).start()
        self.state = self.read_state()
        themes_widget, themes_page = page_box(t("intro"))
        self.theme_grid, self.user_grid = flow(), flow()
        self.panels = Adw.SwitchRow(title=t("panels"), subtitle=t("panels_desc"))
        self.panels.connect("notify::active", self.on_panels)
        panels = Adw.PreferencesGroup()
        panels.add(self.panels)
        themes_page.append(panels)
        self.user_hint = section(t("section_user"), t("user_themes_hint"))
        for part in (section(t("section_system")), self.theme_grid, self.user_hint, self.user_grid):
            themes_page.append(part)
        self.theme_cards = []
        self.reload_themes(refresh=False)
        self.pages = [PacksPage(self, "icons"), PacksPage(self, "cursor"), FontsPage(self), WallpapersPage(self),
                      SoundsPage(self)]
        self.stack.add_titled_with_icon(themes_widget, "themes", t("tab_themes"), "applications-graphics-symbolic")
        for page, name, icon in zip(self.pages, ("icons", "cursors", "fonts", "wallpapers", "sounds"),
                                    ("view-grid-symbolic", "input-mouse-symbolic",
                                     "font-select-symbolic", "image-x-generic-symbolic",
                                     "audio-speakers-symbolic")):
            self.stack.add_titled_with_icon(page.widget, name, t("tab_" + name), icon)
        self.refresh()
        # Others change the look too: Willow and the command, with this window in front, and GNOME's own Settings and dark-style switch
        self.written = Gio.File.new_for_path(engine.LOOK_FILE).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.written.connect("changed", lambda *_: self.look_again())
        self.connect("notify::is-active", lambda *_: self.look_again())
        self.connect("close-request", self.on_close)

    def on_close(self, _win):
        """Closed while something is being changed, it goes out of sight with Wallhaven's, and closes when that ends."""
        if self.working:
            for one in Gtk.Window.list_toplevels():
                if one.get_transient_for() is self:
                    one.close()
            self.set_visible(False)
        return self.working > 0

    def look_again(self):
        """What there is now, unless something is being changed: then it is seen at its end."""
        if not self.working:
            self.refresh()

    def read_state(self):
        """What was chosen (`look`), the theme with the palette that is seen, what the theme gives, and what there is (`use`)."""
        look = engine.read_look()
        try:
            theme = engine.load(look["theme"] or "kinobu")
            palette = engine.seen_palette(theme, engine.resolve(theme, None, None, look["palette"]))
        except engine.ThemeError:   # it is gone, or its file is not right
            theme = engine.load_all()[0]
            palette = engine.resolve(theme)
        return {
            "look": look, "theme": look["theme"], "theme_obj": theme, "palette": palette, "mode": engine.mode_of(theme, palette),
            "yaru": engine.GNOME_ACCENTS.get(engine.gnome_accent(theme, palette), ("", ""))[1],
            "theme_icons": engine.theme_value(theme, "icons", palette, "Yaru"),
            "theme_cursor": engine.theme_value(theme, "cursor", palette, "Yaru"),
            "theme_wallpapers": engine.effective({**look, "wallpapers": []}, theme, palette)["wallpapers"],
            "use": engine.in_use(look, theme, palette)}

    def look_preview(self):
        return Look(self.state["theme_obj"], self.state["palette"])

    def reload_themes(self, refresh=True):
        """The theme cards again (a theme was made, changed or deleted), each one with the palette that it was showing."""
        shown = {card.theme["id"]: card.palette for card in self.theme_cards}
        self.theme_grid.remove_all()
        self.user_grid.remove_all()
        self.theme_cards = []
        for theme in engine.load_all(lambda why: notice(self.toasts, why, 8)):
            try:
                self.theme_cards.append(ThemeCard(self, theme, shown.get(theme["id"])))
            except (AttributeError, KeyError, TypeError, ValueError) as e:       # one from others: Seasons opens without it
                notice(self.toasts, f"{theme['id']}: {e}", 8)
        for card in self.theme_cards:
            (self.user_grid if card.theme.get("own") else self.theme_grid).append(card)
            card.get_parent().set_focusable(False)
        own = any(card.theme.get("own") for card in self.theme_cards)
        self.user_hint.get_last_child().set_visible(not own)   # the hint, only while there are none
        if refresh:
            self.refresh()

    def delete_theme(self, theme):
        name = theme.get("name", theme["id"])
        dialog = Adw.AlertDialog(heading=t("delete_title", name=name), body=t("delete_body"))
        dialog.add_response("cancel", t("cancel"))
        dialog.add_response("delete", t("delete_button"))
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)

        def answered(_dialog, response):
            if response != "delete":
                return
            try:
                engine.delete_theme(theme["id"])
            except engine.ThemeError as e:
                notice(self.toasts, t("failed", error=told(e)), 8)
                return
            self.reload_themes()
            notice(self.toasts, t("deleted", name=name))
        dialog.connect("response", answered)
        dialog.present(self)

    def refresh(self):
        """What there is now, in every page. While something is being changed nothing else can be."""
        busy = self.working > 0
        if not busy:
            self.state = self.read_state()
            self.panels.set_active(self.state["look"]["panels"] != "off")
        self.panels.set_sensitive(not busy and bool(self.state["theme"]))
        for card in self.theme_cards:
            card.refresh(self.state, busy)
        for page in self.pages:
            page.refresh(self.state, busy)

    def on_panels(self, row, _pspec):
        """The theme's colours in GNOME's own panels, or GNOME's grey."""
        on = row.get_active()
        if on != (self.state["look"]["panels"] != "off"):
            self.run(lambda: engine.pick(panels="" if on else "off"), t("panels_on" if on else "panels_off"))

    def run(self, work, message, waiting=None, done=None, toasts=None):
        """Runs an engine call away from the window, then shows the result: the message and the notes that it gives, or nothing when it
        gives False. While it works the pointer says so, and waiting (a text) stays on screen until it ends; the keyboard comes back to
        what was pressed. `done` is given the error, or None. `toasts` says where to tell it, when it is not here."""
        self.working += 1
        pressed = self.get_focus()
        self.refresh()
        self.set_cursor(Gdk.Cursor.new_from_name("progress"))
        said = notice(self.toasts, waiting, 0) if waiting else None

        def worker():
            try:
                notes, error = work(), None
            except Exception as e:   # shown to the user, never a crash
                notes, error = [], told(e)
            GLib.idle_add(done, notes, error)

        after = done

        def done(notes, error):
            self.working -= 1
            if not self.working:
                self.set_cursor(None)
                if not self.get_visible():
                    self.destroy()
                    return False
            if said:
                said.dismiss()
            if after:
                after(error)
            self.refresh()
            if pressed and not self.get_focus() and pressed.get_root() is self and not pressed.grab_focus():
                next_to(pressed)
            here = toasts() if toasts else self.toasts
            if error:
                notice(here, t("failed", error=error), 8)
            elif notes is not False:
                for note in [message, *map(told, notes or [])]:
                    notice(here, note)
            return False

        threading.Thread(target=worker, daemon=True).start()

    def listen(self, path):
        """Plays a sound once, stopping the one still playing."""
        self.player.play(path)

    def open_folder(self, _button):
        os.makedirs(engine.USER_THEMES, exist_ok=True)
        Gio.AppInfo.launch_default_for_uri(GLib.filename_to_uri(engine.USER_THEMES), None)


CSS = """
.season { border-radius: 14px; }
.season-section { color: var(--window-fg-color); }
.season-picture { padding: 0; border-radius: 0; }
.palette-chip { min-width: 30px; min-height: 30px; padding: 2px; }
.palette-chip:checked { box-shadow: inset 0 0 0 2px var(--accent-bg-color); }
.season-badge {
  padding: 2px 10px;
  border-radius: 999px;
  color: var(--accent-fg-color);
  background-color: var(--accent-bg-color);
}
.season-tag {
  padding: 2px 10px;
  border-radius: 999px;
  background-color: color-mix(in srgb, currentColor 10%, transparent);
}
"""




def option(argv, name):
    """The value after --name in argv, or ""."""
    return argv[argv.index(name) + 1] if name in argv[:-1] else ""


def main(argv=None):
    """Open Seasons: --page icons|cursors|fonts|wallpapers|sounds opens on that section; --edit THEME opens
    the colours of the user's own theme (or Duplicate for another one). Open already, it does it in its window."""
    app = Adw.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def called(app, line):
        """Seasons is asked for, the first time or once more, with these words."""
        words = line.get_arguments()[1:]
        page, edit = option(words, "--page"), option(words, "--edit")
        win = app.get_active_window()
        if not win:
            provider = Gtk.CssProvider()
            provider.load_from_string(CSS)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            win = Window(app)
        if page in ("themes", "icons", "cursors", "fonts", "wallpapers", "sounds"):
            win.stack.set_visible_child_name(page)
        win.present()
        if edit:
            try:
                theme = engine.load(edit)
            except engine.ThemeError as e:
                notice(win.toasts, t("failed", error=e), 8)
            else:
                dialog = ColourEditor(win, theme, engine.resolve(theme)) if theme["own"] else DuplicateDialog(win, theme)
                dialog.present(win)
        return 0

    app.connect("command-line", called)
    return app.run(["seasons", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
