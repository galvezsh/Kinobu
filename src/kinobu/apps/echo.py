"""Echo's window: the sounds of the agents' notices and which notices about the computer Kinobu gives. It writes
~/.config/kinobu/echo.json ({"off": [...], "agent_sounds": true}). Kinobu's GNOME extension (files/extension,
notices.js) follows "off" and gives the computer's; kinobu-notify gives the agents' and reads "agent_sounds"."""

import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GObject, Gtk  # noqa: E402

from kinobu.apps import choices, shellext  # noqa: E402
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


def written() -> list[str]:
    """Those that are off in the file, also the ones that this version does not know."""
    chosen = shellext.read(CONFIG).get("off")
    return chosen if isinstance(chosen, list) else []


def off() -> list[str]:
    """The notices the user turned off."""
    chosen = written()
    return [name for name in NOTICES if name in chosen]


def turn(name: str, on: bool) -> None:
    """One notice, on or off. The rest of the file stays as it is."""
    shellext.write(CONFIG, off=[one for one in written() if one != name] + ([] if on else [name]))


def agent_sounds() -> bool:
    """True unless the user turned the agents' sounds off."""
    return shellext.read(CONFIG).get("agent_sounds") is not False


class Window(choices.Choices):
    """The agents' sounds, and one switch per notice about the computer."""

    def __init__(self, app: Adw.Application) -> None:
        """Build the window from the file."""
        super().__init__(app, "Echo", t, 790)
        self.player = Player()
        self.rows: dict[str, Adw.SwitchRow] = {}
        group = Adw.PreferencesGroup(title=t("computer"))
        for name in NOTICES:
            row = Adw.SwitchRow(title=t(f"switch_{name}"), subtitle=t(f"switch_{name}_desc"))
            row.connect("notify::active", self.on_switch, name)
            group.add(row)
            self.rows[name] = row
        self.page.add(self.agents_group())
        self.page.add(group)
        self.finish("notifications", "" if shellext.running() else t("log_out"))

    def agents_group(self) -> Adw.PreferencesGroup:
        """The switch of the agents' sounds, and each sound with Listen."""
        group = Adw.PreferencesGroup(title=t("agents"))
        self.sounds = Adw.SwitchRow(title=t("sounds"), subtitle=t("sounds_desc"))
        self.sounds.connect("notify::active", lambda row, _p: self.keep(lambda: shellext.write(CONFIG, agent_sounds=row.get_active())))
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

    def show_choices(self) -> None:
        """The switches as the file says."""
        silent = off()
        for name, row in self.rows.items():
            row.set_active(name not in silent)
        self.sounds.set_active(agent_sounds())

    def on_switch(self, row: Adw.SwitchRow, _what: object, name: str) -> None:
        """Only that one is written: the extension follows the file."""
        self.keep(lambda: turn(name, row.get_active()))


def main(_argv: list[str] | None = None) -> int:
    """Open the window (or bring the open one to the front)."""
    return choices.main(APP_ID, Window)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
