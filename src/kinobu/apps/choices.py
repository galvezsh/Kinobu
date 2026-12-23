"""What the windows of Ripple and Echo have in common: choices that work at once, because Kinobu's GNOME extension follows the
small file where they are kept."""

import shlex
import sys
from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from kinobu.apps import shellext  # noqa: E402
from kinobu.apps.i18n import texts  # noqa: E402


class Choices(Adw.ApplicationWindow):
    """One page of them. Each app says how they are shown (`show_choices`), and hands to `keep` what writes them."""

    def __init__(self, app: Adw.Application, name: str, t: Callable[[str], str], height: int) -> None:
        """The page, still empty. `t`: the app's texts."""
        super().__init__(application=app, title=name, default_width=620, default_height=height)
        self.t = t
        self.quiet = False                     # they change because the file has: there is nothing to keep
        self.page = Adw.PreferencesPage(description=t("intro"))

    def show_choices(self) -> None:
        """Each one as the file says."""
        raise NotImplementedError

    def finish(self, panel: str, problem: str, *more: Gtk.Widget) -> None:
        """At the end of the page, the way to a panel of GNOME's Settings and what else the app has. Over it `problem`, or else why
        Kinobu's extension does not work."""
        settings = Adw.ActionRow(title=self.t("settings"), subtitle=self.t("settings_desc"), activatable=True)
        settings.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        settings.connect("activated", lambda _r: start("gnome-control-center", panel))
        group = Adw.PreferencesGroup()
        for row in (settings, *more):
            group.add(row)
        self.page.add(group)
        self.toasts = Adw.ToastOverlay(child=self.page)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title=self.get_title(), subtitle=self.t("subtitle"))))
        self.problem = problem
        self.banner = Adw.Banner(title=problem, revealed=bool(problem))
        self.banner.connect("button-clicked", self.on_turn_on)
        view.add_top_bar(self.banner)
        self.set_content(view)
        self.look()
        self.connect("notify::is-active", lambda *_: self.look())        # Willow changes them too, and an update may

    def look(self) -> None:
        """The page as the file says now, and the extension as it is."""
        self.quiet = True
        self.show_choices()
        self.quiet = False
        if not self.problem:
            why, said = shellext.problem(), texts("notify")
            self.banner.set_title(self.t(why) if why == "log_out" else said.get(why, ""))
            self.banner.set_button_label(said["part_on"] if why == "part_off" else None)
            self.banner.set_revealed(bool(why))

    def on_turn_on(self, _banner: Adw.Banner) -> None:
        """The extension is on in a moment."""
        shellext.turn_on()
        GLib.timeout_add(1000, lambda: self.look() or GLib.SOURCE_REMOVE)

    def keep(self, write: Callable[[], None]) -> None:
        """What the person chose goes to the file. If it cannot be written they are told, and the page says what there is."""
        if self.quiet:
            return
        try:
            write()
        except OSError:
            self.toasts.add_toast(Adw.Toast(title=texts("notify")["not_saved"]))
        self.look()


def start(*command: str) -> None:
    """Opens something, which goes on when this window closes. With this press's leave to come to the front: without it, one that was
    open already changes behind."""
    try:
        Gio.AppInfo.create_from_commandline(shlex.join(command), None, Gio.AppInfoCreateFlags.SUPPORTS_STARTUP_NOTIFICATION).launch(
            [], Gdk.Display.get_default().get_app_launch_context())
    except GLib.Error as error:
        print(error.message, file=sys.stderr)


def main(app_id: str, window: Callable[[Adw.Application], Adw.ApplicationWindow]) -> int:
    """Open the window, or bring the open one to the front."""
    app = Adw.Application(application_id=app_id)
    app.connect("activate", lambda a: (a.get_active_window() or window(a)).present())
    return app.run([])
