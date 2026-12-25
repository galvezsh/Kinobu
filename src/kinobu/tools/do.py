"""kinobu-do: the safe actions that anyone, an agent too, may take on this computer. Each action is small and
reversible and needs no password. Willow's own tools (willow/) use what is here. Usage: kinobu-do <action> [arguments]   (kinobu-do help lists them)
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from kinobu.apps.i18n import texts
from kinobu.paths import ROOT, Paths

PANELS = ("applications background bluetooth color display keyboard mouse multitasking network wifi notifications "
          "online-accounts power printers privacy search sharing sound system ubuntu universal-access wacom "
          "wellbeing").split()
LOOK_PAGES = ("themes", "icons", "cursors", "fonts", "wallpapers", "sounds")      # of Grove, in its section of the look
SECTIONS = ("look", "notices", "startup", "touchpad", "face")
# What each switch says when it is on and when it is off, and the command that says it
SWITCHES = {
    "night-light": ("true", "false", "gsettings", "get", "org.gnome.settings-daemon.plugins.color", "night-light-enabled"),
    "dnd": ("false", "true", "gsettings", "get", "org.gnome.desktop.notifications", "show-banners"),
    "wifi": ("enabled", "disabled", "nmcli", "radio", "wifi"),
    "bluetooth": ("Powered: yes", "Powered: no", "bluetoothctl", "show"),
}
AT_ONCE = 5                                    # seconds in which a program that fails never opened its window
LET_GO = 0.2                                   # seconds before asking it again: the one that was closing is gone by then
SINK, SOURCE = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"
A_MICROPHONE = r'media\.class = "Audio/(Source|Duplex)'     # in what `wpctl inspect` says of one
LONGEST = 10                                   # seconds for a command: some wait for ever for what is not there
REMINDED = "KINOBU_REMINDED"                   # the text of a reminder, in the environment of its unit
USAGE = """kinobu-do volume up|down|mute|unmute|0-150    the speakers
kinobu-do mic mute|unmute                     the microphone
kinobu-do brightness up|down|1-100            the screen (laptops)
kinobu-do night-light on|off                  warmer colours at night
kinobu-do dnd on|off                          Do Not Disturb (no notification banners)
kinobu-do style dark|light                    dark or light mode (the theme's palette for it)
kinobu-do theme ID [PALETTE|dark|light] | themes   change the theme / list them and their palettes
kinobu-do grove [look|notices|startup|touchpad|face | themes|icons|cursors|fonts|wallpapers|sounds]   open Kinobu's settings
kinobu-do media play|pause|toggle|next|previous|status
kinobu-do settings PANEL                      open a page of Settings (kinobu-do settings list)
kinobu-do wifi on|off | bluetooth on|off
kinobu-do remind MINUTES TEXT | remind list | remind cancel
kinobu-do screenshot                          the screen, as a picture Willow can look at
kinobu-do status                              volume, brightness, mode, theme, Wi-Fi..."""


class Fail(Exception):
    """An action that cannot be done: its reason is printed as "Error: …"."""


@dataclass(frozen=True)
class Did:
    """What an action did: what it says, and the action that puts back the value of before ("volume", "45"),
    empty when there is none or it is not known."""

    text: str
    before: tuple[str, ...] = ()


def out(*argv: str) -> str:
    """A command's output, "" when it fails, is missing or takes too long."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, check=False, timeout=LONGEST,
                              env={**os.environ, "LC_ALL": "C.UTF-8"}).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def ok(*argv: str, longest: int | None = LONGEST, env: dict[str, str] | None = None) -> bool:
    """True when a command succeeds (its output dropped), and in time."""
    try:
        return subprocess.run(argv, capture_output=True, check=False, timeout=longest, env=env).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def need(command: str) -> None:
    """Fail when a command is missing."""
    if not shutil.which(command):
        raise Fail(f"{command} is not installed (run kinobu install again)")


def number(text: str, low: int, high: int, what: str) -> int:
    """An integer in a range, or Fail."""
    if not re.fullmatch(r"[0-9]{1,3}", text or "") or not low <= int(text) <= high:
        raise Fail(what)
    return int(text)


def on_off(value: str) -> bool:
    """on → True, off → False, else Fail."""
    if value not in ("on", "off"):
        raise Fail("say on or off")
    return value == "on"


def background(*argv: str, again: bool = False) -> None:
    """Start something that outlives this command. `again`: once more if it fails at once, as an app does when it is
    asked for a window while its last one closes (only for who lives on to see it, as Willow does)."""
    def start() -> subprocess.Popen:
        """Apart from this command."""
        try:
            return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    start_new_session=True)
        except OSError as error:
            raise Fail(f"{os.path.basename(argv[0])} is not on this computer") from error

    def watch() -> None:
        """Its first seconds: one that goes on, or that ends well, has opened it."""
        with suppress(subprocess.TimeoutExpired):
            if child.wait(AT_ONCE):
                time.sleep(LET_GO)
                start()
    child = start()
    if again:
        threading.Thread(target=watch, name="again", daemon=True).start()


def theme_cmd() -> str:
    """The kinobu-theme command."""
    return str(Paths.installed().command("kinobu-theme"))


def in_use() -> list[str]:
    """The theme, its palette and its mode; only "none" without one."""
    return out(theme_cmd(), "current").split("\t")


def volume_text() -> str:
    """"45%" or "45% (muted)"."""
    raw = out("wpctl", "get-volume", SINK)
    match = re.search(r"([0-9.]+)", raw)
    level = f"{round(float(match.group(1)) * 100)}%" if match else "?"
    return level + (" (muted)" if "MUTED" in raw else "")


def volume(arg: str) -> Did:
    """The speakers' volume."""
    before = now("mute" if arg in ("mute", "unmute") else "volume")
    if arg == "up":
        ok("wpctl", "set-volume", "-l", "1.5", SINK, "10%+")
    elif arg == "down":
        ok("wpctl", "set-volume", SINK, "10%-")
    elif arg in ("mute", "unmute"):
        ok("wpctl", "set-mute", SINK, "1" if arg == "mute" else "0")
    else:
        level = number(arg, 0, 150, "up, down, mute, unmute or 0-150")
        ok("wpctl", "set-volume", "-l", "1.5", SINK, f"{level / 100:.2f}")
    return Did(f"Volume: {volume_text()}", before)


def has_microphone() -> bool:
    """False with none: PipeWire then gives the speakers in its place, and muting it would mute them."""
    return re.search(A_MICROPHONE, out("wpctl", "inspect", SOURCE)) is not None


def microphone_text() -> str:
    """"on", "muted" or "none"."""
    return "none" if not has_microphone() else "muted" if "MUTED" in out("wpctl", "get-volume", SOURCE) else "on"


def mic(arg: str) -> Did:
    """The microphone, muted or not."""
    if arg not in ("mute", "unmute"):
        raise Fail("mic mute or mic unmute")
    if not has_microphone():
        raise Fail("this computer has no microphone connected")
    before = now("mic")
    ok("wpctl", "set-mute", SOURCE, "1" if arg == "mute" else "0")
    return Did("Microphone muted." if arg == "mute" else "Microphone on.", before)


def now(what: str) -> tuple[str, ...]:
    """The value that something has now, as the action that would set it: volume, mute, mic, brightness,
    night-light, dnd, theme, wifi or bluetooth. Empty when it cannot be read."""
    if what == "volume":
        level = re.match(r"([0-9]+)%", volume_text())
        return (what, str(min(int(level[1]), 150))) if level else ()
    if what in ("mute", "mic"):
        raw = out("wpctl", "get-volume", SINK if what == "mute" else SOURCE)
        return ("volume" if what == "mute" else what, "mute" if "MUTED" in raw else "unmute") if raw else ()
    if what == "brightness":
        level = re.fullmatch(r"([0-9]+)%", brightness_text())
        return (what, str(max(int(level[1]), 1))) if level else ()
    if what == "theme":
        fields = in_use()
        if len(fields) > 1 and fields[1] != "-":
            return (what, fields[0], "--palette", fields[1])     # some palettes are called "dark" or "light"
        scheme = out("gsettings", "get", "org.gnome.desktop.interface", "color-scheme")
        return ("style", "dark" if "dark" in scheme else "light") if scheme else ()
    on, off, *command = SWITCHES[what]
    found = re.search(rf"\b({on}|{off})\b", out(*command))
    return (what, "on" if found[1] == on else "off") if found else ()


def has_backlight() -> bool:
    """True when the screen's brightness can be set (laptops)."""
    return bool(shutil.which("brightnessctl")) and "backlight" in out("brightnessctl", "-l", "-c", "backlight")


def brightness_text() -> str:
    """"60%"."""
    fields = out("brightnessctl", "-c", "backlight", "-m").split(",")
    return fields[3] if len(fields) > 3 else "?"


def brightness(arg: str) -> Did:
    """The screen's brightness."""
    need("brightnessctl")
    if not has_backlight():
        raise Fail("this screen has no brightness control (on a desktop, use the monitor's buttons)")
    before = now("brightness")
    if arg in ("up", "down"):
        ok("brightnessctl", "-q", "-c", "backlight", "set", "10%+" if arg == "up" else "10%-")
    else:
        ok("brightnessctl", "-q", "-c", "backlight", "set", f"{number(arg, 1, 100, 'up, down or 1-100')}%")
    return Did(f"Brightness: {brightness_text()}", before)


def night_light(arg: str) -> Did:
    """Warmer colours at night."""
    value, before = "true" if on_off(arg) else "false", now("night-light")
    ok("gsettings", "set", "org.gnome.settings-daemon.plugins.color", "night-light-enabled", value)
    return Did(f"Night light {arg}.", before)


def dnd(arg: str) -> Did:
    """Do Not Disturb: no notification banners."""
    value, before = "false" if on_off(arg) else "true", now("dnd")
    ok("gsettings", "set", "org.gnome.desktop.notifications", "show-banners", value)
    return Did(f"Do Not Disturb {arg}.", before)


def wifi(arg: str) -> Did:
    """The Wi-Fi radio. It says nothing when it did not answer."""
    value, before = "on" if on_off(arg) else "off", now("wifi")
    return Did(f"Wi-Fi {arg}.", before) if ok("nmcli", "radio", "wifi", value) else Did("")


def has_bluetooth() -> bool:
    """True when there is an adapter. With none, bluetoothctl waits for its service for ever."""
    return any(Path("/sys/class/bluetooth").glob("hci*"))


def bluetooth(arg: str) -> Did:
    """The Bluetooth adapter."""
    value = "on" if on_off(arg) else "off"
    if not has_bluetooth():
        raise Fail("this computer has no Bluetooth adapter, or it is not recognised")
    before = now("bluetooth")
    if not ok("bluetoothctl", "power", value):
        raise Fail("no Bluetooth adapter answered")
    return Did(f"Bluetooth {arg}.", before)


def style(arg: str) -> Did:
    """Dark or light: the theme's palette for it, or GNOME's colour scheme."""
    if arg not in ("dark", "light"):
        raise Fail("say dark or light")
    current, before = in_use()[0], now("theme")
    if current and current != "none" and ok(theme_cmd(), "set", current, "--mode", arg, longest=None):     # it may download
        return Did(f"Now {arg} ({' '.join(in_use()[:2])}). "
                   "Open apps change when they open again.", before)
    ok("gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-dark" if arg == "dark" else "prefer-light")
    return Did(f"Now {arg}.", before)


def theme(args: list[str]) -> Did:
    """Change the theme (and its palette or mode)."""
    if not args:
        raise Fail("theme ID [PALETTE|dark|light] (kinobu-do themes lists them)")
    extra = args[1:3] if args[1:2] == ["--palette"] else [] if len(args) < 2 else ["--mode", args[1]] if args[1] in ("dark", "light") else ["--palette", args[1]]
    before = now("theme")
    done = subprocess.run([theme_cmd(), "set", args[0], *extra], capture_output=True, text=True, check=False)
    return Did("\n".join((done.stdout + done.stderr).strip().splitlines()[-3:]), () if done.returncode else before)


def grove(page: str) -> Did:
    """Opens Grove, Kinobu's settings: on a section, or on one of the pages of the look."""
    if page and page not in (*SECTIONS, *LOOK_PAGES):
        raise Fail(", ".join((*SECTIONS, *LOOK_PAGES)))
    background(str(Paths.installed().command("kinobu-launch")), "grove", *(["look", page] if page in LOOK_PAGES else [page] if page else []))
    return Did("Grove, Kinobu's settings, is open.")


def settings(page: str) -> Did:
    """Opens a page of Settings, or lists them."""
    if page in ("", "list"):
        return Did("Pages: " + " ".join(PANELS))
    if page not in PANELS:
        raise Fail("unknown page (kinobu-do settings list)")
    background("gnome-control-center", page)
    return Did(f"Settings is open on {page}.")


def media(arg: str) -> Did:
    """Music and video players (MPRIS)."""
    need("playerctl")
    actions = {"play": "play", "pause": "pause", "toggle": "play-pause", "next": "next", "previous": "previous",
               "status": ""}
    if arg not in actions:
        raise Fail("play, pause, toggle, next, previous or status")
    if actions[arg] and not ok("playerctl", actions[arg]):
        raise Fail("no music or video player is open")
    time.sleep(0.3)
    state = out("playerctl", "status") or "Stopped"
    return Did(f"{state}: {out('playerctl', 'metadata', '--format', '{{artist}} - {{title}}')}")


def one_line(text: str, limit: int = 200) -> str:
    """One line, trimmed, at most limit characters."""
    return " ".join(text.split())[:limit]


def reminders() -> Did:
    """The reminders that are waiting, one per line."""
    lines = []
    for unit in re.findall(r"kinobu-remind-\S+\.timer", out("systemctl", "--user", "list-timers", "kinobu-remind-*",
                                                           "--no-legend")):
        given = out("systemctl", "--user", "show", "-p", "Environment", "--value", unit.removesuffix(".timer") + ".service")
        text = re.sub(r"\\([$`])", r"\1", " ".join(shlex.split(given))).removeprefix(f"{REMINDED}=")     # as systemd writes it, for a shell
        lines.append(f"{text} — {out('systemctl', '--user', 'show', '-p', 'NextElapseUSecRealtime', '--value', unit)}")
    return Did("\n".join(lines) or "No reminders.")


def remind(args: list[str]) -> Did:
    """A notification in N minutes (a transient user timer), or the list, or cancel them all (or the one named)."""
    if args[:1] == ["list"]:
        return reminders()
    if args[:1] == ["cancel"]:
        one = args[1] if len(args) > 1 and re.fullmatch(r"kinobu-remind-[0-9]+", args[1]) else ""
        ok("systemctl", "--user", "stop", f"{one or 'kinobu-remind-*'}.timer")
        return Did("Reminder cancelled." if one else "Reminders cancelled.")
    minutes = number(args[0] if args else "", 1, 999, "remind MINUTES TEXT (1-999 minutes)")
    text = one_line(" ".join(args[1:]))
    if not text:
        raise Fail("what should I remind you of?")
    script = (f'notify-send -a Willow -i os.kinobu.Voice -u critical -- "$1" "${REMINDED}"; '
              "canberra-gtk-play --id=alarm-clock-elapsed >/dev/null 2>&1")
    unit = f"kinobu-remind-{time.time_ns()}"
    # The text by the environment: every user can read a command line, and the journal keeps the description. By the hour, and not
    # "in so many minutes": systemd does not count those that the computer sleeps, and by itself it may take one more
    if not ok("systemd-run", "--user", "--quiet", "--collect", "--expand-environment=no", f"--on-calendar=@{round(time.time()) + 60 * minutes}",
              "--timer-property=AccuracySec=1s", f"--unit={unit}", "--description=A reminder", f"--setenv={REMINDED}",
              "/bin/sh", "-c", script, "_", texts("launch")["reminder"], env={**os.environ, REMINDED: text}):
        raise Fail("the reminder could not be set")
    return Did(f"Reminder in {minutes} minutes: {text}", ("remind", "cancel", unit))


def screenshot() -> Did:
    """The screen's picture (the text is its path) through the screenshot portal (GNOME asks the user once and remembers)."""
    cache = Path.home() / ".cache" / "kinobu" / "willow"
    cache.mkdir(parents=True, exist_ok=True)
    cache.chmod(0o700)
    file = cache / "screen.png"
    file.unlink(missing_ok=True)
    done = subprocess.run([sys.executable, "-I", "-X", "utf8", str(ROOT / "src" / "kinobu" / "run.py"), "screenshot",
                           str(file)], capture_output=True, text=True, check=False)
    if not file.is_file() or not file.stat().st_size:
        raise Fail((done.stdout + done.stderr).strip().removeprefix("Error: ") or "no screenshot")
    return Did(str(file))


def status() -> Did:
    """What the computer is set to now."""
    lines = []
    lines.append(f"Volume: {volume_text()}")
    lines.append(f"Microphone: {microphone_text()}")
    if has_backlight():
        lines.append(f"Brightness: {brightness_text()}")
    lines.append(f"Mode: {out('gsettings', 'get', 'org.gnome.desktop.interface', 'color-scheme').strip(chr(39))}")
    lines.append(f"Theme: {' '.join(in_use()) or 'none'}")
    lines.append(f"Night light: {out('gsettings', 'get', 'org.gnome.settings-daemon.plugins.color', 'night-light-enabled')}")
    banners = out("gsettings", "get", "org.gnome.desktop.notifications", "show-banners")
    lines.append(f"Do Not Disturb: {'on' if banners == 'false' else 'off'}")
    lines.append(f"Wi-Fi: {out('nmcli', 'radio', 'wifi')}")
    powered = re.search(r"Powered:\s*(\S+)", out("bluetoothctl", "show")) if has_bluetooth() else None
    lines.append(f"Bluetooth: {powered.group(1) if powered else 'not available'}")
    return Did("\n".join(lines))


def of_first(do: Callable[[str], Did]) -> Callable[[list[str]], Did]:
    """An action that takes one argument ("" when it is missing), as one that takes them all."""
    return lambda args: do(args[0] if args else "")


ACTIONS: dict[str, Callable[[list[str]], Did]] = {
    "volume": of_first(volume), "mic": of_first(mic), "brightness": of_first(brightness),
    "night-light": of_first(night_light), "dnd": of_first(dnd), "style": of_first(style), "theme": theme,
    "themes": lambda _args: Did(out(theme_cmd(), "list")), "grove": of_first(grove), "media": of_first(media),
    "settings": of_first(settings), "wifi": of_first(wifi), "bluetooth": of_first(bluetooth), "remind": remind,
    "screenshot": lambda _args: screenshot(), "status": lambda _args: status(),
}


def main(argv: list[str]) -> int:
    """Do the action named by the first argument, and print what it says."""
    action = argv[0] if argv else "help"
    if action not in ACTIONS:
        print(USAGE)
        return 0 if action in ("help", "-h", "--help") else 1
    try:
        text, code = ACTIONS[action](argv[1:]).text, 0
    except Fail as error:
        text, code = f"Error: {error}", 1
    if text:
        print(text, flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
