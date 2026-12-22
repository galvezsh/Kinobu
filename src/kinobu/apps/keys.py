# Trail, Kinobu's keyboard shortcuts window (Super+K).
# Reads the cheat sheet (group, keys, action; in English, as the agents read it too) and shows it in the
# desktop's language, like GNOME Settings; Esc closes it.
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.paths import Paths  # noqa: E402

TSV = str(Paths.installed().data / "shortcuts.tsv")
T = texts("trail")
# What to learn in place of the list (specs/shortcuts): every key of blocks/shortcuts.py keeps to it
RULES = (
    ("Super + key", "The system, the windows and what is used most"),
    ("Super + Shift + letter", "Open an app; with S, R and T, take something from the screen"),
    ("Super + Ctrl + letter", "Open a page of Settings"),
    ("Super + Alt + letter", "Mute"),
)
REMEMBER = "How to remember them"


def t(text):
    """A text of the sheet in the desktop's language; one that is not there stays as it is."""
    return T.get(text, text)


def build(app):
    win = Adw.ApplicationWindow(application=app, title="Trail",
                                default_width=640, default_height=760)
    page = Adw.PreferencesPage()
    groups = {}
    with open(TSV, encoding="utf-8") as f:
        for parts in [(REMEMBER, keys, action) for keys, action in RULES] + [line.rstrip("\n").split("\t") for line in f]:
            if len(parts) != 3:
                continue
            group, keys, action = parts
            if group not in groups:
                groups[group] = Adw.PreferencesGroup(title=t(group))
                page.add(groups[group])
            row = Adw.ActionRow(title=t(action))
            keys = " ".join(t(word) for word in keys.split(" "))   # Shift, Space and "or" have their names too
            label = Gtk.Label(label=keys, css_classes=["dim-label", "monospace"])
            row.add_suffix(label)
            groups[group].add(row)
    view = Adw.ToolbarView()
    view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Trail", subtitle=t("title"))))
    view.set_content(page)
    win.set_content(view)
    esc = Gtk.ShortcutController()
    esc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                      Gtk.CallbackAction.new(lambda *_: win.close() or True)))
    win.add_controller(esc)
    win.present()


def activate(app):
    # Super+K again: the running copy gets "activate" and closes its window (a toggle)
    win = app.get_active_window()
    if win:
        win.close()
    else:
        build(app)


def main(argv=None):
    """Open (or, run again, close) the window."""
    app = Adw.Application(application_id="os.kinobu.Keys")
    app.connect("activate", activate)
    return app.run([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
