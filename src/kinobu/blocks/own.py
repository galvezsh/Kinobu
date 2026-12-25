"""Block "own": Grove, the text of the screen, and what Kinobu puts inside GNOME Shell for them and for the look. It runs in
updates too, unlike "desktop", whose settings are the user's after the first install."""

import hashlib
import json
from contextlib import nullcontext
from pathlib import Path

from kinobu import catalogue
from kinobu.blocks.common import AGAIN, packages_step, render, system_file
from kinobu.blocks.desktop import CHILDREN, DOCK_KEY, FOLDERS, GROVE, extension_folder, extension_places
from kinobu.engine.step import INSTALL, USER, Block, Change, Ctx, Note, Step
from kinobu.look.wallpapers import EACH, ORIGINAL
from kinobu.paths import files_dir
from kinobu.system.dconf import from_gvariant, to_gvariant
from kinobu.system.ledger import OUT
from kinobu.system.ledger import Item as Line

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
BEFORE_GROVE = tuple(f"os.kinobu.{name}.desktop" for name in ("Themes", "Ripple", "Echo", "Iris"))       # the apps that were one each until Grove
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


def launchers(ctx: Ctx, apps: tuple[str, ...]) -> list[str]:
    """The launchers and the icons of these apps that are on the computer."""
    icons = ctx.paths.icons / "hicolor/scalable/apps"
    paths = [path for app in apps for path in (ctx.paths.applications / app, icons / app.replace(".desktop", ".svg"))]
    return [str(path) for path in paths if ctx.sys.files.exists(path)]


def of_the_old_extension(ctx: Ctx) -> list[Line]:
    """What the list says of the extension that put the wallpaper of each workspace before Kinobu's own did, when it can go. Nothing for who has
    it on, nor for one that is there and that Kinobu did not bring."""
    ledger, dconf = ctx.sys.ledger, ctx.sys.dconf
    brought = ledger.find("extension", ORIGINAL)
    on = ORIGINAL in from_gvariant(dconf.read(ENABLED)) and ORIGINAL not in from_gvariant(dconf.read(DISABLED))
    if on or (brought is None and ctx.sys.files.exists(extension_folder(ctx, ORIGINAL))):
        return []
    lists = [line for key in (ENABLED, DISABLED) if (line := ledger.find("setting", key)) and any(ORIGINAL in line.data.get(what, []) for what in ("added", "taken"))]
    return [line for line in (brought, ledger.find(OUT, f"extension:{ORIGINAL}"), ledger.find("setting", EACH), *lists) if line]


def without_the_old_extension(ctx: Ctx) -> None:
    """Its folder last: while there is something of it in the list, a run that was cut is ended by the next one. What is said of it in the lists of
    extensions goes too, or a removal of Kinobu would put its name back in GNOME's."""
    ledger, dconf = ctx.sys.ledger, ctx.sys.dconf
    lines = of_the_old_extension(ctx)
    with ledger.quiet():
        for key in (ENABLED, DISABLED):
            there = from_gvariant(dconf.read(key))
            if ORIGINAL in there:
                dconf.write(key, to_gvariant([uuid for uuid in there if uuid != ORIGINAL]))
    dconf.reset(EACH)
    for path in extension_places(ctx, ORIGINAL):
        ctx.sys.files.remove_user(path)
    for line in lines:
        said = {what: [uuid for uuid in line.data.get(what, []) if uuid != ORIGINAL] for what in ("added", "taken")}
        if line.name in (ENABLED, DISABLED) and any(said.values()):
            line.data.update(said)
        else:
            ledger.drop(line)


def without_the_four(text: str | None) -> str | None:
    """A list of apps, as dconf has it, without those that Grove took the place of; the same text when none of them is there."""
    there = from_gvariant(text or "")
    left = [app for app in there if app not in BEFORE_GROVE]
    return text if left == there else to_gvariant(left)


def names_of_the_four(ctx: Ctx) -> tuple[dict[str, str], list[Line]]:
    """Where the four are still named, though they are not there: the dock and the app grid's folders, with what each will say, and the
    lines of Kinobu's list that would put them back in a removal."""
    dconf = ctx.sys.dconf
    keys = [DOCK_KEY, *(f"{FOLDERS}/{one}/apps" for one in from_gvariant(dconf.read(CHILDREN)))]
    lists = {key: clean for key in keys if (clean := without_the_four(dconf.read(key))) != dconf.read(key)}
    lines = [line for line in ctx.sys.ledger.items("setting") if (line.name == DOCK_KEY or line.name.startswith(f"{FOLDERS}/"))
             and any(without_the_four(line.data.get(what)) != line.data.get(what) for what in ("was", "now"))]
    return lists, lines


def forget_the_four(ctx: Ctx) -> None:
    """Out of all of them. A list that is the person's, or that they have made theirs, goes on being so."""
    lists, lines = names_of_the_four(ctx)
    for key, value in lists.items():
        with ctx.sys.ledger.quiet() if ctx.sys.dconf.theirs(key) or not ctx.sys.ledger.find("setting", key) else nullcontext():
            ctx.sys.dconf.write(key, value)
    for line in lines:
        line.data.update({what: without_the_four(line.data[what]) for what in ("was", "now") if what in line.data})


def steps(ctx: Ctx):
    """The block's steps."""
    # Tells the extension when a USB device is plugged in. Here and not in "apps": updates must bring it too
    yield packages_step("own.gudev", "Kinobu can see the USB devices", lambda c: ["gir1.2-gudev-1.0"], optional=True,
                        failed="What tells Kinobu about the USB devices could not be installed", hint=AGAIN)
    yield packages_step("own.text", "The text of the screen can be copied", lambda c: list(catalogue.packages_of("screentext")[1]),
                        lean=True, optional=True, failed="What reads the text of the screen could not be installed", hint=AGAIN)
    yield own_extension_step(ctx)
    yield enable_step(ctx)
    yield scroll_step(ctx)
    if ctx.mode in (INSTALL, USER):
        if not ctx.hw.touchpad:
            yield Note("No touchpad was found: its gestures wait until there is one")
        if ctx.first:
            yield touchpad_step(ctx)
    launcher = ctx.paths.command("kinobu-launch")
    yield system_file("own.grove", str(ctx.paths.applications / GROVE), lambda c: render("apps/grove.desktop", LAUNCHER=launcher), "Grove is in the app grid")
    yield system_file("own.grove-icon", str(ctx.paths.icons / "hicolor/scalable/apps/os.kinobu.Grove.svg"), lambda c: render("apps/grove.svg"), "Grove's icon is installed")
    # Both go once every computer has passed 0.8.1, and with them what adopt.py says of that extension
    if of_the_old_extension(ctx):
        yield Step("own.old-extension", "Kinobu's own extension puts the wallpaper of each workspace",
                   lambda c: Change("The extension that Kinobu used before for the wallpapers is taken out") if of_the_old_extension(c) else None,
                   without_the_old_extension)
    if any(names_of_the_four(ctx)):
        yield Step("own.old-names", "Seasons, Ripple, Echo and Iris are one app, Grove",
                   lambda c: Change("Nothing names Seasons, Ripple, Echo and Iris any more: they are Grove") if any(names_of_the_four(c)) else None,
                   forget_the_four)


BLOCK = Block("own", "Kinobu's settings", "Grove, touchpad gestures, notices and the theme in GNOME's panels", steps, extra=True)
