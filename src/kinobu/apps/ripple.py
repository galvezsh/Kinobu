"""Ripple, Kinobu's touchpad app: what a swipe with three or four fingers does, or the hand as it
closes or opens, and the scroll speed. It writes
~/.config/kinobu/ripple.json; Kinobu's GNOME extension (files/extension, gestures.js) follows the file, so a
choice works at once. A gesture that is not in the file is GNOME's own.

The scroll speed, which GNOME has no setting for, is a small library in GNOME Shell (files/scroll): it is
loaded at the next login, only for a user with a speed of their own, and then follows ~/.config/kinobu/scroll-speed."""

import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from kinobu.apps import choices  # noqa: E402
from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.apps.ripple_settings import (  # noqa: E402
    FASTEST,
    GNOME,
    LIBRARY,
    SLOTS,
    SLOWEST,
    USUAL,
    choose,
    clear,
    gestures,
    has_touchpad,
    names,
    scroll_speed,
    scroll_works,
    set_scroll_speed,
)

APP_ID = "os.kinobu.Ripple"
T = texts("ripple")


def t(key: str) -> str:
    """A text in the desktop's language."""
    return T.get(key, key)


class Window(choices.Choices):
    """One group for each number of fingers and one for the hand, with a row for each way."""

    def __init__(self, app: Adw.Application) -> None:
        """Build the window from the file."""
        super().__init__(app, "Ripple", t, 760)
        self.rows: dict[str, tuple[Adw.ComboRow, tuple[str, ...]]] = {}        # by slot, with what each one offers
        groups: dict[str, Adw.PreferencesGroup] = {}
        for slot, offered in SLOTS.items():
            title, way = names(slot)
            if title not in groups:
                groups[title] = Adw.PreferencesGroup(title=t(title))
                self.page.add(groups[title])
            row = Adw.ComboRow(title=t(way))
            row.set_model(Gtk.StringList.new([t(f"{way}_gnome") if a == GNOME else t(f"do_{a}") for a in offered]))
            row.connect("notify::selected", self.on_choice, slot)
            groups[title].add(row)
            self.rows[slot] = row, offered
        self.page.add(Adw.PreferencesGroup(description=t("overview_note")))
        self.scale: Gtk.Scale | None = None
        if LIBRARY.is_file():
            self.page.add(self.scrolling())
        self.reset = Adw.ButtonRow(title=t("reset"))
        self.reset.connect("activated", lambda _r: self.keep(clear))
        self.finish("mouse", "" if has_touchpad() else t("no_touchpad"), self.reset)

    def scrolling(self) -> Adw.PreferencesGroup:
        """The slider of the scroll speed: it saves a moment after it stops, or with the window."""
        self.waiting = 0
        self.loaded = scroll_works()
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, SLOWEST, FASTEST, 5)
        self.scale.add_mark(USUAL, Gtk.PositionType.BOTTOM, "GNOME")
        self.scale.set_format_value_func(lambda _scale, value: f"{value:.0f} %")
        self.scale.set_draw_value(True)
        self.scale.set_value_pos(Gtk.PositionType.RIGHT)
        self.scale.update_property([Gtk.AccessibleProperty.LABEL], [t("scroll")])
        for one in list(self.scale.observe_controllers()):
            if isinstance(one, Gtk.EventControllerScroll):         # the page moves over it too, and the speed stays as it was
                one.set_propagation_phase(Gtk.PropagationPhase.NONE)
        for side in ("top", "bottom", "start", "end"):
            getattr(self.scale, f"set_margin_{side}")(12)
        self.scale.connect("value-changed", self.on_scale)
        self.connect("close-request", self.on_close)
        group = Adw.PreferencesGroup(title=t("scroll"), description=t("scroll_desc"))
        group.add(Adw.PreferencesRow(child=self.scale, activatable=False, title=t("scroll")))
        self.later = Gtk.Label(label=t("scroll_log_out"), wrap=True, xalign=0, margin_top=8, css_classes=["dim-label"])
        group.add(self.later)
        return group

    def on_scale(self, scale: Gtk.Scale) -> None:
        """Save once the hand stops."""
        self.later.set_visible(not self.loaded and round(scale.get_value()) != USUAL)
        if self.quiet:
            return
        if self.waiting:
            GLib.source_remove(self.waiting)
        self.waiting = GLib.timeout_add(300, self.save_scale)

    def save_scale(self) -> bool:
        """Once."""
        self.waiting = 0
        self.keep(lambda: set_scroll_speed(round(self.scale.get_value())))
        return GLib.SOURCE_REMOVE

    def on_close(self, _win: Adw.ApplicationWindow) -> bool:
        """What was still waiting is saved with it."""
        if self.waiting:
            GLib.source_remove(self.waiting)
            self.save_scale()
        return False

    def show_choices(self) -> None:
        """The rows and the slider as the files say; not under a hand that is moving it."""
        chosen = gestures()
        for slot, (row, offered) in self.rows.items():
            row.set_selected(offered.index(chosen.get(slot, GNOME)))
        self.reset.set_sensitive(bool(chosen))
        if self.scale and not self.waiting:
            self.scale.set_value(scroll_speed())
            self.on_scale(self.scale)

    def on_choice(self, row: Adw.ComboRow, _what: object, slot: str) -> None:
        """Only that one is written: the extension follows the file."""
        self.keep(lambda: choose(slot, self.rows[slot][1][row.get_selected()]))


def main(_argv: list[str] | None = None) -> int:
    """Open the window (or bring the open one to the front)."""
    return choices.main(APP_ID, Window)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
