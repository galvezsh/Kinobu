"""The page of the apps that open at the login: the person's own, with a switch and a wait, and two ways of adding one. What each file
says is read again whenever somebody changes it (startup.py)."""

import os
from collections.abc import Callable
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from kinobu.apps import startup  # noqa: E402
from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.apps.page import Page, named, next_to, still  # noqa: E402

T = texts("startup")
ICON = 32
APP, LINE = "application-x-executable", "utilities-terminal"           # for who has no icon of their own


def t(key: str, **values: object) -> str:
    """A text in the desktop's language, with its values."""
    return T.get(key, key).format(**values) if values else T.get(key, key)


def picture(icon: Gio.Icon | None, other: str) -> Gtk.Image:
    """An app's icon, or another one when it has none that this computer knows."""
    image = Gtk.Image(pixel_size=ICON)
    show_icon(image, icon, other)
    return image


def show_icon(image: Gtk.Image, icon: Gio.Icon | None, other: str) -> None:
    """This icon in it, or the other one."""
    theme = Gtk.IconTheme.get_for_display(image.get_display())
    if icon and (theme.has_gicon(icon) or isinstance(icon, Gio.FileIcon) and icon.get_file().query_exists(None)):
        image.set_from_gicon(icon)
    else:
        image.set_from_icon_name(other)


class Row(Adw.ExpanderRow):
    """One of those that open: its switch and, unfolded, its wait and the way out."""

    def __init__(self, page: "StartupPage", path: Path) -> None:
        """Still with nothing of the file in it."""
        super().__init__(use_markup=False)
        self.page, self.path, self.waiting, self.quiet = page, path, 0, True
        self.image = Gtk.Image(pixel_size=ICON)
        self.add_prefix(self.image)
        self.warning = Gtk.Image(icon_name="dialog-warning-symbolic", css_classes=["warning"])
        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.switch.connect("notify::active", self.on_switch)
        for one in (self.switch, self.warning):               # the last one goes first
            self.add_suffix(one)
        self.wait = Adw.SpinRow.new_with_range(0, startup.LONGEST, 1)
        self.wait.set_title(t("wait"))
        self.wait.set_subtitle(t("wait_desc"))
        self.wait.connect("notify::value", self.on_wait)
        still(self.wait)
        self.name = self.line("name", lambda text: startup.Entry(path).called(text))
        self.command = self.line("command", self.on_command)
        self.stays = Adw.ActionRow(title=t("out"))
        self.out = Gtk.Button(label=t("out_button"), valign=Gtk.Align.CENTER, css_classes=["destructive-action"])
        self.out.connect("clicked", lambda _b: page.take_out(self))
        self.stays.add_suffix(self.out)
        for row in (self.wait, self.name, self.command, self.stays):
            self.add_row(row)

    def line(self, key: str, write: Callable[[str], object]) -> Adw.EntryRow:
        """A text of it that can be changed."""
        row = Adw.EntryRow(title=t(key), show_apply_button=True)
        row.shown = ""
        row.connect("apply", lambda _r: self.page.keep(self.path, lambda: write(row.get_text().strip())))
        return row

    def show(self, entry: startup.Entry, twin: str, app: Gio.AppInfo | None) -> None:
        """As its file says now. What is half typed is left as it is."""
        self.quiet, command = True, entry.command
        self.set_title(entry.name)
        self.set_subtitle(about(entry, twin))
        self.warning.set_visible(entry.gone() or entry.broken() or bool(twin))
        own = Gio.Icon.new_for_string(entry.icon) if entry.icon else None
        show_icon(self.image, own or app and app.get_icon(), APP if command.words else LINE)
        named(self.switch, entry.name)
        named(self.out, f"{t('out_button')}: {entry.name}")
        self.switch.set_active(entry.on)
        self.switch.set_sensitive(entry.well)              # one that cannot be read can only be taken out
        if not self.waiting:
            self.wait.set_value(command.wait)
        # The command of an app that opens as in the overview says nothing to anybody
        mine = not app or startup.Command.read(app.get_commandline() or "").app() != command.app()
        for row, text in ((self.name, entry.name), (self.command, command.shown())):
            row.set_visible(mine and entry.well)
            if row.shown != text:
                row.shown = text
                row.set_show_apply_button(False)            # it is not something that somebody typed
                row.set_text(text)
                row.set_show_apply_button(True)
        self.wait.set_visible(not entry.broken())
        self.stays.set_subtitle(t("out_desc") if app and not entry.gone() else "")
        self.quiet = False

    def on_switch(self, switch: Gtk.Switch, _what: object) -> None:
        """It opens, or it does not."""
        if not self.quiet:
            self.page.keep(self.path, lambda: startup.Entry(self.path).turn(switch.get_active()))

    def on_wait(self, _row: Adw.SpinRow, _what: object) -> None:
        """Written once the hand stops."""
        if self.quiet:
            return
        if self.waiting:
            GLib.source_remove(self.waiting)
        self.waiting = GLib.timeout_add(400, self.save_wait)

    def save_wait(self) -> bool:
        """The wait that was being chosen, now."""
        if self.waiting:
            GLib.source_remove(self.waiting)
            self.waiting = 0
            entry = startup.Entry(self.path)
            command = startup.Command(entry.command.words, entry.command.line, round(self.wait.get_value()))
            self.page.keep(self.path, lambda: entry.runs(command))
        return GLib.SOURCE_REMOVE

    def on_command(self, line: str) -> None:
        """Another command, with the wait that there was."""
        entry, new = startup.Entry(self.path), startup.Command.typed(line)
        if wrong := startup.fault(line):
            self.page.say(t(wrong))
        else:
            entry.runs(startup.Command(new.words, new.line, new.wait or entry.command.wait))


def about(entry: startup.Entry, twin: str) -> str:
    """What happens with it at the login, in a line."""
    if entry.broken():
        return t("broken")
    if entry.gone():
        return t("gone")
    if not entry.on:
        return t("off")
    if twin:
        return t("twice", name=twin)
    return t("after_one") if entry.command.wait == 1 else t("after", n=entry.command.wait) if entry.command.wait else t("on")


class StartupPage(Page):
    """The list, and the two ways of adding to it."""

    def __init__(self) -> None:
        """Built once; who changes a file of the folder, or installs an app, is heard."""
        super().__init__()
        self.rows: dict[Path, Row] = {}
        page = Adw.PreferencesPage(description=t("intro"))
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self.list.set_sort_func(lambda one, two: (one.key > two.key) - (one.key < two.key))
        self.list.set_placeholder(Gtk.Label(label=t("empty"), wrap=True, margin_top=18, margin_bottom=18, margin_start=12, margin_end=12, css_classes=["dim-label"]))
        yours = Adw.PreferencesGroup(title=t("yours"))
        yours.add(self.list)
        more = Adw.PreferencesGroup()
        for key, icon, dialog in (("add_app", "list-add-symbolic", AppDialog), ("add_command", "utilities-terminal-symbolic", CommandDialog)):
            row = Adw.ButtonRow(title=t(key), start_icon_name=icon)
            row.connect("activated", lambda _r, dialog=dialog: dialog(self).present(self))
            more.add(row)
        for group in (yours, more):
            page.add(group)
        self.toasts = Adw.ToastOverlay(child=page)
        self.set_child(self.toasts)
        self.folder = Gio.File.new_for_path(str(startup.FOLDER)).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.folder.connect("changed", lambda *_: self.look())
        self.apps = Gio.AppInfoMonitor.get()
        self.apps.connect("changed", lambda *_: self.look())

    def look(self) -> None:
        """The list as the files say now. A row stays the same one, unfolded or not, while its file is there."""
        if not self.get_mapped():
            return
        every, apps = startup.entries(), startup.installed()
        twins = startup.twins(every)
        for path in self.rows.keys() - {one.path for one in every}:
            self.list.remove(self.rows.pop(path))
        for one in every:
            row = self.rows.get(one.path) or Row(self, one.path)
            row.key = startup.plain(one.name), one.path.name
            row.show(one, twins.get(one.path, ""), startup.app_of(one, apps))
            if one.path not in self.rows:
                self.rows[one.path] = row
                self.list.append(row)
        self.list.invalidate_sort()

    def close(self) -> bool:
        """The waits that were being chosen are kept."""
        for row in list(self.rows.values()):
            row.save_wait()
        return False

    def keep(self, path: Path | None, write: Callable[[], object]) -> object:
        """A change goes to the file, if it is still there. If it cannot be written the person is told, and the page says what there is."""
        done = None
        try:
            if path is None or os.path.lexists(path):
                done = write()
        except OSError:
            self.say(texts("notify")["not_saved"])
        self.look()
        return done

    def say(self, text: str, **more: str) -> Adw.Toast:
        """At once: another one that was up comes again after it."""
        toast = Adw.Toast(title=text, use_markup=False, priority=Adw.ToastPriority.HIGH, **more)
        self.toasts.add_toast(toast)
        return toast

    def take_out(self, row: Row) -> None:
        """Out of the list, with a way back."""
        name = row.get_title()
        row.save_wait()
        next_to(row)
        taken = self.keep(row.path, lambda: startup.Entry(row.path).take_out())
        if taken:
            self.say(t("taken", name=name), button_label=t("undo")).connect("button-clicked", lambda _t: self.keep(None, taken.back))

    def add(self, write: Callable[[], startup.Entry]) -> None:
        """A new one, unfolded, so that its wait is seen."""
        entry = self.keep(None, write)
        if entry and entry.path in self.rows:
            self.rows[entry.path].set_expanded(True)
            self.rows[entry.path].grab_focus()


class AppDialog(Adw.Dialog):
    """The installed apps that are not there yet."""

    def __init__(self, page: StartupPage) -> None:
        """All of them, and an entry to look for one."""
        super().__init__(title=t("add_app").rstrip("…"), content_width=460, content_height=560)
        self.page, apps = page, startup.installed()
        there = {app.get_id() for entry in startup.entries() if (app := startup.app_of(entry, apps))}
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"], valign=Gtk.Align.START)
        for app in apps:
            if app.get_id() not in there:
                row = Adw.ActionRow(title=app.get_display_name(), use_markup=False, activatable=True)
                row.add_prefix(picture(app.get_icon(), APP))
                row.app = app
                self.list.append(row)
        self.list.connect("row-activated", lambda _l, row: self.chosen(row))
        self.search = Gtk.SearchEntry(placeholder_text=t("search"), margin_start=12, margin_end=12, margin_bottom=6)
        self.search.update_property([Gtk.AccessibleProperty.LABEL], [t("search")])
        self.search.connect("search-changed", lambda _s: self.look_for())
        self.search.connect("activate", lambda _s: (first := self.first()) and self.chosen(first))
        self.list.set_filter_func(self.fits)
        self.stack = Gtk.Stack()
        scrolled = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scrolled.set_child(Adw.Clamp(child=self.list, margin_top=6, margin_bottom=18, margin_start=12, margin_end=12))
        self.stack.add_named(scrolled, "some")
        self.stack.add_named(Adw.StatusPage(icon_name="system-search-symbolic", title=t("no_match"), css_classes=["compact"]), "none")
        view = Adw.ToolbarView(content=self.stack)
        view.add_top_bar(Adw.HeaderBar())
        view.add_top_bar(self.search)
        self.set_child(view)
        self.set_focus(self.search)
        self.look_for()

    def fits(self, row: Adw.ActionRow) -> bool:
        """Whether it has all the words that are looked for."""
        return all(word in startup.plain(row.get_title()) for word in startup.plain(self.search.get_text()).split())

    def first(self) -> Adw.ActionRow | None:
        """The first that is seen."""
        return next((row for row in self.list if self.fits(row)), None)

    def look_for(self) -> None:
        """Those that fit, or that there are none."""
        self.list.invalidate_filter()
        self.stack.set_visible_child_name("some" if self.first() else "none")

    def chosen(self, row: Adw.ActionRow) -> None:
        """That one."""
        self.close()
        self.page.add(lambda: startup.add_app(row.app))


class CommandDialog(Adw.Dialog):
    """A command of the person's own, with a name."""

    def __init__(self, page: StartupPage) -> None:
        """Two lines, and Add once both have something."""
        super().__init__(title=t("add_command").rstrip("…"), content_width=460)
        self.page = page
        self.name, self.command = (Adw.EntryRow(title=t(key)) for key in ("name", "command"))
        self.wrong = Gtk.Label(wrap=True, xalign=0, visible=False, css_classes=["error"], margin_top=12)
        self.ready = Gtk.Button(label=t("add"), css_classes=["suggested-action"])
        self.ready.connect("clicked", lambda _b: self.chosen())
        group = Adw.PreferencesGroup(description=t("command_hint"))
        for row in (self.name, self.command):
            row.connect("changed", lambda _r: self.typed())
            row.connect("entry-activated", lambda _r: self.chosen())
            group.add(row)
        group.add(self.wrong)
        cancel = Gtk.Button(label=t("cancel"))
        cancel.connect("clicked", lambda _b: self.close())
        bar = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        bar.pack_start(cancel)
        bar.pack_end(self.ready)
        view = Adw.ToolbarView(content=group)
        for side in ("top", "bottom", "start", "end"):
            getattr(group, f"set_margin_{side}")(12)
        view.add_top_bar(bar)
        self.set_child(view)
        self.set_focus(self.name)
        self.typed()

    def typed(self) -> None:
        """Something is typed: what was wrong may not be so any more."""
        self.command.remove_css_class("error")
        self.wrong.set_visible(False)
        self.ready.set_sensitive(all(row.get_text().strip() for row in (self.name, self.command)))

    def chosen(self) -> None:
        """This one, if the shell would take it."""
        name, line = (row.get_text().strip() for row in (self.name, self.command))
        if not name or not line:
            return
        if wrong := startup.fault(line):
            self.command.add_css_class("error")
            self.wrong.set_label(t(wrong))
            self.wrong.set_visible(True)
            self.command.grab_focus()
            return
        self.close()
        self.page.add(lambda: startup.add_line(name, line))
