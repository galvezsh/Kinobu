"""Block "own": Ripple, Echo and the text of the screen, and what Kinobu puts inside GNOME Shell for them and for the theme. It runs in
updates too, unlike "desktop", whose settings are the user's after the first install."""

import hashlib
from pathlib import Path

from kinobu import catalogue
from kinobu.blocks.common import packages_step, render, system_file
from kinobu.engine.step import Block, Change, Ctx, Step
from kinobu.paths import files_dir
from kinobu.system.dconf import from_gvariant, to_gvariant

OWN_EXTENSION = "shell@kinobu.os"          # files/extension: the panels' colours, the gestures, the notices, the screen's text
SCROLL_LIBRARY = "libkinobu-scroll.so"     # files/scroll; its name is also in apps/ripple_settings.py
USER_THEMES = "user-theme@gnome-shell-extensions.gcampax.github.com"
USER_THEME = "/org/gnome/shell/extensions/user-theme/name"     # the theme chosen in it
ENABLED, DISABLED = "/org/gnome/shell/enabled-extensions", "/org/gnome/shell/disabled-extensions"


def extension_dir(ctx: Ctx) -> Path:
    """Where Kinobu's extension is, for every user."""
    return ctx.paths.prefix / "share/gnome-shell/extensions" / OWN_EXTENSION


def own_extension_step(ctx: Ctx) -> Step:
    """Kinobu's extension for every user of the computer, the same files as this version's."""
    source = files_dir() / "extension" / OWN_EXTENSION
    target = extension_dir(ctx)

    def check(c: Ctx) -> Change | None:
        """A file missing, different or no longer ours → a change."""
        wanted = {f.name: f.read_bytes() for f in source.iterdir()}
        now = {name: c.sys.files.read_bytes(target / name) for name in c.sys.files.listdir(target)}
        return None if now == wanted else Change("Kinobu's GNOME extension installed")

    def apply(c: Ctx) -> None:
        """Copy the folder whole; GNOME reads it at the next login."""
        c.sys.files.install_tree(source, target)
        c.ui.report.need_reboot("new GNOME extensions (logging out is enough)")

    return Step("own.extension", "Kinobu's GNOME extension (the panels' colours, the gestures, the notices)",
                check, apply, root=True)


def scroll_step(ctx: Ctx) -> Step:
    """The small library Ripple's scroll speed needs (files/scroll), built here: GNOME Shell only loads it for
    the users who choose a speed."""
    source = files_dir() / "scroll" / "kinobu-scroll.c"
    folder = ctx.paths.prefix / "lib/kinobu"
    stamp = hashlib.sha256(source.read_bytes()).hexdigest() + "\n"

    def check(c: Ctx) -> Change | None:
        """Not there, or built from another source → a change."""
        built = c.sys.files.is_file(folder / SCROLL_LIBRARY) and c.sys.files.read_text(folder / "scroll.sha256") == stamp
        return None if built else Change("Ripple can change the scroll speed")

    def apply(c: Ctx) -> None:
        """Build it and put it in place whole (GNOME Shell may have the old one open)."""
        out = c.sys.files.temp_file(SCROLL_LIBRARY)
        c.sys.proc.run(["gcc", "-O2", "-Wall", "-fPIC", "-shared", "-fvisibility=hidden", "-Wl,-z,relro,-z,now",
                        "-o", str(out), str(source)], live=False)
        c.sys.files.put(folder / SCROLL_LIBRARY, out.read_bytes())
        c.sys.files.put(folder / "scroll.sha256", stamp)

    return Step("own.scroll", "Ripple's scroll speed", check, apply, root=True, optional=True,
                failed="Ripple's scroll speed could not be prepared")


def keys(_: Ctx) -> list[str]:
    """The GNOME settings this block writes."""
    return [ENABLED]


def enable_step() -> Step:
    """The extension turned on, unless the user turned it off."""
    def check(c: Ctx) -> Change | None:
        """In neither list → a change."""
        lists = [from_gvariant(c.sys.dconf.read(key)) for key in (ENABLED, DISABLED)]
        return None if any(OWN_EXTENSION in names for names in lists) else Change("Kinobu's GNOME extension turned on")

    def apply(c: Ctx) -> None:
        """Added to the user's own."""
        c.sys.dconf.write(ENABLED, to_gvariant([*from_gvariant(c.sys.dconf.read(ENABLED)), OWN_EXTENSION]))

    return Step("own.enabled", "Kinobu's GNOME extension is on", check, apply)


def user_themes_step() -> Step:
    """User Themes off when no theme is chosen in it: Kinobu turned it on up to 0.5.0 without using it, and it
    works out the whole look again at each lock and unlock. For updates; out once every computer has passed 0.5.1."""
    def check(c: Ctx) -> Change | None:
        """On, and with nothing to do → a change."""
        idle = c.sys.dconf.read(USER_THEME) in ("", "''")
        return Change("a quicker lock and unlock") if idle and USER_THEMES in from_gvariant(c.sys.dconf.read(ENABLED)) else None

    def apply(c: Ctx) -> None:
        """Out of the list; the others stay."""
        left = [e for e in from_gvariant(c.sys.dconf.read(ENABLED)) if e != USER_THEMES]
        c.sys.dconf.write(ENABLED, to_gvariant(left) if left else "@as []")

    return Step("own.user-themes", "Nothing slows down the lock screen", check, apply)


def steps(ctx: Ctx):
    """The block's steps."""
    # Tells the extension when a USB device is plugged in (Echo). Here and not in "apps": updates must bring it too
    yield packages_step("own.gudev", "Echo can see the USB devices", lambda c: ["gir1.2-gudev-1.0"])
    yield packages_step("own.text", "The text of the screen can be copied", lambda c: list(catalogue.packages_of("screentext")[1]),
                        lean=True, optional=True, failed="What reads the text of the screen could not be installed",
                        hint="kinobu update tries again")
    yield own_extension_step(ctx)
    yield enable_step()
    yield user_themes_step()
    yield scroll_step(ctx)
    launcher = ctx.paths.command("kinobu-launch")
    for name in ("Ripple", "Echo"):
        app = name.lower()
        yield system_file(f"own.{app}", str(ctx.paths.applications / f"os.kinobu.{name}.desktop"),
                          lambda c, app=app: render(f"apps/{app}.desktop", LAUNCHER=launcher), f"{name} is in the app grid")
        yield system_file(f"own.{app}-icon", str(ctx.paths.icons / f"hicolor/scalable/apps/os.kinobu.{name}.svg"),
                          lambda c, app=app: render(f"apps/{app}.svg"), f"{name}'s icon is installed")


BLOCK = Block("own", "Kinobu's apps", "Touchpad gestures, notices and the theme in GNOME's panels", steps)
