"""The look's wallpapers: the four of now, a picture of the person's, and those of wallhaven.cc."""

import os
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from kinobu import look as engine  # noqa: E402
from kinobu.apps import wallhaven  # noqa: E402
from kinobu.apps.page import named  # noqa: E402
from kinobu.apps.seasons_drawn import PICTURES, Canvas, draw_wallpaper  # noqa: E402
from kinobu.apps.seasons_parts import (  # noqa: E402
    FollowRow,
    badge,
    black,
    flow,
    notice,
    page_box,
    t,
    told,
    whereabouts,
)


class WallpaperCard(Gtk.Box):
    """The wallpaper of one workspace."""
    def __init__(self, win, index):
        """Its picture and its two buttons."""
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
        """The picture, or the theme's own drawing until there is one."""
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
        """The same one in every workspace."""
        path = self.path
        if path:
            self.win.run(lambda: engine.pick(wallpaper_everywhere=path), t("wh_all_set"))

    def on_change(self, _button):
        """Ask for a file."""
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
            """The file, or none."""
            try:
                path = whereabouts(d.open_finish(result))
            except GLib.Error:
                return
            self.win.run(lambda: engine.pick(wallpaper=(self.index, path)), t("wallpaper_set", n=self.index + 1))
        dialog.open(self.win.get_root(), None, done)

    def refresh(self, state, busy=False):
        """The picture that there is: theirs, the theme's, or another one that they put in GNOME."""
        self.path = state["use"]["wallpapers"][self.index]
        self.canvas.queue_draw()
        self.theirs.set_label(t("current" if self.path and self.path not in state["theme_wallpapers"] else "from_theme"))
        self.theirs.set_visible(self.path not in state["look"]["wallpapers"])
        self.change.set_sensitive(not busy and not state["follow_wallpapers"])


class WallpapersPage:
    """The page of the wallpapers."""
    def __init__(self, win):
        """A card for each workspace, and the door to Wallhaven."""
        self.win = win
        self.widget, page = page_box(t("wallpapers_intro"))
        self.follow = FollowRow(win, ["wallpapers"], t("follow_wallpapers"))
        page.append(self.follow.group)
        find = Gtk.Button(css_classes=["pill", "suggested-action"], halign=Gtk.Align.CENTER,
                          child=Adw.ButtonContent(icon_name="system-search-symbolic", label=t("wh_button")))
        find.connect("clicked", lambda b: WallhavenWindow(self.win).present())
        page.append(find)
        self.grid = flow()
        self.grid.set_max_children_per_line(2)   # 2 × 2, one card per workspace; one under another in a narrow window
        page.append(self.grid)
        self.cards = []

    def refresh(self, state, busy=False):
        """As many cards as workspaces, with what is in use now."""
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


def pictures_folder():
    """Where what is downloaded goes: the person's Pictures."""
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
        """One of the choices."""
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
        """The small picture until the big one comes."""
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
            """The big one, out of the thread of the window."""
            texture = error = None
            try:
                texture = Gdk.Texture.new_from_filename(wallhaven.full(self.wanted))
            except (wallhaven.WallhavenError, GLib.Error) as e:
                error = told(e)
            GLib.idle_add(done, texture, error)

        def done(texture, error):
            """It is shown, or it is said that it did not come."""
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
        """A place for the picture, that comes later, and its buttons."""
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
        """The small picture came."""
        try:
            self.texture = Gdk.Texture.new_from_filename(path)
        except GLib.Error:
            self.texture = None
        self.canvas.queue_draw()

    def draw(self, p, w, h):
        """The picture, cut to its place."""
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
        """The ways of looking, the words, and the first search."""
        super().__init__(transient_for=win.get_root(), modal=False, title="Wallhaven",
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
        """The words, the order and the colour of a way of looking."""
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
        """The next page of the search, one at a time."""
        if not self.next or self.busy:
            return
        self.busy = True
        self.more.set_sensitive(False)
        page, seed = self.next
        query, sorting, colour = self.query(self.mode)
        generation = self.generation

        def work():
            """Asked out of the thread of the window."""
            try:
                found, nxt = wallhaven.search(query, sorting, page, seed, colour, self.atleast)
                error = None
            except wallhaven.WallhavenError as e:
                found, nxt, error = [], None, t(e.key)
            GLib.idle_add(self.loaded, generation, found, nxt, error)
        threading.Thread(target=work, daemon=True).start()

    def loaded(self, generation, found, nxt, error):
        """A card for each picture that came, or what went wrong."""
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
            """The small pictures, one after another, while the search is still this one."""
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
            """Download it and use it where it was asked, but for a workspace that was given another one meanwhile."""
            path = wallhaven.download(picture, pictures_folder())
            still = [i for i, last in self.asked.items() if last is order]
            if len(still) == engine.WALL_SLOTS:
                return engine.pick(wallpaper_everywhere=path)
            notes = [engine.pick(wallpaper=(i, path)) for i in still]
            return notes[-1] if notes else False
        self.win.run(work, t("wh_all_set") if workspace is None else t("wallpaper_set", n=workspace + 1),
                     toasts=lambda: self.toasts if self.get_visible() else self.win.toasts)
