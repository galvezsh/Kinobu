"""Block "own": Grove, the text of the screen, and what Kinobu puts inside GNOME Shell for them and for the look. It runs in
updates too, unlike "desktop", whose settings are the user's after the first install."""

import hashlib
import json
from contextlib import nullcontext
from pathlib import Path

from kinobu import catalogue
from kinobu.blocks.common import AGAIN, packages_step, render, system_file
from kinobu.blocks.desktop import CHILDREN, DOCK_KEY, FOLDERS, GROVE
from kinobu.engine.step import INSTALL, USER, Block, Change, Ctx, Note, Step
from kinobu.look.wallpapers import EACH, ORIGINAL
from kinobu.paths import files_dir
from kinobu.selfupdate import as_tuple
from kinobu.system.dconf import from_gvariant, to_gvariant

OWN_EXTENSION = "shell@kinobu.os"          # files/extension: the panels' colours, the gestures, the notices, the screen's text
SCROLL_LIBRARY = "libkinobu-scroll.so"     # files/scroll; its name is also in apps/ripple_settings.py
SCROLL_UNIT = ".config/systemd/user/org.gnome.Shell@.service.d/kinobu-scroll.conf"      # in the home folder: what loads it
# What the touchpad starts with (tried by the author, 2026-12-23): three fingers move between desktops and windows, as on a Mac
# (what is not here is GNOME's own gesture), four handle the window in use, and two scroll at half of GNOME's speed.
# The thumb and three fingers close to the apps and open to the desktop, as on a Mac too (2026-12-24)
GESTURES = {"3-down": "desktop", "4-sides": "windows", "4-up": "maximise", "4-down": "minimise",
            "4-pinch": "apps", "4-spread": "desktop"}
SCROLL_SPEED = 50
USER_THEMES = "user-theme@gnome-shell-extensions.gcampax.github.com"
ENABLED, DISABLED = "/org/gnome/shell/enabled-extensions", "/org/gnome/shell/disabled-extensions"
BEFORE_GROVE = tuple(f"os.kinobu.{name}.desktop" for name in ("Themes", "Ripple", "Echo", "Iris"))       # the apps of settings until 0.8.0
APPS = (GROVE, "os.kinobu.Voice.desktop", "os.kinobu.Welcome.desktop")      # those of now that the overview has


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
    """The small library that the scroll speed needs (files/scroll), built here: GNOME Shell only loads it for
    the users who choose a speed."""
    source = files_dir() / "scroll" / "kinobu-scroll.c"
    folder = ctx.paths.prefix / "lib/kinobu"
    stamp = hashlib.sha256(source.read_bytes()).hexdigest() + "\n"

    def check(c: Ctx) -> Change | None:
        """Not there, or built from another source → a change."""
        built = c.sys.files.is_file(folder / SCROLL_LIBRARY) and c.sys.files.read_text(folder / "scroll.sha256") == stamp
        return None if built else Change("The touchpad's scroll speed can be changed")

    def apply(c: Ctx) -> None:
        """Build it and put it in place whole (GNOME Shell may have the old one open)."""
        out = c.sys.files.temp_file(SCROLL_LIBRARY)
        c.sys.proc.run(["gcc", "-O2", "-Wall", "-fPIC", "-shared", "-fvisibility=hidden", "-Wl,-z,relro,-z,now",
                        "-o", str(out), str(source)], live=False)
        c.sys.files.put(folder / SCROLL_LIBRARY, out.read_bytes())
        c.sys.files.put(folder / "scroll.sha256", stamp)

    return Step("own.scroll", "The touchpad's scroll speed", check, apply, root=True, optional=True,
                failed="The touchpad's scroll speed could not be prepared")


def scroll_unit(library: Path) -> str:
    """The drop-in that has GNOME Shell load the library, the same as Grove's (apps/ripple_settings.py)."""
    return f"# Kinobu: the scroll speed chosen in Grove\n[Service]\nEnvironment=LD_PRELOAD={library}\n"


def touchpad_step(ctx: Ctx) -> Step:
    """What the touchpad starts with, once: with its file there, everything in it is the person's. The speed, only with a touchpad and the
    library: without them GNOME Shell has nothing to load."""
    config, library = ctx.paths.config, ctx.paths.prefix / "lib/kinobu" / SCROLL_LIBRARY

    def check(c: Ctx) -> Change | None:
        """There is no file of them yet → a change."""
        return None if c.sys.files.size(config / "ripple.json") else Change("Gestures with three and four fingers on the touchpad")

    def apply(c: Ctx) -> None:
        """The speed first: the gestures' file says that all of it is done."""
        files, speed = c.sys.files, config / "scroll-speed"
        if c.hw.touchpad and files.is_file(library) and not files.exists(speed):
            files.put_user(c.paths.home / SCROLL_UNIT, scroll_unit(library))
            files.put_user(speed, f"{SCROLL_SPEED}\n")
            c.sys.reload_units("user")
        files.put_user(config / "ripple.json", json.dumps({"gestures": GESTURES}, indent=2) + "\n")

    return Step("own.touchpad", "The touchpad's gestures and scroll speed are the person's", check, apply)


def keys(_: Ctx) -> list[str]:
    """The GNOME settings this block writes."""
    return [ENABLED]


def enable_step(ctx: Ctx) -> Step | Note:
    """The extension turned on, unless the user turned it off."""
    if ctx.sys.dconf.undone(ENABLED, OWN_EXTENSION) or OWN_EXTENSION in from_gvariant(ctx.sys.dconf.read(DISABLED)):
        return Note("Kinobu's GNOME extension is off, as you left it: the touchpad's gestures, the notices about the computer, the theme in GNOME's panels and a wallpaper for each workspace need it")

    def check(c: Ctx) -> Change | None:
        """Not in the list → a change."""
        return None if OWN_EXTENSION in from_gvariant(c.sys.dconf.read(ENABLED)) else Change("Kinobu's GNOME extension turned on")

    def apply(c: Ctx) -> None:
        """Added to the user's own."""
        c.sys.dconf.write(ENABLED, to_gvariant([*from_gvariant(c.sys.dconf.read(ENABLED)), OWN_EXTENSION]))

    return Step("own.enabled", "Kinobu's GNOME extension is on", check, apply)


def wallpapers_step(ctx: Ctx) -> Step:
    """The wallpaper of each workspace, which until 0.7.0 was of another extension: Kinobu's own takes the pictures that there were, or one for
    all when they had that one off. The other one goes off, and stays where it is with its list, for who goes back (rollback.py). Only for a
    user of a Kinobu of before (`steps`): whoever turns the other one on later has it so."""
    file = ctx.paths.wallpapers

    def check(c: Ctx) -> Change | None:
        """The pictures are not taken yet, or the other extension is still on → a change."""
        done = c.sys.files.size(file) and ORIGINAL not in from_gvariant(c.sys.dconf.read(ENABLED))
        return None if done else Change("Kinobu's GNOME extension takes care of the wallpaper of each workspace")

    def apply(c: Ctx) -> None:
        """The list first, on the disk: without the other one, it is what there is."""
        enabled, disabled = (from_gvariant(c.sys.dconf.read(key)) for key in (ENABLED, DISABLED))
        if not c.sys.files.size(file):
            off = ORIGINAL not in enabled or ORIGINAL in disabled or c.sys.ledger.undone("extension", ORIGINAL)
            said = {"each": from_gvariant(c.sys.dconf.read(EACH)), **({"off": True} if off else {})}
            c.sys.files.put_lasting(file, json.dumps(said) + "\n", 0o644, user=True)
        if ORIGINAL in enabled:
            c.sys.dconf.write(ENABLED, to_gvariant([uuid for uuid in enabled if uuid != ORIGINAL]))

    return Step("own.wallpapers", "The wallpaper of each workspace", check, apply, optional=True,
                failed="The wallpaper of each workspace could not be kept", hint="choose them again in Grove")


def launchers(ctx: Ctx, apps: tuple[str, ...]) -> list[str]:
    """The launchers and the icons of these apps that are on the computer."""
    icons = ctx.paths.icons / "hicolor/scalable/apps"
    paths = [path for app in apps for path in (ctx.paths.applications / app, icons / app.replace(".desktop", ".svg"))]
    return [str(path) for path in paths if ctx.sys.files.exists(path)]


def before_grove(ctx: Ctx) -> list[str]:
    """What is still here of the four apps that Grove took the place of."""
    return launchers(ctx, BEFORE_GROVE)


def in_place_of(there: list[str]) -> list[str]:
    """A list of apps with Grove where the first of the four was. They stay in it: GNOME shows only those that are installed, and who goes back
    to a Kinobu of before has them where they were."""
    at = next((i for i, app in enumerate(there) if app in BEFORE_GROVE), None)
    return there if at is None or GROVE in there else [*there[:at], GROVE, *there[at:]]


def place_step() -> Step:
    """Grove in the dock and in the app grid's folder where the person had Seasons, or another of the four. What they had made theirs goes on
    being theirs."""
    def changes(c: Ctx) -> dict[str, str]:
        """The dock; and of the folders only one, that of Seasons before any other."""
        lists = {key: from_gvariant(c.sys.dconf.read(key)) for key in (DOCK_KEY, *(f"{FOLDERS}/{one}/apps" for one in from_gvariant(c.sys.dconf.read(CHILDREN))))}
        having = [key for key in lists if key != DOCK_KEY and {*lists[key]} & {*BEFORE_GROVE}]
        having.sort(key=lambda key: BEFORE_GROVE[0] not in lists[key])
        if any(GROVE in lists[key] for key in lists if key != DOCK_KEY):
            having = []
        return {key: to_gvariant(in_place_of(lists[key])) for key in (DOCK_KEY, *having[:1]) if in_place_of(lists[key]) != lists[key]}

    def apply(c: Ctx) -> None:
        """Without a word in the list for one that is theirs, or it would be taken for Kinobu's."""
        for key, value in changes(c).items():
            with c.sys.ledger.quiet() if c.sys.dconf.theirs(key) else nullcontext():
                c.sys.dconf.write(key, value)

    return Step("own.grove-place", "Grove is where Seasons was", lambda c: Change("Grove is where Seasons was, in the app grid and in the dock") if changes(c) else None, apply)


def steps(ctx: Ctx):
    """The block's steps."""
    # Tells the extension when a USB device is plugged in. Here and not in "apps": updates must bring it too
    yield packages_step("own.gudev", "Kinobu can see the USB devices", lambda c: ["gir1.2-gudev-1.0"], optional=True,
                        failed="What tells Kinobu about the USB devices could not be installed", hint=AGAIN)
    yield packages_step("own.text", "The text of the screen can be copied", lambda c: list(catalogue.packages_of("screentext")[1]),
                        lean=True, optional=True, failed="What reads the text of the screen could not be installed", hint=AGAIN)
    yield own_extension_step(ctx)
    yield enable_step(ctx)
    if () < as_tuple(ctx.sys.files.read_text(ctx.paths.user_version).strip()) < (0, 7, 1):
        yield wallpapers_step(ctx)
    yield scroll_step(ctx)
    if ctx.mode in (INSTALL, USER):
        if not ctx.hw.touchpad:
            yield Note("No touchpad was found: its gestures wait until there is one")
        if ctx.first:
            yield touchpad_step(ctx)
    launcher = ctx.paths.command("kinobu-launch")
    yield system_file("own.grove", str(ctx.paths.applications / GROVE), lambda c: render("apps/grove.desktop", LAUNCHER=launcher), "Grove is in the app grid")
    yield system_file("own.grove-icon", str(ctx.paths.icons / "hicolor/scalable/apps/os.kinobu.Grove.svg"), lambda c: render("apps/grove.svg"), "Grove's icon is installed")
    # Both go once every computer has passed 0.8.0
    if before_grove(ctx):
        yield Step("own.before-grove", "Seasons, Ripple, Echo and Iris are one app, Grove",
                   lambda c: Change("Seasons, Ripple, Echo and Iris are one app now: Grove") if before_grove(c) else None,
                   lambda c: [c.sys.files.remove(path) for path in before_grove(c)], root=True)
    if () < as_tuple(ctx.sys.files.read_text(ctx.paths.user_version).strip()) < (0, 8):
        yield place_step()


BLOCK = Block("own", "Kinobu's settings", "Grove, touchpad gestures, notices and the theme in GNOME's panels", steps, extra=True)
