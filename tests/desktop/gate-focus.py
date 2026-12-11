"""Opens the approval window for a moment and prints what has the keyboard focus.
No button may have it: the window takes the keyboard from the user, so a key already on its
way (Space, Enter) must not answer. Usage: tests/desktop/gate-focus.py (from the repository)"""
import sys

sys.path.insert(0, "src")
from kinobu.apps import gate as m  # noqa: E402

ARGS = ["--agent", "Claude Code", "--project", "kinobu-prueba", "--tool", "Bash", "--detail", "echo prueba",
            "--allow", "Allow", "--deny", "Deny", "--terminal", "In terminal", "--countdown", "%s", "--title", "t", "--question", "q", "--timeout", "30"]
from gi.repository import Adw, Gio, GLib  # noqa: E402

args = m.parse(ARGS)
app = Adw.Application(application_id="os.kinobu.FocusTest", flags=Gio.ApplicationFlags.NON_UNIQUE)
def go(a):
    win = m.build(a, args)
    def look():
        f = win.get_focus()
        print("focus:", type(f).__name__, getattr(f, "get_label", lambda: "")() if f else None, "| default:", win.get_default_widget())
        win.close(); return False
    GLib.timeout_add(400, look)
app.connect("activate", go); app.run([])
