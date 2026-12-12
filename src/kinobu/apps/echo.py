"""Echo's window: which notices about the computer Kinobu gives. It writes ~/.config/kinobu/echo.json
({"off": [...]}); Kinobu's GNOME extension (files/extension, notices.js) follows the file and gives them.
The agents' notices, also Echo's, come from kinobu-notify and need no window."""

import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # noqa: E402

from kinobu.apps import shellext  # noqa: E402
from kinobu.apps.i18n import texts  # noqa: E402

APP_ID = "os.kinobu.Echo"
CONFIG = os.path.join(shellext.FOLDER, "echo.json")
NOTICES = ("charger", "usb", "unplugged")       # the names notices.js knows
T = texts("echo")


def t(key: str) -> str:
    """A text in the desktop's language."""
    return T.get(key, key)


def off() -> list[str]:
    """The notices the user turned off."""
    chosen = shellext.read(CONFIG).get("off")
    return [n for n in NOTICES if n in chosen] if isinstance(chosen, list) else []


class Window(Adw.ApplicationWindow):
    """One switch per notice."""

    def __init__(self, app: Adw.Application) -> None:
        """Build the window from the file."""
        super().__init__(application=app, title="Echo", default_width=620, default_height=520)
        silent = off()
        self.rows: dict[str, Adw.SwitchRow] = {}
        group = Adw.PreferencesGroup(title=t("computer"))
        for name in NOTICES:
            row = Adw.SwitchRow(title=t(f"switch_{name}"), subtitle=t(f"switch_{name}_desc"), active=name not in silent)
            row.connect("notify::active", self.on_switch)
            group.add(row)
            self.rows[name] = row
        more = Adw.PreferencesGroup()
        settings = Adw.ActionRow(title=t("settings"), subtitle=t("settings_desc"), activatable=True)
        settings.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        settings.connect("activated", lambda _r: Gio.AppInfo.create_from_commandline(
            "gnome-control-center notifications", None, Gio.AppInfoCreateFlags.NONE).launch([], None))
        more.add(settings)
        page = Adw.PreferencesPage(description=t("intro"))
        page.add(group)
        page.add(more)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Echo", subtitle=t("subtitle"))))
        if not shellext.running():
            view.add_top_bar(Adw.Banner(title=t("log_out"), revealed=True))
        self.set_content(view)

    def on_switch(self, *_args) -> None:
        """Save every switch: the extension follows the file."""
        shellext.write(CONFIG, off=[name for name, row in self.rows.items() if not row.get_active()])


def main(argv: list[str] | None = None) -> int:
    """Open the window (or bring the open one to the front)."""
    app = Adw.Application(application_id=APP_ID)
    app.connect("activate", lambda a: (a.get_active_window() or Window(a)).present())
    return app.run([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
