"""Entry point of Kinobu's commands and apps: run.py TOOL [ARGS] (the wrappers in $PREFIX/bin)."""

import sys
from importlib import import_module
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TOOLS = {
    "launch": "kinobu.tools.launch",
    "notify": "kinobu.tools.notify",
    "do": "kinobu.tools.do",
    "login-screen": "kinobu.tools.login_screen",
    "boot-splash": "kinobu.tools.boot_splash",
    "theme": "kinobu.look.command",
    "seasons": "kinobu.apps.seasons",
    "echo": "kinobu.apps.echo",
    "repair": "kinobu.apps.repair",
    "iris": "kinobu.apps.iris",
    "face": "kinobu.tools.face",
    "ripple": "kinobu.apps.ripple",
    "willow": "kinobu.apps.willow",
    "willow-server": "kinobu.willow.server",
    "picture": "kinobu.willow.pictures",
    "tts-worker": "kinobu.apps.tts_worker",
    "welcome": "kinobu.apps.welcome",
    "keys": "kinobu.apps.keys",
    "gate": "kinobu.apps.gate",
    "grove": "kinobu.apps.grove",
    "notice": "kinobu.apps.notice",
    "screenshot": "kinobu.apps.screenshot",
    "text": "kinobu.apps.screen_text",
}
# Those that somebody opens with a key or an icon, and what they are called
WINDOWS = {"seasons": "Seasons", "ripple": "Ripple", "willow": "Willow", "welcome": "Sprout", "keys": "Trail", "echo": "Echo", "repair": "Echo", "iris": "Iris", "grove": "Grove"}
HALF = 1000                                    # ms: a fault with no window after them is of one that could not be made
SOON = 10                                      # seconds: one that had a fault and ends before them could not open


def main() -> int:
    """Run the tool named by the first argument with the rest."""
    if len(sys.argv) < 2 or sys.argv[1] not in TOOLS:
        print("Usage: run.py " + "|".join(TOOLS) + " [arguments]", file=sys.stderr)
        return 2
    return (window if sys.argv[1] in WINDOWS else tool)(sys.argv[1], sys.argv[2:])


def tool(name: str, args: list[str]) -> int:
    """What it does, and how it ended."""
    return import_module(TOOLS[name]).main(args) or 0


def in_sight(gtk: object) -> bool:
    """Whether the app has a window that is seen."""
    return any(one.get_visible() for one in gtk.Window.get_toplevels())


def window(name: str, args: list[str]) -> int:
    """If it cannot open, a notice says so: a key that does nothing explains nothing."""
    faults, begun = [], monotonic()

    def note(*fault: object) -> None:
        """Written, as always. GTK leaves here those of what it calls, and goes on."""
        sys.__excepthook__(*fault)
        gtk = sys.modules.get("gi.repository.Gtk")
        if not gtk or not in_sight(gtk):
            faults.append(fault)
            if gtk and monotonic() - begun < SOON:         # half a window keeps its app going, with nothing to be seen
                from gi.repository import Gio, GLib
                GLib.timeout_add(HALF, lambda: not in_sight(gtk) and (app := Gio.Application.get_default()) and app.quit() or GLib.SOURCE_REMOVE)
    sys.excepthook = note
    try:
        ended = tool(name, args)
    except Exception:
        note(*sys.exc_info())
        ended = 1
    if faults and monotonic() - begun < SOON:
        tell(WINDOWS[name])
    return ended


def tell(name: str) -> None:
    """That it could not open. Without GTK, which may be what is missing; and what it uses is loaded only now, for everything
    begins by this file."""
    import subprocess

    from kinobu.apps.i18n import texts
    try:
        subprocess.run(["notify-send", name, texts("notify")["no_window"]], check=False)
    except OSError:
        pass


if __name__ == "__main__":
    sys.exit(main())
