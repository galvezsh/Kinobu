"""kinobu-face: the part of Iris (face unlock, specs/face/) that needs the administrator. Iris runs it with pkexec,
which asks for the person's own password, and it only touches the face of who asked.

  pkexec kinobu-face add      add a look of the person and try it
  pkexec kinobu-face check    does the camera know them?
  pkexec kinobu-face clear    delete their face

It prints one word: ok, or why not (WORDS). What Howdy says goes to the journal."""

import os
import pwd
import subprocess
import sys
import syslog
import time
from pathlib import Path

from kinobu.paths import PYTHON
from kinobu.system.camera import NO_PICTURE, configured, infrared

HOWDY, COMPARE = "/usr/bin/howdy", "/lib/security/howdy/compare.py"
MODELS = Path("/etc/howdy/models")
WORDS = ("ok", "added", "dark", "noface", "several", "nocamera", "busy", "none", "error")
CODES = {0: "ok", 10: "none", 11: "noface", 13: "dark"}                 # how compare.py ends
SAID = {"too dark": "dark", "only black frames": "dark", "No face": "noface", "Multiple faces": "several"}
USAGE = "Usage: pkexec kinobu-face add|check|clear"


def howdy(*argv: str) -> tuple[int, str]:
    """One of Howdy's programs: its code and what it said, in English."""
    done = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=60, stdin=subprocess.DEVNULL,
                          env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8", **NO_PICTURE})
    os.sync()                                       # it writes the settings and the faces where they are: a power cut would leave them empty
    said = done.stdout + done.stderr
    if done.returncode:
        syslog.syslog(syslog.LOG_WARNING, f"{Path(argv[0]).name} ended with {done.returncode}: {said[-1500:]}")
    return done.returncode, said


def set_camera() -> bool:
    """True when Howdy has a camera: one bought later, or plugged into another port, is looked for here."""
    if configured():
        return True
    found = infrared()
    return bool(found) and howdy(HOWDY, "set", "device_path", found)[0] == 0


def check(user: str) -> str:
    """The word for what the camera sees now."""
    code, said = howdy(PYTHON, COMPARE, user)
    if code == 14:                                  # no camera, or one that gives no picture
        return "busy" if configured() else "nocamera"
    return CODES.get(code) or reason(said)


def add(user: str) -> str:
    """One more look of this person, tried at once."""
    if not set_camera():
        return "nocamera"
    os.umask(0o077)                                 # only root reads the faces
    code, said = howdy(HOWDY, "-U", user, "add", "-y", time.strftime("%Y-%m-%d %H:%M"))
    if code == 14:
        return "busy" if configured() else "nocamera"
    if code:
        return reason(said)
    return "ok" if check(user) == "ok" else "added"             # it is added all the same: who tried again would keep the same look twice


def clear(user: str) -> str:
    """Their face deleted, with all its looks."""
    (MODELS / f"{user}.dat").unlink(missing_ok=True)
    return "ok"


def reason(said: str) -> str:
    """The word for what Howdy said."""
    return next((word for text, word in SAID.items() if text in said), "error")


def main(argv: list[str]) -> int:
    """Run one of the three for the person pkexec asked."""
    actions = {"add": add, "check": check, "clear": clear}
    if len(argv) != 1 or argv[0] not in actions:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        user = pwd.getpwuid(int(os.environ["PKEXEC_UID"])).pw_name
    except (KeyError, ValueError):
        print(USAGE, file=sys.stderr)
        return 2
    if os.geteuid() != 0 or user == "root":
        print(USAGE, file=sys.stderr)
        return 2
    syslog.openlog("kinobu-face")
    try:
        word = actions[argv[0]](user)
    except (OSError, subprocess.SubprocessError) as e:
        syslog.syslog(syslog.LOG_WARNING, f"{argv[0]}: {e}")
        word = "error"
    print(word)
    return 0 if word == "ok" else 1
