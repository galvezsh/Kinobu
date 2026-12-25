"""kinobu-launch: what Kinobu's keyboard shortcuts and launchers open. Apps are found when they are opened,
so changing the default browser needs no new setup. The terminal is Ptyxis, Ubuntu's, while it is there.

Usage: kinobu-launch terminal|files|browser|mail|calendar|music|editor|monitor|agent|dictation|emoji|keys|welcome
                     |voice|grove [section [page]]|themes [page]|gestures|notices|face|text [read]|settings PAGE|repair DEVICE|sound login|logout|user-setup
"""

import contextlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

from kinobu import NAME
from kinobu.apps.i18n import texts
from kinobu.paths import ROOT, Paths
from kinobu.tools.do import AT_ONCE, LET_GO

APPS = {"keys": "keys", "welcome": "welcome", "voice": "willow"}
SECTIONS = {"themes": "look", "gestures": "touchpad", "notices": "notices", "face": "face"}     # of Grove, by the word that a key or a link has
# The person's own app for each of these, by what Settings > Default Apps sets for these kinds of content
DEFAULTS = {"browser": ("x-scheme-handler/https", "x-scheme-handler/http"), "mail": ("x-scheme-handler/mailto",), "calendar": ("text/calendar",),
            "music": ("audio/x-vorbis+ogg", "audio/mpeg"), "editor": ("text/plain",)}
MONITORS = ("mission-center", "resources", "gnome-system-monitor")
SOUND_LIMIT = {"login": 10, "logout": 4}    # seconds: the session waits 5 s for the goodbye at most
USAGE = ("Usage: kinobu-launch terminal|files|browser|mail|calendar|music|editor|monitor|agent|dictation|emoji|keys|welcome"
         "|voice|grove|themes|gestures|notices|face|text|settings|repair|sound|user-setup")


def notice(why: str) -> int:
    """A desktop notification when something cannot be opened (`why`: a text of "launch"), in the person's language."""
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", NAME, texts("launch")[why]], check=False)
    return 1


def run_app(name: str, *args: str) -> int:
    """One of Kinobu's windows (run.py of this version), in place of this process."""
    os.execv(sys.executable, [sys.executable, "-I", "-X", "utf8", str(ROOT / "src" / "kinobu" / "run.py"), name,
                              *args])
    return 0


def pressed(app_id: str) -> bool:
    """The key, passed to an app of Kinobu that is running: opening Python with GTK only to say it takes 0.3 s.
    False only when nobody has heard it: nobody has that name, or who had it was ending. One that is slow to answer has, and twice
    would be another key."""
    token = os.environ.get("XDG_ACTIVATION_TOKEN", "")
    data = f"{{'activation-token': <'{token}'>}}" if re.fullmatch(r"[\w.:/+-]+", token) else "@a{sv} {}"
    try:
        done = subprocess.run(["gdbus", "call", "--session", "--timeout", "3", "--dest", app_id, "--object-path",
                               "/" + app_id.replace(".", "/"), "--method", "org.freedesktop.Application.Activate", data],
                              capture_output=True, text=True, check=False)
    except OSError:
        return False
    return not any(gone in done.stderr for gone in ("ServiceUnknown", "NoReply"))


def terminal(*command: str) -> int:
    """A maximised terminal, running a command when given. Asked for while its last window closes, Ptyxis ends with an
    error and opens nothing (specs/facts.md): then it is asked once more, in place of this process."""
    if shutil.which("ptyxis"):
        argv = ["ptyxis", "--new-window", "--maximize"] + (["-x", shlex.join(command)] if command else [])
    elif shutil.which("gnome-terminal"):
        argv = ["gnome-terminal", "--window", "--maximize"] + (["--", *command] if command else [])
    else:
        argv = ["x-terminal-emulator"] + (["-e", *command] if command else [])
    if not shutil.which(argv[0]):
        return notice("no_terminal")
    try:
        failed = subprocess.Popen(argv).wait(AT_ONCE) != 0
    except subprocess.TimeoutExpired:              # it goes on: this one is the terminal itself
        failed = False
    if failed:
        time.sleep(LET_GO)
        os.execvp(argv[0], argv)
    return 0


def first(*commands: str) -> str | None:
    """The first of these commands that is installed."""
    return next((c for c in commands if shutil.which(c)), None)


def screen_text() -> int:
    """The marking of the screen's text, which Kinobu's extension has inside GNOME (marker.js)."""
    done = subprocess.run(["gdbus", "call", "--session", "--timeout", "5", "--dest", "org.gnome.Shell", "--object-path",
                           "/os/kinobu/Text", "--method", "os.kinobu.Text.Mark"], capture_output=True, check=False)
    if done.returncode == 0:
        return 0
    return notice("no_marking")


def default(what: str) -> int:
    """The person's browser, or their app for mail, the calendar, music or text. With none, a notice says so."""
    for kind in DEFAULTS[what]:
        entry = subprocess.run(["xdg-mime", "query", "default", kind], capture_output=True, text=True, check=False).stdout.strip()
        # It may name one that was uninstalled: then gtk-launch ends with an error
        if entry and subprocess.run(["gtk-launch", entry], stderr=subprocess.DEVNULL, check=False).returncode == 0:
            return 0
    return notice(f"no_{what}")


def settings(page: str) -> int:
    """A page of Settings."""
    if not re.fullmatch("[a-z-]+", page):
        return 1
    if not shutil.which("gnome-control-center"):
        return notice("no_settings")
    os.execvp("gnome-control-center", ["gnome-control-center", page])
    return 0


def agent() -> int:
    """The default agent in a terminal, in the home folder."""
    path = Path.home() / ".config" / "kinobu" / "agent"
    chosen = path.read_text(errors="replace").strip() if path.is_file() else ""
    if not chosen or not os.access(chosen, os.X_OK):
        return notice("no_agent")
    os.chdir(Path.home())
    return terminal("bash", "-lc", f"exec {shlex.quote(chosen)}")


def sound(which: str) -> int:
    """The sound when the session starts or ends: Kinobu's, the user's own or none (Grove > Look > Sounds);
    silent when the alert sounds are off, or when this user took Kinobu out. A long file of the user's is cut."""
    if which not in SOUND_LIMIT:
        return 1
    if Paths.installed().removed.is_file():
        return 0
    file = ""
    theme = Paths.installed().command("kinobu-theme")
    try:
        done = subprocess.run([str(theme), "sound", which], capture_output=True, text=True, check=False, timeout=10)
        file = done.stdout.strip() if done.returncode == 0 else ""
        chosen = done.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        chosen = False
    if not chosen:
        file = str(ROOT / "files" / "branding" / "sounds" / f"{which}.oga")
    if not file or not Path(file).is_file():
        return 0
    events = subprocess.run(["gsettings", "get", "org.gnome.desktop.sound", "event-sounds"], capture_output=True,
                            text=True, check=False).stdout.strip()
    if events == "false":
        return 0
    if which == "login":
        # GNOME may start this before PipeWire has chosen where sound goes: wait for an output (10 s at
        # most), then 3 s more, or a screen that plays the sound (HDMI) only lets the end be heard
        for _ in range(40):
            if subprocess.run(["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"], capture_output=True,
                              check=False).returncode == 0:
                break
            time.sleep(0.25)
        time.sleep(float(os.environ.get("KINOBU_SOUND_SETTLE", "3")))
    os.execvp("timeout", ["timeout", str(SOUND_LIMIT[which]), "pw-play", file])
    return 0


def user_setup() -> int:
    """At every login: a user who is new, or behind the installed version, gets their part, and a theme that was cut half way (the
    session ended, the power went) is put on whole; one who took Kinobu out (`kinobu remove user`) is left alone."""
    paths = Paths.installed()
    if paths.removed.is_file():
        return 0
    if (paths.state / "look.applying").exists():
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):       # the colours are the first thing; its pictures may take long
            subprocess.run([str(paths.command("kinobu-theme")), "refresh"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                           timeout=30)

    def read(path: Path) -> str:
        """A version file, "" when missing."""
        try:
            return path.read_text().strip()
        except OSError:
            return ""

    if read(paths.system_version) and read(paths.system_version) != read(paths.user_version):
        return terminal(str(paths.command("kinobu")), "user")
    return 0


def main(argv: list[str]) -> int:
    """Open what the first argument names."""
    what = argv[0] if argv else ""
    if what == "terminal":
        return terminal()
    if what == "files":
        if shutil.which("nautilus"):
            os.execvp("nautilus", ["nautilus", "--new-window", str(Path.home())])
        os.execvp("xdg-open", ["xdg-open", str(Path.home())])
    if what in DEFAULTS:
        return default(what)
    if what == "settings" and len(argv) > 1:
        return settings(argv[1])
    if what == "emoji":
        if shutil.which("gnome-characters"):
            os.execvp("gnome-characters", ["gnome-characters"])
        return notice("no_emoji")
    if what == "monitor":
        monitor = first(*MONITORS)
        if monitor:
            os.execvp(monitor, [monitor])
        return notice("no_monitor")
    if what == "agent":
        return agent()
    if what == "dictation":
        if shutil.which("handy"):
            os.execvp("handy", ["handy", "--toggle-transcription"])
        return notice("no_dictation")
    if what == "voice" and pressed("os.kinobu.Voice"):
        return 0
    if what in APPS:
        return run_app(APPS[what])
    if what == "grove" or what in SECTIONS:
        return run_app("grove", *([SECTIONS[what]] if what in SECTIONS else []), *argv[1:])
    if what == "repair" and len(argv) > 1 and re.fullmatch("[a-z0-9]+", argv[1]):
        return run_app("repair", argv[1])
    if what == "text":
        return run_app("text") if argv[1:] == ["read"] else screen_text()     # read: the extension's, a picture by the input
    if what == "sound":
        return sound(argv[1] if len(argv) > 1 else "")
    if what == "user-setup":
        return user_setup()
    print(USAGE, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
