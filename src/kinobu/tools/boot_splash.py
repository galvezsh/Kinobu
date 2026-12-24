"""kinobu-boot-splash: the maker's logo with Kinobu's small rings turning under it while the computer
starts and shuts down (Plymouth), instead of Ubuntu's spinner and logo.

Ubuntu chooses the boot splash through the alternative default.plymouth (its own, bgrt, in automatic
mode). This copies Kinobu's theme (the two-step module Ubuntu uses, with Kinobu's frames) to
/usr/share/plymouth/themes/kinobu, a folder no package owns, and selects it by hand: Ubuntu's updates
re-register bgrt but never change a choice made by hand. The start-up image is then rebuilt
(update-initramfs), and every later rebuild (each new kernel) keeps Kinobu's.

  sudo kinobu-boot-splash              install it (again) and use it
  sudo kinobu-boot-splash --if-needed  only when Kinobu's frames changed or it is not in use
  sudo kinobu-boot-splash --remove     back to Ubuntu's boot splash
  kinobu-boot-splash --build DIR       assemble the theme into DIR, changing nothing (tests)
"""

import hashlib
import os
import shutil
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

from kinobu.paths import files_dir

THEMES = Path("/usr/share/plymouth/themes")
TARGET = THEMES / "kinobu"
FILE = TARGET / "kinobu.plymouth"
LINK = THEMES / "default.plymouth"
NAME = "default.plymouth"
PRIORITY = 150
UBUNTU = THEMES / "spinner"          # the password box's pictures (plymouth-theme-spinner)
PICTURES = ("entry.png", "bullet.png", "lock.png", "keyboard.png", "keymap-render.png", "capslock.png")


def say(text: str) -> None:
    """A line for the person."""
    print(text, flush=True)


def source() -> Path:
    """Kinobu's frames, in the active version."""
    return files_dir() / "branding" / "plymouth"


def frames() -> list[Path]:
    """The theme file and the frames (tools/plymouth.py draws them)."""
    return sorted(p for p in source().iterdir() if p.is_file()) if source().is_dir() else []


def build(out: Path) -> None:
    """Kinobu's frames, the theme file and Ubuntu's password pictures in OUT."""
    if not (source() / "kinobu.plymouth").is_file() or not (source() / "throbber-0001.png").is_file():
        raise FileNotFoundError(f"Kinobu's boot frames are missing ({source()})")
    out.mkdir(parents=True, exist_ok=True)
    for frame in frames():
        shutil.copyfile(frame, out / frame.name)
    for picture in PICTURES:
        if (UBUNTU / picture).is_file():
            shutil.copyfile(UBUNTU / picture, out / picture)


def stamp() -> str:
    """What the theme is built from."""
    digest = hashlib.sha256()
    for frame in frames():
        digest.update(frame.name.encode() + b"\0" + frame.read_bytes())
    return digest.hexdigest() + "\n"


def alternatives(*args: str) -> subprocess.CompletedProcess:
    """update-alternatives, quietly."""
    return subprocess.run(["update-alternatives", *args], capture_output=True, text=True, check=False)


def in_use() -> bool:
    """True when Kinobu's theme is the boot splash."""
    return f"Value: {FILE}" in alternatives("--query", NAME).stdout.splitlines()


def use(if_needed: bool) -> int:
    """Install the theme (when needed), choose it by hand and rebuild the start-up image."""
    if os.geteuid():
        say("Run it with sudo")
        return 1
    if not THEMES.is_dir() or not shutil.which("update-initramfs"):
        say("Plymouth is not installed: nothing to do")
        return 0
    built = TARGET / "built-from"
    if if_needed and in_use() and (built.read_text() if built.is_file() else "") == stamp():
        return 0
    new = TARGET.with_name("kinobu.new")
    shutil.rmtree(new, ignore_errors=True)
    try:
        build(new)
    except OSError as error:
        shutil.rmtree(new, ignore_errors=True)
        with suppress(OSError):
            TARGET.mkdir(exist_ok=True)                # nobody took it out: with its folder there, the next update tries again
        say(str(error))
        return 1
    for path in (new, *new.iterdir()):
        path.chmod(0o755 if path.is_dir() else 0o644)
    shutil.rmtree(TARGET, ignore_errors=True)
    new.rename(TARGET)
    alternatives("--install", str(LINK), NAME, str(FILE), str(PRIORITY))
    alternatives("--set", NAME, str(FILE))
    say("Rebuilding the start-up image (about a minute)…")
    if subprocess.run(["update-initramfs", "-u"], check=False).returncode:
        say("The start-up image could not be rebuilt: the boot splash changes after the next kernel update")
        return 1
    built.write_text(stamp())                          # the last thing: a run that is cut does it all again
    say("Kinobu's boot splash is ready: you see it the next time the computer starts.")
    return 0


def remove() -> int:
    """Back to Ubuntu's boot splash (the alternative returns to automatic)."""
    if os.geteuid():
        say("Run it with sudo")
        return 1
    if f"Alternative: {FILE}" in alternatives("--query", NAME).stdout.splitlines():
        alternatives("--remove", NAME, str(FILE))
        if f"Alternative: {FILE}" in alternatives("--query", NAME).stdout.splitlines():
            say("Ubuntu's boot splash could not be put back (is the disk full?), so Kinobu's stays: make some room and run it again.")
            return 1
    say("Rebuilding the start-up image (about a minute)…")
    failed = subprocess.run(["update-initramfs", "-u"], check=False).returncode
    shutil.rmtree(TARGET, ignore_errors=True)          # the last thing: a run that is cut finds it and does it all again
    say("The start-up image could not be rebuilt: it changes after the next kernel update" if failed else
        "Back to Ubuntu's boot splash.")
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    """The command line."""
    option = argv[0] if argv else ""
    if option in ("", "--if-needed"):
        return use(option == "--if-needed")
    if option == "--build" and len(argv) > 1:
        try:
            build(Path(argv[1]))
        except OSError as error:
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
