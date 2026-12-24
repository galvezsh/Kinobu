"""Seasons, Kinobu's themes app: a gallery of the themes, then icons, cursors, fonts and wallpapers, each with a switch to follow the theme
or choose another one, and the login and logout sounds. The work is done by the engine (`kinobu/look/`)."""

import os
import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from kinobu import look as engine  # noqa: E402
from kinobu.apps import wallhaven  # noqa: E402
from kinobu.apps.player import Player  # noqa: E402
from kinobu.apps.seasons_drawn import Look  # noqa: E402
from kinobu.apps.seasons_packs import FontsPage, PacksPage  # noqa: E402
from kinobu.apps.seasons_parts import flow, next_to, notice, page_box, section, t, told  # noqa: E402
from kinobu.apps.seasons_sounds import SoundsPage  # noqa: E402
from kinobu.apps.seasons_themes import ColourEditor, DuplicateDialog, ThemeCard  # noqa: E402
from kinobu.apps.seasons_wallpapers import WallpapersPage  # noqa: E402

APP_ID = "os.kinobu.Themes"


class Window(Adw.ApplicationWindow):
    """The window: its pages, what is in use, and the work that is done out of sight."""
    def __init__(self, app):
        """The pages, with nothing in them until the first look at what is in use."""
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
        """The theme in use, to be drawn."""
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
        """Ask, and take out a theme of the person's."""
        name = theme.get("name", theme["id"])
        dialog = Adw.AlertDialog(heading=t("delete_title", name=name), body=t("delete_body"))
        dialog.add_response("cancel", t("cancel"))
        dialog.add_response("delete", t("delete_button"))
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)

        def answered(_dialog, response):
            """Only with a yes."""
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
            """The work, out of the thread of the window."""
            try:
                notes, error = work(), None
            except Exception as e:   # shown to the user, never a crash
                notes, error = [], told(e)
            GLib.idle_add(done, notes, error)

        after = done

        def done(notes, error):
            """What came out of it, said in the window."""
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
        """The folder of the person's themes, in Files."""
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
