"""Ripple, Kinobu's touchpad app: what a swipe with three or four fingers does. It writes
~/.config/kinobu/ripple.json; Kinobu's GNOME extension (files/extension, gestures.js) follows the file, so a
choice works at once. A gesture that is not in the file is GNOME's own."""

import glob
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # noqa: E402

from kinobu.apps import shellext  # noqa: E402
from kinobu.apps.i18n import texts  # noqa: E402

APP_ID = "os.kinobu.Ripple"
CONFIG = os.path.join(shellext.FOLDER, "ripple.json")
FINGERS = (3, 4)
GNOME = "gnome"                     # GNOME's own gesture: its slot is left out of the file
PAIRS = ("windows", "tracks", "nothing")
ACTIONS = ("overview", "apps", "desktop", "maximise", "minimise", "close", "notifications", "quick-settings",
           "screenshot", "lock", "play", "terminal", "browser", "agent", "willow", "nothing")
# What each way offers. Up is already the overview in GNOME, and down does nothing there
WAYS = {"sides": (GNOME, *PAIRS),
        "up": (GNOME, *(a for a in ACTIONS if a != "overview")),
        "down": (GNOME, *(a for a in ACTIONS if a != "nothing"))}
T = texts("ripple")


def t(key: str) -> str:
    """A text in the desktop's language."""
    return T.get(key, key)


def gestures() -> dict[str, str]:
    """The user's choices that are valid: slot ("3-up") → action."""
    chosen = shellext.read(CONFIG).get("gestures")
    chosen = chosen if isinstance(chosen, dict) else {}
    return {f"{n}-{way}": chosen[f"{n}-{way}"] for n in FINGERS for way, offered in WAYS.items()
            if chosen.get(f"{n}-{way}") in offered[1:]}


def save(choices: dict[str, str]) -> None:
    """Write the choices; GNOME's own are left out."""
    shellext.write(CONFIG, gestures={slot: action for slot, action in choices.items() if action != GNOME})


def has_touchpad() -> bool:
    """True when udev knows a touchpad (its database is readable by everyone)."""
    for path in glob.glob("/run/udev/data/c13:*"):
        try:
            with open(path, encoding="utf-8") as f:
                if "E:ID_INPUT_TOUCHPAD=1" in f.read():
                    return True
        except OSError:
            continue
    return False


class Window(Adw.ApplicationWindow):
    """One group per number of fingers, one row per way."""

    def __init__(self, app: Adw.Application) -> None:
        """Build the window from the file."""
        super().__init__(application=app, title="Ripple", default_width=620, default_height=760)
        self.rows: dict[str, Adw.ComboRow] = {}
        self.quiet = False
        page = Adw.PreferencesPage(description=t("intro"))
        for fingers in FINGERS:
            group = Adw.PreferencesGroup(title=t(f"fingers_{fingers}"))
            for way, offered in WAYS.items():
                row = Adw.ComboRow(title=t(way))
                row.set_model(Gtk.StringList.new([t(f"{way}_gnome") if a == GNOME else t(f"do_{a}") for a in offered]))
                row.connect("notify::selected", self.on_choice)
                group.add(row)
                self.rows[f"{fingers}-{way}"] = row
            page.add(group)
        more = Adw.PreferencesGroup(description=t("overview_note"))
        settings = Adw.ActionRow(title=t("settings"), subtitle=t("settings_desc"), activatable=True)
        settings.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        settings.connect("activated", lambda _r: Gio.AppInfo.create_from_commandline(
            "gnome-control-center mouse", None, Gio.AppInfoCreateFlags.NONE).launch([], None))
        more.add(settings)
        self.reset = Adw.ButtonRow(title=t("reset"))
        self.reset.connect("activated", self.on_reset)
        more.add(self.reset)
        page.add(more)

        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Ripple", subtitle=t("subtitle"))))
        problem = t("no_touchpad") if not has_touchpad() else t("log_out") if not shellext.running() else ""
        if problem:
            view.add_top_bar(Adw.Banner(title=problem, revealed=True))
        self.set_content(view)
        self.show_choices()

    def show_choices(self) -> None:
        """The rows as the file says."""
        self.quiet, chosen = True, gestures()
        for slot, row in self.rows.items():
            row.set_selected(WAYS[slot.split("-")[1]].index(chosen.get(slot, GNOME)))
        self.reset.set_sensitive(bool(chosen))
        self.quiet = False

    def on_choice(self, *_args) -> None:
        """Save every row: the extension follows the file."""
        if self.quiet:
            return
        save({slot: WAYS[slot.split("-")[1]][row.get_selected()] for slot, row in self.rows.items()})
        self.reset.set_sensitive(bool(gestures()))

    def on_reset(self, *_args) -> None:
        """Everything back to GNOME's own gestures."""
        save({})
        self.show_choices()


def main(argv: list[str] | None = None) -> int:
    """Open the window (or bring the open one to the front)."""
    app = Adw.Application(application_id=APP_ID)
    app.connect("activate", lambda a: (a.get_active_window() or Window(a)).present())
    return app.run([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
