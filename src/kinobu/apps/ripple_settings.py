"""What Ripple saves, apart from its window (no GTK in it): the gestures and the scroll speed. Willow changes them too."""

import glob
import os
import subprocess
from pathlib import Path

from gi.repository import Gio, GLib

from kinobu.apps import shellext
from kinobu.paths import Paths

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


def gestures() -> dict[str, str]:
    """The user's choices that are valid: slot ("3-up") → action."""
    chosen = shellext.read(CONFIG).get("gestures")
    chosen = chosen if isinstance(chosen, dict) else {}
    return {f"{n}-{way}": chosen[f"{n}-{way}"] for n in FINGERS for way, offered in WAYS.items()
            if chosen.get(f"{n}-{way}") in offered[1:]}


def save(choices: dict[str, str]) -> None:
    """Write the choices; GNOME's own are left out."""
    shellext.write(CONFIG, gestures={slot: action for slot, action in choices.items() if action != GNOME})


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
