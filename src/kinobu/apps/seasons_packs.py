"""The look's icons, cursors and fonts: a card per pack with a sample of its own pictures, and the letters."""


import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from kinobu import look as engine  # noqa: E402
from kinobu.apps.page import named  # noqa: E402
from kinobu.apps.seasons_drawn import xcursor_texture  # noqa: E402
from kinobu.apps.seasons_parts import FollowRow, badge, flow, page_box, section, t  # noqa: E402

# Each sample is the first name the pack has (packs name some icons differently)
SAMPLE_ICONS = [["folder"], ["folder-download"], ["user-home", "folder-home"],
                ["utilities-terminal", "org.gnome.Terminal", "org.gnome.Ptyxis", "terminal"],
                ["web-browser", "firefox", "org.mozilla.firefox"],
                ["preferences-system", "org.gnome.Settings", "gnome-control-center"],
                ["image-x-generic"], ["text-x-generic"], ["audio-x-generic"], ["user-trash"]]
SAMPLE_CURSORS = [["left_ptr", "default", "arrow"], ["hand2", "pointer", "hand1"],
                  ["xterm", "text", "ibeam"], ["watch", "wait"], ["fleur", "move", "all-scroll"]]


class PackCard(Gtk.Box):
    """One icon pack or cursor theme: its name, a sample and Use."""

    def __init__(self, win, kind, pack_id, name):
        """Its pictures, its name and its button."""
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
        """The mark of the one in use, and the button of the others."""
        in_use = state["use"].get(self.kind) == self.pack_id
        self.badge.set_visible(in_use)
        self.theirs.set_visible(state["theme_" + self.kind] == self.pack_id and not in_use)
        self.button.set_visible(not in_use)
        self.button.set_sensitive(not busy and not state["follow_" + self.kind])


class PacksPage:
    """The page of the icons, or of the cursors."""
    def __init__(self, win, kind):
        """A card for each pack that is installed."""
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
        """What is in use now."""
        state["follow_" + self.kind] = self.follow.refresh(state, busy)
        for card in self.cards:
            card.refresh(state, busy)
        self.draw_samples()


INTERFACE_FONTS = ["Ubuntu Sans", "Adwaita Sans", "Cantarell", "Inter", "Noto Sans"]
MONOSPACE_FONTS = ["Ubuntu Sans Mono", "Adwaita Mono", "JetBrains Mono", "UbuntuSansMono Nerd Font Mono"]


class FontGroup:
    """One kind of font: a row per family (written in it), its size and any other font."""

    def __init__(self, win, kind, families, sample, installed):
        """The fonts that Kinobu brings, another one, and the size."""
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
        self.other = Adw.ActionRow(title=t("other_font"), use_markup=False)      # the name of a font of theirs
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
        """The family in use and its size."""
        value = state["use"][self.kind]
        return engine.font_family(value), (value.rsplit(" ", 1)[-1] if value != engine.font_family(value) else "11")

    def choose(self, family):
        """Another family, in the same size."""
        _, size = self.current(self.win.state)
        self.win.run(lambda: engine.pick(**{self.kind: f"{family} {size}"}), t("now_using", name=family))

    def on_family(self, check, family):
        """One of the list."""
        if check.get_active() and not self.quiet:
            self.choose(family)

    def on_other(self, button, _pspec):
        """One of all that the computer has."""
        desc = button.get_font_desc()
        if desc and not self.quiet:
            self.choose(desc.get_family())

    def on_size(self, row, _pspec):
        """The same family in another size."""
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
    """The page of the two fonts."""
    def __init__(self, win):
        """Both, with what makes them follow the theme."""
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
        """What is in use now."""
        state["follow_fonts"] = self.follow.refresh(state, busy)
        for g in self.groups:
            g.refresh(state, busy)
