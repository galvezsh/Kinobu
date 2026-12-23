"""Block "services": typing for dictation (ydotool) and services a desktop does not need."""

from kinobu.blocks.common import render, system_file, user_file
from kinobu.engine.step import Block, Change, Ctx, Heading, Step

UINPUT_RULE = "/etc/udev/rules.d/60-uinput-uaccess.rules"
RULE = 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"\n'
RETRY_FILE = ".config/systemd/user/ydotool.service.d/kinobu-retry.conf"      # in the user's folder


def ydotool_retry(ctx: Ctx) -> Step:
    """ydotool starts at login, sometimes before GNOME gives the user /dev/uinput: its unit retries
    every 100 ms and gives up after 5 failures. A user drop-in makes it retry every 2 s instead."""
    path = str(ctx.paths.home / RETRY_FILE)
    step = user_file("services.ydotool-retry", path, lambda c: render("services/ydotool-retry.conf"),
                     "Login retries already calm", done="Calm retries at login (~/.config/systemd/user/ydotool.service.d/)")
    apply = step.apply

    def apply_and_reload(c: Ctx) -> None:
        """Write, then let systemd read it."""
        apply(c)
        c.sys.reload_units("user")

    step.apply, step.program = apply_and_reload, "handy"
    return step


def steps(ctx: Ctx):
    """The block's steps."""
    yield Heading("ydotool (types dictated text on Wayland)")
    rule = system_file("services.uinput", UINPUT_RULE, RULE, "Dictation can type")
    apply = rule.apply

    def apply_rule(c: Ctx) -> None:
        """Write the rule and reload udev."""
        apply(c)
        c.sys.proc.run(["udevadm", "control", "--reload-rules"], root=True, live=False)
        c.sys.proc.run(["udevadm", "trigger", "--subsystem-match=misc", "--sysname-match=uinput"], root=True,
                       check=False, live=False)

    rule.apply, rule.program = apply_rule, "handy"
    yield rule
    yield ydotool_retry(ctx)
    yield Step("services.ydotool", "ydotool running (Handy types through it)",
               lambda c: None if c.sys.unit_state("ydotool.service", "user") == "enabled" or c.sys.ledger.undone("unit", "user:ydotool.service")
               else Change("ydotool running"),
               lambda c: c.sys.unit("enable", "ydotool.service", scope="user", now=True), optional=True, program="handy",
               failed="ydotool could not be turned on", hint="it starts after a reboot")
    yield Heading("OpenVPN system service")
    # Only starts tunnels from /etc/openvpn, and somebody may have one there; NetworkManager's VPNs do not need it
    yield Step("services.openvpn", "Not active, or as you have it",
               lambda c: Change("Disabled") if c.sys.unit_state("openvpn.service") == "enabled" and not c.sys.files.glob("/etc/openvpn", "*.conf")
               and not c.sys.ledger.undone("unit", "system:openvpn.service") else None,
               lambda c: c.sys.unit("disable", "openvpn.service", now=True), root=True)


BLOCK = Block("services", "Services", "Dictation input and services a desktop does not need", steps, extra=True)
