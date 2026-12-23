"""Trail, Kinobu's keyboard shortcuts window (Super+K). It reads the cheat sheet (group, keys, action; in English, as the agents
read it too) and shows it in the desktop's language, like GNOME Settings. Esc closes it, and Super+K again too."""

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.paths import Paths  # noqa: E402

SHEET = Paths.installed().data / "shortcuts.tsv"
T = texts("trail")
# What to learn in place of the list (specs/shortcuts): every key of blocks/shortcuts.py keeps to it
RULES = (
    ("Super + key", "The system, the windows and what is used most"),
    ("Super + Shift + letter", "Open an app; with S, R and T, take something from the screen"),
    ("Super + Ctrl + letter", "Open a page of Settings"),
    ("Super + Alt + letter", "Mute"),
)
REMEMBER = "How to remember them"


def t(text: str) -> str:
    """A text of the sheet in the desktop's language; one that is not there stays as it is."""
    return T.get(text, text)


def rows(sheet: Path) -> list[tuple[str, str, str]]:
    """The rule, and then the sheet: the group, the keys and what they do, of each one."""
    lines = (line.split("\t") for line in sheet.read_text(encoding="utf-8").splitlines())
    return [(REMEMBER, keys, action) for keys, action in RULES] + [tuple(line) for line in lines if len(line) == 3]


def build(app: Adw.Application) -> None:
    """The window, with a group for each one of the sheet."""
    page, groups = Adw.PreferencesPage(), {}
    for group, keys, action in rows(SHEET):
        if group not in groups:
            groups[group] = Adw.PreferencesGroup(title=t(group))
            page.add(groups[group])
        row = Adw.ActionRow(title=t(action), use_markup=False)
        # Shift, Space and "or" have their names too. A line ends between two ways of doing the same, never inside one
        keys = "  ".join("\u00a0".join(map(t, one.split(" "))) for one in keys.split("  "))
        row.add_suffix(Gtk.Label(label=keys, wrap=True, natural_wrap_mode=Gtk.NaturalWrapMode.NONE, xalign=1, justify=Gtk.Justification.RIGHT,
                                 css_classes=["dim-label", "monospace"]))
        groups[group].add(row)
    view = Adw.ToolbarView(content=page)
    view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Trail", subtitle=t("title"))))
    win = Adw.ApplicationWindow(application=app, title="Trail", default_width=640, default_height=760, content=view)
    esc = Gtk.ShortcutController()
    esc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                      Gtk.CallbackAction.new(lambda *_: win.close() or True)))
    win.add_controller(esc)
    win.present()


def activate(app: Adw.Application) -> None:
    """Super+K again: the copy that is running gets this, and closes its window."""
    if win := app.get_active_window():
        win.close()
    else:
        build(app)


def main(_argv: list[str] | None = None) -> int:
    """Open (or, run again, close) the window."""
    app = Adw.Application(application_id="os.kinobu.Keys")
    app.connect("activate", activate)
    return app.run([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
