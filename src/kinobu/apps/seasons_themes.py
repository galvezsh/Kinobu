"""The look's themes: a card for each one, a copy of any of them and its colours."""

import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from kinobu import look as engine  # noqa: E402
from kinobu.apps.page import named  # noqa: E402
from kinobu.apps.seasons_drawn import Canvas, Look, draw_chip, draw_preview, draw_swatches  # noqa: E402
from kinobu.apps.seasons_parts import T, badge, notice, t, told  # noqa: E402


class ThemeCard(Gtk.Box):
    """A theme: its preview, its palettes to choose from (`palette`: the one that was chosen in the card before this one) and Apply."""

    def __init__(self, win, theme, palette=None):
        """Its drawing, its palettes and its buttons."""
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
        """"Mocha · dark"."""
        return f"{engine.palette_name(self.theme, pid)} · {t(engine.mode_of(self.theme, pid))}"

    def look(self):
        """The theme in the palette that is chosen in the card."""
        return Look(self.theme, self.palette)

    def on_palette(self, chip, pid):
        """Another palette to look at; nothing is put on yet."""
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


class DuplicateDialog(Adw.AlertDialog):
    """Asks the name of the copy, makes it and opens its colours."""

    def __init__(self, win, theme):
        """The theme to copy, and a name for the copy."""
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
        """Only with a yes: the copy, and its editor."""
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
        """Each colour of the palette with its button, and the preview."""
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
        self.preview = Canvas(lambda p, w, h: draw_preview(self.look(), p, w, h), 320, 192, hexpand=True)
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
        """The theme with what has been changed."""
        return Look(self.edited(), self.palette)

    def edited(self):
        """The theme with the changes not saved yet (colours and the window buttons)."""
        palettes = {pid: dict(table, **self.edits[pid]) for pid, table in self.theme["palettes"].items()}
        return dict(self.theme, palettes=palettes,
                    button_layout=engine.BUTTON_LAYOUTS[getattr(self, "side", engine.button_side(self.theme))])

    def show_palette(self):
        """The buttons with the colours of this palette."""
        self.loading = True
        colours = self.edited()["palettes"][self.palette]
        for key, button in self.buttons.items():
            rgba = Gdk.RGBA()
            rgba.parse(colours.get(key, "#000000"))
            button.set_rgba(rgba)
        self.loading = False
        self.update()

    def on_side(self, button, side):
        """What the preview shows."""
        if button.get_active():
            self.side = side
            self.update()

    def on_palette(self, dropdown, _pspec):
        """Another palette of the theme."""
        self.palette = self.ids[dropdown.get_selected()]
        self.show_palette()

    def on_colour(self, button, _pspec, key):
        """A colour was changed: kept here, not in the theme yet."""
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
            """The theme written; if it is the one in use, put on again."""
            engine.change_theme(theme_id, edits, side)
            saved.append(True)
            Look._terminals.clear()
            return engine.apply() if in_use else []            # as it is: GNOME's mode is not the colours'

        def done(error):
            """Closed when it was saved; else it stays open, with what was changed."""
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
