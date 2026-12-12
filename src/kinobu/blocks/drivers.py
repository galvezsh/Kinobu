"""Block "drivers": the proprietary drivers Ubuntu recommends for this hardware (GPU, Wi-Fi...)."""

from kinobu.blocks.common import packages_step
from kinobu.engine.step import Block, Change, Ctx, Heading, Step


def recommended(c: Ctx) -> list[str]:
    """The driver packages `ubuntu-drivers list` recommends."""
    out = c.sys.proc.out(["ubuntu-drivers", "list"])
    return [line.split(",")[0].strip() for line in out.splitlines() if line.strip()]


def install(c: Ctx) -> None:
    """ubuntu-drivers install; a restart is needed for new drivers."""
    c.sys.apt.wait_idle()
    before = c.sys.apt.all_installed()
    c.sys.proc.run(["ubuntu-drivers", "install"], root=True)
    for package in sorted((c.sys.apt.all_installed() - before) & c.sys.apt.manual()):
        c.sys.ledger.record("driver", package, user=False)
    c.ui.report.need_reboot("new drivers")
    if c.hw.secure_boot == "on":
        c.ui.info("Secure Boot is on: if a blue 'Enroll MOK' screen appears on reboot, accept it")


def steps(ctx: Ctx):
    """The block's steps."""
    yield Heading("Looking for recommended drivers")
    yield packages_step("drivers.tool", "The driver finder is there", lambda c: ["ubuntu-drivers-common"])
    yield Step("drivers.install", "Recommended drivers already installed",
               lambda c: Change("Drivers installed: " + " ".join(missing))
               if (missing := [p for p in recommended(c) if not c.sys.apt.installed(p)]) else None,
               install, root=True)


BLOCK = Block("drivers", "Drivers", "The drivers Ubuntu recommends for this hardware", steps)
