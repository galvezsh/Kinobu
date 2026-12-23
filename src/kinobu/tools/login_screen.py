"""kinobu-login-screen: Kinobu's background on the login screen (GDM: before signing in, after signing out).

Ubuntu chooses that screen's theme through the alternative gdm-theme.gresource. This builds a copy of
Ubuntu's own (Yaru) with only its plain background replaced by Kinobu's picture and registers it with
a higher priority: Ubuntu's files are never changed. A file in GDM's settings folder takes Ubuntu's logo
off that screen and gives its buttons Kinobu's green. The lock screen (Super+L) is not affected.

A system service checks it at every start, before the login screen appears, and a path unit after
Ubuntu updates its theme: when Ubuntu's theme, the picture or GNOME Shell changed, or somebody who is not
root cannot read it, it is rebuilt, and when that fails Ubuntu's own login screen comes back (never a broken
one). The theme is only deleted when Ubuntu's is in its place: without either there is no login screen.

  sudo kinobu-login-screen              build it (again) and use it
  sudo kinobu-login-screen --if-needed  only when something it is built from changed
  sudo kinobu-login-screen --remove     back to Ubuntu's login screen
  kinobu-login-screen --build FILE      build the theme into FILE, changing nothing (tests)
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from kinobu.paths import Paths, files_dir

SOURCE = Path("/usr/share/gnome-shell/theme/Yaru/gnome-shell-theme.gresource")
LINK = Path("/usr/share/gnome-shell/gdm-theme.gresource")
NAME = "gdm-theme.gresource"
PRIORITY = 50                       # above Yaru's (15) and GNOME's (10)
PICTURE = "org/gnome/shell/theme/kinobu-login.jpg"
BUILD = 2                           # raise it when the CSS below changes, so every computer rebuilds
GDM_SETTINGS = Path("/usr/share/gdm/dconf/95-kinobu-login")   # read with Ubuntu's (90-debian-settings)
GDM_GENERATE = Path("/usr/share/gdm/generate-config")
GDM_TEXT = ("# Written by kinobu-login-screen: no logo under the user list, Kinobu's green accent\n"
            "[org/gnome/login-screen]\nlogo=''\n\n[org/gnome/desktop/interface]\naccent-color='green'\n")
CSS = f"""
/* Kinobu: its own background on the login screen (kinobu-login-screen) */
#lockDialogGroup {{
  background-color: #0C0F10;
  background-image: url("resource:///{PICTURE}");
  background-size: cover;
  background-position: center; }}
"""


STYLE = "/org/gnome/shell/theme/gdm.css"        # without it GNOME Shell does not start on the login screen


class BuildError(Exception):
    """The theme could not be built (the reason is the message)."""


def say(text: str) -> None:
    """A line for the person (or the journal, under systemd)."""
    print(text, flush=True)


def image() -> Path:
    """Kinobu's login picture, in the active version."""
    return files_dir() / "branding" / "login-background.jpg"


def target() -> Path:
    """The built theme."""
    return Paths.installed().login_dir / NAME


def run(*argv: str, binary: bool = False) -> str | bytes:
    """A command's output; its failure raises BuildError."""
    done = subprocess.run(argv, capture_output=True, check=False)
    if done.returncode:
        raise BuildError(f"{argv[0]} failed: {done.stderr.decode(errors='replace').strip()[:300]}")
    return done.stdout if binary else done.stdout.decode()


def resources(gresource: Path) -> list[str]:
    """The files a gresource bundle holds."""
    return [line for line in str(run("gresource", "list", str(gresource))).splitlines() if line]


def build(out: Path) -> None:
    """Ubuntu's theme with Kinobu's background, written to OUT and checked."""
    if not shutil.which("glib-compile-resources"):
        raise BuildError("glib-compile-resources is missing (package libgio-2.0-dev-bin)")
    if not SOURCE.is_file() or not image().is_file():
        raise BuildError("Ubuntu's login theme or Kinobu's picture is missing")
    wanted = resources(SOURCE)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        replaced = False
        lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<gresources>", '  <gresource prefix="/">']
        for name in wanted:
            data = run("gresource", "extract", str(SOURCE), name, binary=True)
            assert isinstance(data, bytes)
            if name.endswith(".css") and b"#lockDialogGroup" in data:
                data += CSS.encode()
                replaced = True
            path = src / name.lstrip("/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            lines.append(f"    <file>{name.lstrip('/')}</file>")
        if not replaced:
            raise BuildError("Ubuntu's theme has no login background to replace")
        picture = src / PICTURE
        picture.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(image(), picture)
        lines += [f"    <file>{PICTURE}</file>", "  </gresource>", "</gresources>"]
        xml = Path(tmp) / "theme.xml"
        xml.write_text("\n".join(lines) + "\n")
        run("glib-compile-resources", "--sourcedir", str(src), "--target", str(out), str(xml))
    missing = set(wanted) - set(resources(out))
    if missing or f"/{PICTURE}" not in resources(out):
        raise BuildError(f"the built theme lacks {', '.join(sorted(missing)) or PICTURE}")


def seen(theme: Path) -> bool:
    """True when somebody who is not root, as the login screen's own user, reads its style in the theme."""
    try:
        said = subprocess.run(["gresource", "list", str(theme)], capture_output=True, text=True, check=False,
                              user="nobody", group="nogroup", extra_groups=[]).stdout
    except (OSError, subprocess.SubprocessError, LookupError):
        return False
    return STYLE in said.splitlines()


def lasting(path: Path) -> None:
    """A file for everybody to read, on the disk before it takes its place: a power cut would leave it empty."""
    path.chmod(0o644)
    with open(path, "rb") as file:
        os.fsync(file.fileno())


def shell_version() -> str:
    """GNOME Shell's version ("" when it cannot be asked)."""
    try:
        return subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True, check=False).stdout.strip()
    except OSError:
        return ""


def stamp() -> str:
    """What the theme is built from: Ubuntu's theme, the picture, this build and GNOME Shell."""
    digest = hashlib.sha256()
    for path in (SOURCE, image()):
        digest.update(path.read_bytes() if path.is_file() else b"")
    return f"{digest.hexdigest()} v{BUILD} {shell_version()}\n"


def alternatives(*args: str) -> subprocess.CompletedProcess:
    """update-alternatives, quietly."""
    return subprocess.run(["update-alternatives", *args], capture_output=True, text=True, check=False)


def registered() -> bool:
    """True when Kinobu's theme is one of the alternatives."""
    return f"Alternative: {target()}" in alternatives("--query", NAME).stdout.splitlines()


def gdm_settings(remove: bool = False) -> None:
    """GDM's settings file (no Ubuntu logo, a green accent), written or removed; GDM rereads it. It is written apart: with one
    that is cut halfway, or that it cannot read, GDM does not start."""
    if not GDM_SETTINGS.parent.is_dir():
        return
    current = GDM_SETTINGS.read_text() if GDM_SETTINGS.is_file() else None
    if remove and current is None or not remove and current == GDM_TEXT:
        return
    if remove:
        GDM_SETTINGS.unlink()
    else:
        new = GDM_SETTINGS.parent.with_name("95-kinobu-login.new")
        new.write_text(GDM_TEXT)
        lasting(new)
        new.replace(GDM_SETTINGS)
    if os.access(GDM_GENERATE, os.X_OK):
        subprocess.run([str(GDM_GENERATE)], capture_output=True, check=False)


def release() -> bool:
    """Ubuntu's theme back in its place, and Kinobu's deleted; False, with Kinobu's still there, when it could not be (a full disk)."""
    if registered():
        alternatives("--remove", NAME, str(target()))
    if Path(os.path.realpath(LINK)).is_relative_to(os.path.realpath(target().parent)):
        return False
    shutil.rmtree(target().parent, ignore_errors=True)
    return True


def fall_back(reason: str) -> int:
    """Ubuntu's login screen back, and why (to the journal under systemd)."""
    used = "Ubuntu's is used instead" if release() else "the one of before stays"
    say(f"Kinobu's login screen could not be built ({reason}): {used}.")
    return 1


def use(if_needed: bool) -> int:
    """Build (when needed), check and register the theme; Ubuntu's comes back on any failure."""
    if os.geteuid():
        say("Run it with sudo")
        return 1
    try:
        gdm_settings()
    except OSError as error:
        say(f"The login screen's settings could not be written ({error}).")
    if not SOURCE.is_file():
        if registered():
            return fall_back("Ubuntu's login theme (Yaru) is not installed")
        say("Ubuntu's login theme (Yaru) is not installed: nothing to do")
        return 0
    folder, wanted = target().parent, stamp()
    stamp_file = folder / "built-from"
    if if_needed and registered() and seen(target()) and (stamp_file.read_text() if stamp_file.is_file() else "") == wanted:
        return 0
    new = folder / "new.gresource"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o755)
        build(new)
        lasting(new)
        if not seen(new):
            raise BuildError("the login screen cannot read it")
        new.replace(target())
        stamp_file.write_text(wanted)
    except (BuildError, OSError) as error:
        return fall_back(str(error))
    done = alternatives("--install", str(LINK), NAME, str(target()), str(PRIORITY))
    if done.returncode:
        return fall_back(done.stderr.strip() or "Ubuntu's list of themes cannot be written")
    say("Kinobu's login screen is ready: you see it when you sign out.")
    return 0


def remove() -> int:
    """Back to Ubuntu's login screen (the start-up check is turned off too: by that an update knows that it was taken out)."""
    if os.geteuid():
        say("Run it with sudo")
        return 1
    if not release():
        say("Ubuntu's login screen could not be put back (is the disk full?), so Kinobu's stays: make some room and run it again.")
        return 1
    subprocess.run(["systemctl", "disable", "--now", "kinobu-login-screen.path", "kinobu-login-screen.service"],
                   capture_output=True, check=False)
    gdm_settings(remove=True)
    say("Back to Ubuntu's login screen.")
    return 0


def main(argv: list[str]) -> int:
    """The command line. What it writes is for everybody to read, whatever the person's umask."""
    os.umask(0o022)
    option = argv[0] if argv else ""
    if option in ("", "--if-needed"):
        return use(option == "--if-needed")
    if option == "--build" and len(argv) > 1:
        try:
            build(Path(argv[1]))
        except BuildError as error:
            say(str(error))
            return 1
        return 0
    if option == "--remove":
        return remove()
    if option in ("-h", "--help"):
        say(__doc__ or "")
        return 0
    say(f"Unknown option: {option} (--help)")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
