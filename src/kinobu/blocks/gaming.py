"""Block "gaming": what games of 32 bits need of the graphics card, for who has Steam (specs/gaming/). Neither the driver nor
Steam brings it: it is asked for by its name, and again when Ubuntu goes to another branch of NVIDIA's driver."""

import re

from kinobu import catalogue
from kinobu.blocks.apps import steam_elsewhere
from kinobu.blocks.common import AGAIN, packages_step
from kinobu.engine.step import INSTALL, Block, Ctx, Heading, Note

# Mesa's: the games' side of the cards of AMD and Intel, and of the one that a laptop has beside NVIDIA's
MESA = ("mesa-vulkan-drivers", "libgl1-mesa-dri", "libgl1")
# NVIDIA's, of whichever branch: "libnvidia-gl-620", "libnvidia-gl-595-server"
NVIDIA = re.compile(r"libnvidia-gl-\d+(-server)?")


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


def steps(ctx: Ctx):
    """The block's steps."""
    if not wanted(ctx):
        yield Note("Not chosen" if ctx.mode == INSTALL else "Nothing to do")
        return
    yield Heading("Your graphics card, for 32-bit games")
    yield packages_step("gaming.graphics", "What they need of it is there", halves, done="What they need of it is installed", optional=True,
                        failed="What 32-bit games need of your graphics card could not be installed", hint=f"some games may not open; {AGAIN}",
                        program="steam")


BLOCK = Block("gaming", "Gaming", "What games need of your graphics card, if you chose Steam", steps,
              update_desc="What games need of your graphics card, if you have Steam", extra=True)
