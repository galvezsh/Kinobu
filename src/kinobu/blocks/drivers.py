"""Block "drivers": the proprietary drivers Ubuntu recommends for this hardware (GPU, Wi-Fi...)."""

import re

from kinobu.blocks.common import LATER, packages_step
from kinobu.engine.step import Block, Change, Ctx, Heading, Step

# "driver   : nvidia-driver-620-open - distro non-free recommended", under the "== … ==" of its device
DRIVER = re.compile(r"driver\s*: (\S+) - (.*)")


def missing(c: Ctx) -> list[str]:
    """The driver Ubuntu recommends for each device that has none: many versions do for the same card, and it is enough with
    one, whichever it is. The ones that come with Ubuntu ("builtin") do not count."""
    devices: list[dict[str, bool]] = []
    for line in c.sys.proc.out(["ubuntu-drivers", "devices"]).splitlines():
        if line.startswith("== "):
            devices.append({})
        elif devices and (found := DRIVER.match(line)) and "builtin" not in found[2].split():
            devices[-1][found[1]] = "recommended" in found[2].split()
    return [name for device in devices if not any(c.sys.apt.installed(name) for name in device)
            for name, best in device.items() if best]


def install(c: Ctx) -> None:
    """ubuntu-drivers install; a restart is needed for new drivers."""
    c.sys.apt.wait_idle()
    c.sys.apt.repair()
    before = c.sys.apt.all_there()
    with c.sys.ledger.announced("driver", missing(c), user=False, arrived=c.sys.apt.there):
        try:
            c.sys.proc.run(["env", "DEBIAN_FRONTEND=noninteractive", "ubuntu-drivers", "install"], root=True)
        finally:
            for package in sorted((c.sys.apt.all_there() - before) & c.sys.apt.manual()):
                c.sys.ledger.record("driver", package, user=False)
    c.ui.report.need_reboot("new drivers")
    if c.hw.secure_boot == "on":
        c.ui.info("Secure Boot is on: if a blue 'Enroll MOK' screen appears on reboot, accept it")


def steps(ctx: Ctx):
    """The block's steps."""
    yield Heading("Looking for recommended drivers")
    yield packages_step("drivers.tool", "The driver finder is there", lambda c: ["ubuntu-drivers-common"], optional=True,
                        failed="Ubuntu's driver finder could not be installed")
    yield Step("drivers.install", "Recommended drivers already installed",
               lambda c: Change("Drivers installed: " + " ".join(found)) if (found := missing(c)) else None,
               install, root=True, optional=True, failed="The drivers could not be installed",
               hint=f"restart, and {LATER}; or see Software & Updates > Additional Drivers")


BLOCK = Block("drivers", "Drivers", "The drivers Ubuntu recommends for this hardware", steps, extra=True)
