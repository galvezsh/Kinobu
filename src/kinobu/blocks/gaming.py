"""Block "gaming": what games of 32 bits need of the graphics card, for who has Steam (specs/gaming/). Neither the driver nor
Steam brings it: it is asked for by its name, and again when Ubuntu goes to another branch of NVIDIA's driver. And the old terminal
that Steam's package brings, which only Steam uses, out of sight."""

import re

from kinobu import catalogue
from kinobu.blocks.apps import steam_elsewhere
from kinobu.blocks.common import AGAIN, packages_step
from kinobu.engine.step import INSTALL, Block, Change, Ctx, Heading, Note, Step

# Mesa's: the games' side of the cards of AMD and Intel, and of the one that a laptop has beside NVIDIA's
MESA = ("mesa-vulkan-drivers", "libgl1-mesa-dri", "libgl1")
# NVIDIA's, of whichever branch: "libnvidia-gl-620", "libnvidia-gl-595-server"
NVIDIA = re.compile(r"libnvidia-gl-\d+(-server)?")
# The terminal that steam-launcher depends on, to say what it lacks: Ubuntu shows it as two apps. Theirs are in LAUNCHERS
TERMINAL, SHOWN_AS = "xterm", ("debian-xterm.desktop", "debian-uxterm.desktop")
LAUNCHERS = "/usr/share/applications"


def of_the_driver(package: str) -> bool:
    """True for the 32-bit half of NVIDIA's driver. That it is gone does not say that the person took it out: APT does with each
    change of branch, and without it the games do not open."""
    name, _, arch = package.partition(":")
    return arch == catalogue.BITS_32 and NVIDIA.fullmatch(name) is not None


def halves(ctx: Ctx) -> list[str]:
    """The 32-bit packages that go with the graphics card's: Mesa's, and those of the NVIDIA driver that there is now."""
    drivers = sorted(name for name in ctx.sys.apt.all_there() if NVIDIA.fullmatch(name) and ctx.sys.apt.installed(name))
    return [f"{name}:{catalogue.BITS_32}" for name in (*MESA, *drivers)]


def wanted(ctx: Ctx) -> bool:
    """Steam is there, or a plan says that it will be, and 32-bit packages are allowed."""
    if ctx.plan and ctx.mode == INSTALL and "steam" in ctx.chosen and not steam_elsewhere(ctx):
        return True
    return ctx.sys.apt.installed(catalogue.STEAM) and catalogue.BITS_32 in ctx.sys.apt.architectures()


def hidden(ctx: Ctx, name: str) -> str:
    """The launcher of the terminal as its package has it, but not shown; "" where the terminal is not Steam's alone: the person asked for it."""
    apt = ctx.sys.apt
    if not (apt.installed(catalogue.STEAM) and apt.installed(TERMINAL)) or TERMINAL in apt.manual():
        return ""
    head, group, rest = ctx.sys.files.read_text(f"{LAUNCHERS}/{name}").partition("[Desktop Entry]\n")
    return f"{head}{group}NoDisplay=true\n{rest}" if group else ""


def to_hide(ctx: Ctx) -> dict[str, str]:
    """The launchers of Kinobu's that are not as they have to be, before the package's in the same folders of the session: with what they
    have to say, or "" for the ones that go. One that Kinobu did not put is not touched, and one that somebody took out stays so in an update."""
    files, found = ctx.sys.files, {}
    for name in SHOWN_AS:
        path = str(ctx.paths.applications / name)
        ours, there, text = ctx.sys.ledger.find("file", path), files.exists(path), hidden(ctx, name)
        if (there and not ours) or (text and ctx.left_out("file", path)):
            continue
        if text != (files.read_text(path) if there else ""):
            found[path] = text
    return found


def hide(ctx: Ctx) -> None:
    """Put them, or take them out. The terminal goes in the list when Steam is there of Kinobu's doing, so that it goes with it: APT would
    keep it, and then it would be seen."""
    for path, text in to_hide(ctx).items():
        ctx.sys.files.put(path, text) if text else ctx.sys.files.remove(path)
    if ctx.sys.ledger.find("apt", catalogue.STEAM) and hidden(ctx, SHOWN_AS[0]):
        ctx.sys.ledger.record("apt", TERMINAL, user=False, program="steam")


def steps(ctx: Ctx):
    """The block's steps."""
    yield from graphics(ctx)
    if ctx.sys.apt.installed(catalogue.STEAM) or to_hide(ctx):
        yield Step("gaming.terminal", "The old terminal that Steam needs is not among your apps", lambda c: Change(
            "The old terminal that Steam needs (XTerm) is not among your apps" if any(to_hide(c).values()) else "XTerm is among your apps again")
            if to_hide(c) else None, hide, root=True, optional=True, failed="The old terminal that Steam brings could not be hidden", hint=AGAIN)


def graphics(ctx: Ctx):
    """What the graphics card needs."""
    if not wanted(ctx):
        yield Note("Not chosen" if ctx.mode == INSTALL else "Nothing to do")
        return
    yield Heading("Your graphics card, for 32-bit games")
    yield packages_step("gaming.graphics", "What they need of it is there", halves, done="What they need of it is installed", optional=True,
                        failed="What 32-bit games need of your graphics card could not be installed", hint=f"some games may not open; {AGAIN}",
                        program="steam")


BLOCK = Block("gaming", "Gaming", "What games need of your graphics card, if you chose Steam", steps,
              update_desc="What games need of your graphics card, if you have Steam", extra=True)
