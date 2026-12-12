"""Block "apt": Ubuntu's faster x86-64-v3 builds of its packages when the processor supports them.

Undo: sudo rm /etc/apt/apt.conf.d/99enable-amd64v3
"""

from kinobu.blocks.common import system_file
from kinobu.engine.step import Block, Ctx, Heading, Note

V3_FILE = "/etc/apt/apt.conf.d/99enable-amd64v3"
V3_TEXT = 'APT::Architecture-Variants "amd64v3";\n'


def steps(ctx: Ctx):
    """The block's steps."""
    yield Heading("Faster packages for this processor")
    if ctx.hw.v3:
        yield system_file("apt.v3", V3_FILE, V3_TEXT, "Already turned on",
                          done="Turned on (installed packages switch on the next upgrade)")
    else:
        yield Note("This processor does not support them: the standard packages are kept")


BLOCK = Block("apt", "Optimised packages", "Faster builds of Ubuntu packages when the processor supports them",
              steps)
