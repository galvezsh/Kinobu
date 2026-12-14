"""kinobu-do: the safe actions Willow (and anyone) may take on this computer. Each action is small and
reversible and needs no password; the voice assistant is allowed this command and nothing else that
changes things. Usage: kinobu-do <action> [arguments]   (kinobu-do help lists them)
"""

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from kinobu.paths import ROOT, Paths

PANELS = ("applications background bluetooth color display keyboard mouse multitasking network wifi notifications "
          "online-accounts power printers privacy search sharing sound system ubuntu universal-access wacom "
          "wellbeing").split()
SEASONS_PAGES = ("themes", "icons", "cursors", "fonts", "wallpapers", "sounds")
SINK, SOURCE = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"
A_MICROPHONE = r'media\.class = "Audio/(Source|Duplex)'     # in what `wpctl inspect` says of one
LONGEST = 10                                   # seconds for a command: some wait for ever for what is not there
USAGE = """kinobu-do volume up|down|mute|unmute|0-150    the speakers
kinobu-do mic mute|unmute                     the microphone
kinobu-do brightness up|down|1-100            the screen (laptops)
kinobu-do night-light on|off                  warmer colours at night
kinobu-do dnd on|off                          Do Not Disturb (no notification banners)
kinobu-do style dark|light                    dark or light mode (the theme's palette for it)
kinobu-do theme ID [PALETTE|dark|light] | themes   change the theme / list them and their palettes
kinobu-do seasons [icons|cursors|fonts|wallpapers|sounds]   open Seasons
kinobu-do media play|pause|toggle|next|previous|status
kinobu-do settings PANEL                      open a page of Settings (kinobu-do settings list)
kinobu-do wifi on|off | bluetooth on|off
kinobu-do remind MINUTES TEXT | remind list | remind cancel
kinobu-do screenshot                          the screen, as a picture Willow can look at
kinobu-do status                              volume, brightness, mode, theme, Wi-Fi..."""


class Fail(Exception):
    """An action that cannot be done: its reason is printed as "Error: …"."""


def say(text: str) -> None:
    """A line of the answer."""
    print(text, flush=True)


def out(*argv: str) -> str:
    """A command's output, "" when it fails, is missing or takes too long."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, check=False, timeout=LONGEST,
                              env={**os.environ, "LC_ALL": "C.UTF-8"}).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def ok(*argv: str, longest: int | None = LONGEST) -> bool:
    """True when a command succeeds (its output dropped), and in time."""
    try:
        return subprocess.run(argv, capture_output=True, check=False, timeout=longest).returncode == 0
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


def background(*argv: str) -> None:
    """Start something that outlives this command."""
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def theme_cmd() -> str:
    """The kinobu-theme command."""
    return str(Paths.installed().command("kinobu-theme"))


def volume_text() -> str:
    """"45%" or "45% (muted)"."""
    raw = out("wpctl", "get-volume", SINK)
    match = re.search(r"([0-9.]+)", raw)
    level = f"{round(float(match.group(1)) * 100)}%" if match else "?"
    return level + (" (muted)" if "MUTED" in raw else "")


def volume(arg: str) -> None:
    """The speakers' volume."""
    if arg == "up":
        ok("wpctl", "set-volume", "-l", "1.5", SINK, "10%+")
    elif arg == "down":
        ok("wpctl", "set-volume", SINK, "10%-")
    elif arg in ("mute", "unmute"):
        ok("wpctl", "set-mute", SINK, "1" if arg == "mute" else "0")
    else:
        level = number(arg, 0, 150, "up, down, mute, unmute or 0-150")
        ok("wpctl", "set-volume", "-l", "1.5", SINK, f"{level / 100:.2f}")
    say(f"Volume: {volume_text()}")


def has_microphone() -> bool:
    """False with none: PipeWire then gives the speakers in its place, and muting it would mute them."""
    return re.search(A_MICROPHONE, out("wpctl", "inspect", SOURCE)) is not None


def microphone_text() -> str:
    """"on", "muted" or "none"."""
    return "none" if not has_microphone() else "muted" if "MUTED" in out("wpctl", "get-volume", SOURCE) else "on"


def mic(arg: str) -> None:
    """The microphone, muted or not."""
    if arg not in ("mute", "unmute"):
        raise Fail("mic mute or mic unmute")
    if not has_microphone():
        raise Fail("this computer has no microphone connected")
    ok("wpctl", "set-mute", SOURCE, "1" if arg == "mute" else "0")
    say("Microphone muted." if arg == "mute" else "Microphone on.")


def has_backlight() -> bool:
    """True when the screen's brightness can be set (laptops)."""
    return bool(shutil.which("brightnessctl")) and "backlight" in out("brightnessctl", "-l", "-c", "backlight")


def brightness_text() -> str:
    """"60%"."""
    fields = out("brightnessctl", "-c", "backlight", "-m").split(",")
    return fields[3] if len(fields) > 3 else "?"


def brightness(arg: str) -> None:
    """The screen's brightness."""
    need("brightnessctl")
    if not has_backlight():
        raise Fail("this screen has no brightness control (on a desktop, use the monitor's buttons)")
    if arg in ("up", "down"):
        ok("brightnessctl", "-q", "-c", "backlight", "set", "10%+" if arg == "up" else "10%-")
    else:
        ok("brightnessctl", "-q", "-c", "backlight", "set", f"{number(arg, 1, 100, 'up, down or 1-100')}%")
    say(f"Brightness: {brightness_text()}")


def has_bluetooth() -> bool:
    """True when there is an adapter. With none, bluetoothctl waits for its service for ever."""
    return any(Path("/sys/class/bluetooth").glob("hci*"))


def bluetooth(arg: str) -> None:
    """The Bluetooth adapter."""
    value = "on" if on_off(arg) else "off"
    if not has_bluetooth():
        raise Fail("this computer has no Bluetooth adapter, or it is not recognised")
    if not ok("bluetoothctl", "power", value):
        raise Fail("no Bluetooth adapter answered")
    say(f"Bluetooth {arg}.")


def style(arg: str) -> None:
    """Dark or light: the theme's palette for it, or GNOME's colour scheme."""
    if arg not in ("dark", "light"):
        raise Fail("say dark or light")
    current = (out(theme_cmd(), "current").split() or [""])[0]
    if current and current != "none" and ok(theme_cmd(), "set", current, "--mode", arg, longest=None):     # it may download
        say(f"Now {arg} ({' '.join(out(theme_cmd(), 'current').split()[:2])}). Open apps change when they open again.")
        return
    ok("gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-dark" if arg == "dark" else "prefer-light")
    say(f"Now {arg}.")


def theme(args: list[str]) -> None:
    """Change the theme (and its palette or mode)."""
    if not args:
        raise Fail("theme ID [PALETTE|dark|light] (kinobu-do themes lists them)")
    extra = [] if len(args) < 2 else ["--mode", args[1]] if args[1] in ("dark", "light") else ["--palette", args[1]]
    done = subprocess.run([theme_cmd(), "set", args[0], *extra], capture_output=True, text=True, check=False)
    for line in (done.stdout + done.stderr).strip().splitlines()[-3:]:
        say(line)


def media(arg: str) -> None:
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
    say(f"{state}: {out('playerctl', 'metadata', '--format', '{{artist}} - {{title}}')}")


def one_line(text: str, limit: int = 200) -> str:
    """One line, trimmed, at most limit characters."""
    return " ".join(text.split())[:limit]


def remind(args: list[str]) -> None:
    """A notification in N minutes (a transient user timer), or the list, or cancel them all."""
    if args[:1] == ["list"]:
        timers = re.findall(r"kinobu-remind-\S+\.timer", out("systemctl", "--user", "list-timers", "kinobu-remind-*",
                                                              "--no-legend"))
        if not timers:
            say("No reminders.")
        for unit in timers:
            text = out("systemctl", "--user", "show", "-p", "Description", "--value",
                       unit.removesuffix(".timer") + ".service").removeprefix("Reminder: ")
            say(f"{text} — {out('systemctl', '--user', 'show', '-p', 'NextElapseUSecRealtime', '--value', unit)}")
        return
    if args[:1] == ["cancel"]:
        ok("systemctl", "--user", "stop", "kinobu-remind-*.timer")
        say("Reminders cancelled.")
        return
    minutes = number(args[0] if args else "", 1, 999, "remind MINUTES TEXT (1-999 minutes)")
    text = one_line(" ".join(args[1:]))
    if not text:
        raise Fail("what should I remind you of?")
    title = "Recordatorio" if os.environ.get("LANG", "").startswith("es") else "Reminder"
    script = ('notify-send -a Willow -i os.kinobu.Voice -u critical -- "$1" "$2"; '
              "canberra-gtk-play --id=alarm-clock-elapsed >/dev/null 2>&1")
    if not ok("systemd-run", "--user", "--quiet", "--collect", "--expand-environment=no", f"--on-active={minutes}m",
              f"--unit=kinobu-remind-{time.time_ns()}", f"--description=Reminder: {text}",
              "/bin/sh", "-c", script, "_", title, text):
        raise Fail("the reminder could not be set")
    say(f"Reminder in {minutes} minutes: {text}")


def screenshot() -> None:
    """The screen through the screenshot portal (GNOME asks the user once and remembers)."""
    cache = Path.home() / ".cache" / "kinobu" / "willow"
    cache.mkdir(parents=True, exist_ok=True)
    cache.chmod(0o700)
    file = cache / "screen.png"
    file.unlink(missing_ok=True)
    done = subprocess.run([sys.executable, "-I", "-X", "utf8", str(ROOT / "src" / "kinobu" / "run.py"), "screenshot",
                           str(file)], capture_output=True, text=True, check=False)
    if not file.is_file() or not file.stat().st_size:
        raise Fail((done.stdout + done.stderr).strip().removeprefix("Error: ") or "no screenshot")
    say(str(file))


def status() -> None:
    """What the computer is set to now."""
    say(f"Volume: {volume_text()}")
    say(f"Microphone: {microphone_text()}")
    if has_backlight():
        say(f"Brightness: {brightness_text()}")
    say(f"Mode: {out('gsettings', 'get', 'org.gnome.desktop.interface', 'color-scheme').strip(chr(39))}")
    say(f"Theme: {out(theme_cmd(), 'current') or 'none'}")
    say(f"Night light: {out('gsettings', 'get', 'org.gnome.settings-daemon.plugins.color', 'night-light-enabled')}")
    banners = out("gsettings", "get", "org.gnome.desktop.notifications", "show-banners")
    say(f"Do Not Disturb: {'on' if banners == 'false' else 'off'}")
    say(f"Wi-Fi: {out('nmcli', 'radio', 'wifi')}")
    powered = re.search(r"Powered:\s*(\S+)", out("bluetoothctl", "show")) if has_bluetooth() else None
    say(f"Bluetooth: {powered.group(1) if powered else 'not available'}")


def act(action: str, args: list[str]) -> int:
    """Do one action."""
    first = args[0] if args else ""
    if action == "volume":
        volume(first)
    elif action == "mic":
        mic(first)
    elif action == "brightness":
        brightness(first)
    elif action == "night-light":
        ok("gsettings", "set", "org.gnome.settings-daemon.plugins.color", "night-light-enabled",
           "true" if on_off(first) else "false")
        say(f"Night light {first}.")
    elif action == "dnd":
        ok("gsettings", "set", "org.gnome.desktop.notifications", "show-banners", "false" if on_off(first) else "true")
        say(f"Do Not Disturb {first}.")
    elif action == "style":
        style(first)
    elif action == "theme":
        theme(args)
    elif action == "themes":
        say(out(theme_cmd(), "list"))
    elif action == "seasons":
        if first and first not in SEASONS_PAGES:
            raise Fail("icons, cursors, fonts, wallpapers or sounds")
        background(str(Paths.installed().command("kinobu-launch")), "themes", *([first] if first else []))
        say("Seasons is open.")
    elif action == "media":
        media(first)
    elif action == "settings":
        if first in ("", "list"):
            say("Pages: " + " ".join(PANELS))
            return 0
        if first not in PANELS:
            raise Fail("unknown page (kinobu-do settings list)")
        background("gnome-control-center", first)
        say(f"Settings is open on {first}.")
    elif action == "wifi":
        if ok("nmcli", "radio", "wifi", "on" if on_off(first) else "off"):
            say(f"Wi-Fi {first}.")
    elif action == "bluetooth":
        bluetooth(first)
    elif action == "remind":
        remind(args)
    elif action == "screenshot":
        screenshot()
    elif action == "status":
        status()
    elif action in ("help", "-h", "--help"):
        say(USAGE)
    else:
        say(USAGE)
        return 1
    return 0


def main(argv: list[str]) -> int:
    """Run the action named by the first argument."""
    try:
        return act(argv[0] if argv else "help", argv[1:])
    except Fail as error:
        say(f"Error: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
