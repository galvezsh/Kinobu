"""Ripple, Kinobu's touchpad app: what a swipe with three or four fingers does, and the scroll speed. It writes
~/.config/kinobu/ripple.json; Kinobu's GNOME extension (files/extension, gestures.js) follows the file, so a
choice works at once. A gesture that is not in the file is GNOME's own.

The scroll speed, which GNOME has no setting for, is a small library in GNOME Shell (files/scroll): it is
loaded at the next login, only for a user who chooses a speed, and then follows ~/.config/kinobu/scroll-speed."""

import glob
import os
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from kinobu.apps import shellext  # noqa: E402
from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.paths import Paths  # noqa: E402

APP_ID = "os.kinobu.Ripple"
CONFIG = os.path.join(shellext.FOLDER, "ripple.json")
LIBRARY = Paths.installed().prefix / "lib/kinobu/libkinobu-scroll.so"
SPEED = Path(shellext.FOLDER) / "scroll-speed"          # a percentage of GNOME's
DROP_IN = Path.home() / ".config/systemd/user/org.gnome.Shell@.service.d/kinobu-scroll.conf"
SLOWEST, USUAL, FASTEST = 25, 100, 200                  # the library takes nothing outside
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


def scroll_speed() -> int:
    """The speed chosen, GNOME's when there is none."""
    try:
        chosen = int(SPEED.read_text())
    except (OSError, ValueError):
        return USUAL
    return chosen if SLOWEST <= chosen <= FASTEST else USUAL


def set_scroll_speed(percent: int) -> None:
    """Write the speed, and have GNOME Shell load the library from the next login on; at GNOME's own speed
    neither of them is left."""
    if percent == USUAL:
        SPEED.unlink(missing_ok=True)
    else:
        SPEED.parent.mkdir(parents=True, exist_ok=True)
        new = SPEED.with_suffix(".new")
        new.write_text(f"{percent}\n")
        new.replace(SPEED)
    wanted = f"# Kinobu: the scroll speed chosen in Ripple\n[Service]\nEnvironment=LD_PRELOAD={LIBRARY}\n"
    now = DROP_IN.read_text() if DROP_IN.is_file() else ""
    if now == (wanted if percent != USUAL else ""):
        return
    if percent == USUAL:
        DROP_IN.unlink()
    else:
        DROP_IN.parent.mkdir(parents=True, exist_ok=True)
        DROP_IN.write_text(wanted)
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False, capture_output=True)


def scroll_works() -> bool:
    """True when this GNOME Shell has the library: the slider then works while it moves."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        pid = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                            "GetConnectionUnixProcessID", GLib.Variant("(s)", ("org.gnome.Shell",)), None, 0, 2000,
                            None).unpack()[0]
        return LIBRARY.name in Path(f"/proc/{pid}/maps").read_text()
    except (GLib.Error, OSError):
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
        page.add(Adw.PreferencesGroup(description=t("overview_note")))
        if LIBRARY.is_file():
            page.add(self.scrolling())
        more = Adw.PreferencesGroup()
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

    def scrolling(self) -> Adw.PreferencesGroup:
        """The slider of the scroll speed: it saves a moment after it stops."""
        self.waiting = 0
        self.loaded = scroll_works()
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, SLOWEST, FASTEST, 5)
        self.scale.set_value(scroll_speed())
        self.scale.add_mark(USUAL, Gtk.PositionType.BOTTOM, "GNOME")
        self.scale.set_format_value_func(lambda _scale, value: f"{value:.0f} %")
        self.scale.set_draw_value(True)
        self.scale.set_value_pos(Gtk.PositionType.RIGHT)
        self.scale.update_property([Gtk.AccessibleProperty.LABEL], [t("scroll")])
        for side in ("top", "bottom", "start", "end"):
            getattr(self.scale, f"set_margin_{side}")(12)
        self.scale.connect("value-changed", self.on_scale)
        group = Adw.PreferencesGroup(title=t("scroll"), description=t("scroll_desc"))
        group.add(Adw.PreferencesRow(child=self.scale, activatable=False, title=t("scroll")))
        self.later = Gtk.Label(label=t("scroll_log_out"), wrap=True, xalign=0, margin_top=8, css_classes=["dim-label"],
                               visible=not self.loaded and scroll_speed() != USUAL)
        group.add(self.later)
        return group

    def on_scale(self, scale: Gtk.Scale) -> None:
        """Save once the hand stops."""
        if self.waiting:
            GLib.source_remove(self.waiting)
        self.waiting = GLib.timeout_add(300, self.save_scale)
        self.later.set_visible(not self.loaded and round(scale.get_value()) != USUAL)

    def save_scale(self) -> bool:
        """Once."""
        self.waiting = 0
        set_scroll_speed(round(self.scale.get_value()))
        return GLib.SOURCE_REMOVE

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
