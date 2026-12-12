"""Echo's window: the sounds of the agents' notices and which notices about the computer Kinobu gives. It writes
~/.config/kinobu/echo.json ({"off": [...], "agent_sounds": true}). Kinobu's GNOME extension (files/extension,
notices.js) follows "off" and gives the computer's; kinobu-notify gives the agents' and reads "agent_sounds"."""

import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GObject, Gtk  # noqa: E402

from kinobu.apps import shellext  # noqa: E402
from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.apps.player import Player  # noqa: E402
from kinobu.paths import files_dir  # noqa: E402

APP_ID = "os.kinobu.Echo"
CONFIG = os.path.join(shellext.FOLDER, "echo.json")
NOTICES = ("charger", "disk", "usb", "unplugged", "windows")       # the names notices.js knows
SOUNDS = ("finished", "failed", "answer", "permission")      # files/branding/sounds/agent-*.oga
T = texts("echo")


def t(key: str) -> str:
    """A text in the desktop's language."""
    return T.get(key, key)


def off() -> list[str]:
    """The notices the user turned off."""
    chosen = shellext.read(CONFIG).get("off")
    return [n for n in NOTICES if n in chosen] if isinstance(chosen, list) else []


def agent_sounds() -> bool:
    """True unless the user turned the agents' sounds off."""
    return shellext.read(CONFIG).get("agent_sounds") is not False


class Window(Adw.ApplicationWindow):
    """The agents' sounds, and one switch per notice about the computer."""

    def __init__(self, app: Adw.Application) -> None:
        """Build the window from the file."""
        super().__init__(application=app, title="Echo", default_width=620, default_height=790)
        self.player = Player()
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
        page.add(self.agents_group())
        page.add(group)
        page.add(more)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Echo", subtitle=t("subtitle"))))
        if not shellext.running():
            view.add_top_bar(Adw.Banner(title=t("log_out"), revealed=True))
        self.set_content(view)

    def agents_group(self) -> Adw.PreferencesGroup:
        """The switch of the agents' sounds, and each sound with Listen."""
        group = Adw.PreferencesGroup(title=t("agents"))
        self.sounds = Adw.SwitchRow(title=t("sounds"), subtitle=t("sounds_desc"), active=agent_sounds())
        self.sounds.connect("notify::active", lambda row, _p: shellext.write(CONFIG, agent_sounds=row.get_active()))
        group.add(self.sounds)
        for name in SOUNDS:
            row = Adw.ActionRow(title=t(f"sound_{name}"), subtitle=t(f"sound_{name}_desc"))
            listen = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text=t("listen"),
                                valign=Gtk.Align.CENTER, css_classes=["flat"])
            listen.connect("clicked", lambda _b, file: self.player.play(file),
                           str(files_dir() / "branding" / "sounds" / f"agent-{name}.oga"))
            row.add_suffix(listen)
            self.sounds.bind_property("active", row, "sensitive", GObject.BindingFlags.SYNC_CREATE)
            group.add(row)
        return group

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
