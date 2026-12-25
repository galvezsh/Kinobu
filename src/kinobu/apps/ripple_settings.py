"""What the touchpad's page saves, apart from it (no GTK in it): the gestures and the scroll speed. Willow changes them too."""

import glob
import os
import subprocess
from contextlib import suppress
from pathlib import Path

from gi.repository import Gio, GLib

from kinobu import whole
from kinobu.apps import shellext
from kinobu.paths import Paths

CONFIG = os.path.join(shellext.FOLDER, "ripple.json")
LIBRARY = Paths.installed().prefix / "lib/kinobu/libkinobu-scroll.so"
SPEED = Path(shellext.FOLDER) / "scroll-speed"          # a percentage of GNOME's
DROP_IN = Path.home() / ".config/systemd/user/org.gnome.Shell@.service.d/kinobu-scroll.conf"
SLOWEST, USUAL, FASTEST = 25, 100, 200                  # the library takes nothing outside
GNOME = "gnome"                     # GNOME's own gesture: its slot is left out of the file
PAIRS = ("windows", "tracks", "nothing")
ACTIONS = ("overview", "apps", "desktop", "maximise", "minimise", "close", "notifications", "quick-settings",
           "screenshot", "lock", "play", "terminal", "browser", "agent", "willow", "nothing")
# What each gesture offers. Up is already the overview in GNOME; down, and closing or opening the hand, do nothing there
SIDES, UP = (GNOME, *PAIRS), (GNOME, *(a for a in ACTIONS if a != "overview"))
REST = (GNOME, *(a for a in ACTIONS if a != "nothing"))
SLOTS = {"3-sides": SIDES, "3-up": UP, "3-down": REST, "4-sides": SIDES, "4-up": UP, "4-down": REST,
         "4-pinch": REST, "4-spread": REST}             # the thumb and three fingers: closing them, and opening them


def names(slot: str) -> tuple[str, str]:
    """The names of its texts: its group's and its own."""
    fingers, _dash, way = slot.partition("-")
    return "hand" if way in ("pinch", "spread") else f"fingers_{fingers}", way


def written() -> dict[str, str]:
    """What the file has, also what this version does not know."""
    chosen = shellext.read(CONFIG).get("gestures")
    return chosen if isinstance(chosen, dict) else {}


def gestures() -> dict[str, str]:
    """The user's choices that are valid: slot ("3-up") → action."""
    chosen = written()
    return {slot: chosen[slot] for slot, offered in SLOTS.items() if chosen.get(slot) in offered[1:]}


def choose(slot: str, action: str) -> None:
    """Another gesture for one slot; GNOME's own is left out. The rest of the file stays as it is."""
    rest = {one: does for one, does in written().items() if one != slot}
    shellext.write(CONFIG, gestures=rest if action == GNOME else {**rest, slot: action})


def clear() -> None:
    """Every gesture is GNOME's own again."""
    shellext.write(CONFIG, gestures={})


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
        whole.write(str(SPEED), f"{percent}\n")
    wanted = f"# Kinobu: the scroll speed chosen in Grove\n[Service]\nEnvironment=LD_PRELOAD={LIBRARY}\n"
    now = DROP_IN.read_text(errors="replace") if DROP_IN.is_file() else ""
    if now == (wanted if percent != USUAL else ""):
        return
    if percent == USUAL:
        DROP_IN.unlink()
    else:
        whole.write(str(DROP_IN), wanted)
    with suppress(OSError, subprocess.TimeoutExpired):         # if not now, at the next login, which is when it counts
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False, capture_output=True, timeout=10)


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
        return LIBRARY.name in Path(f"/proc/{pid}/maps").read_text(errors="replace")
    except (GLib.Error, OSError):
        return False
