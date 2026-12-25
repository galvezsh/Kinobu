"""Grove as it is, with nobody's hardware: no camera is ever looked for. Usage: grove_scene.py [no-touchpad] [no-face] [small] [mouse] [then=ACT] -- ARGS OF GROVE
no-face: there is a camera, and face unlock is not installed. ACT: unfold, add, command, or tabs (all of them, one each second)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib  # noqa: E402

from kinobu.apps import grove, iris, ripple, shellext, startup_page  # noqa: E402

at = sys.argv.index("--")
ways, args = sys.argv[1:at], sys.argv[at + 1:]
iris.infrared = lambda: "/dev/null" if "no-face" in ways else ""
iris.COMMAND = "/nothing"
ripple.has_touchpad = lambda: "no-touchpad" not in ways
shellext.problem = lambda: ""
act = next((way.removeprefix("then=") for way in ways if way.startswith("then=")), "")
made = grove.Window.__init__


def begun(window, app):
    """The window, and what is done in it a moment later."""
    made(window, app)
    if "small" in ways:
        window.set_default_size(420, 780)

    def then():
        """As somebody would do it."""
        page = next(iter(window.sections.values())).page
        if act == "unfold":
            for name in ("spotify", "notes"):
                next(row for path, row in page.rows.items() if path.stem == name).set_expanded(True)
        elif act in ("add", "command"):
            dialog = {"add": startup_page.AppDialog, "command": startup_page.CommandDialog}[act](page)
            dialog.present(page)
            if act == "command":
                dialog.name.set_text("Copia de mis notas")
                dialog.command.set_text("cp -r ~/Notas '/media/copia")
                dialog.chosen()
        elif act == "column":
            window.split.set_show_content(False)
    if act:
        GLib.timeout_add(1200, lambda: then() and False)


grove.Window.__init__ = begun
sys.exit(grove.main(args))
