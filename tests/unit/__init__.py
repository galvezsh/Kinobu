"""Unit tests: src/ goes on sys.path before any test imports kinobu, and the computer of whoever runs them is out of their reach: the home, the
session (its bus, its screen, its sound) and the programs that change something. One left the author's voice off, another put their theme again."""

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

REAL = dict(os.environ)                                     # for who looks from outside that nothing there has changed
NOBODY = Path(tempfile.mkdtemp(prefix="kinobu-tests-"))     # a test that forgets to say where writes here
atexit.register(shutil.rmtree, NOBODY, ignore_errors=True)
PRIVATE = "KINOBU_TEST_PRIVATE"                             # said by who runs a test in a session and a home that it has made
if PRIVATE not in os.environ:
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        os.environ.pop(name, None)
    (NOBODY / "run").mkdir(mode=0o700)
    os.environ.update(HOME=str(NOBODY), XDG_RUNTIME_DIR=str(NOBODY / "run"), DBUS_SESSION_BUS_ADDRESS=f"unix:path={NOBODY}/run/bus")

# What a test may start of the computer's: it only reads, asks a session that is not there, or works in the folder that it is given. The rest (sudo,
# Kinobu's own, the sound's…) only as a made-up one, in a temporary folder
MAY = frozenset(("bash", "cat", "curl", "dbus-run-session", "dconf", "echo", "false", "gcc", "git", "glib-compile-resources", "gpg", "gpgconf", "gpgv",
                 "gresource", "node", "openssl", "pdftoppm", "pdftotext", "printf", "sh", "sleep", "tar", "tesseract", "tinysparql", "true",
                 "update-alternatives", "yes", "zstd", Path(sys.executable).name))
THERE = frozenset(("chmod", "mkdir"))                       # and these, only for what is in a temporary folder
which = shutil.which                                        # as it is: some tests put another


class Reached(BaseException):
    """A test was about to start a program of the real computer: no `except Exception` of the code hides it."""


def made_up(path: str | os.PathLike | None) -> bool:
    """In a temporary folder."""
    return path is not None and Path(os.fsdecode(path)).is_relative_to(tempfile.gettempdir())


def barrier(event: str, args: tuple) -> None:
    """Nothing is started that is neither made up nor in the list."""
    if event == "subprocess.Popen":
        program, env = args[0], args[3]
    elif event in ("os.exec", "os.posix_spawn"):
        program, env = args[0], args[2]
    else:
        return
    found = which(os.fspath(program), path=(os.environ if env is None else env).get("PATH"))
    if found is None or made_up(found):
        return
    name = Path(os.fsdecode(found)).name
    if name not in MAY and not (name in THERE and all(made_up(one) for one in args[1] if os.fsdecode(one).startswith("/"))):
        raise Reached(f"{found} {args[1]!r:.300}")


sys.addaudithook(barrier)

from kinobu.willow import settings  # noqa: E402

settings.agent_path = lambda: None             # no real Claude Code, which would spend the person's plan
