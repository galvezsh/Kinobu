"""Block "services": typing for dictation (ydotool) and services a desktop does not need."""

from kinobu.blocks.common import render, system_file, user_file
from kinobu.engine.step import Block, Change, Ctx, Heading, Step

UINPUT_RULE = "/etc/udev/rules.d/60-uinput-uaccess.rules"
RULE = 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"\n'


def ydotool_retry(ctx: Ctx) -> Step:
    """ydotool starts at login, sometimes before GNOME gives the user /dev/uinput: its unit retries
    every 100 ms and gives up after 5 failures. A user drop-in makes it retry every 2 s instead."""
    path = str(ctx.paths.home / ".config/systemd/user/ydotool.service.d/kinobu-retry.conf")
    step = user_file("services.ydotool-retry", path, lambda c: render("services/ydotool-retry.conf"),
                     "Login retries already calm", done="Calm retries at login (~/.config/systemd/user/ydotool.service.d/)")
    apply = step.apply

    def apply_and_reload(c: Ctx) -> None:
        """Write, then let systemd read it."""
        apply(c)
        c.sys.proc.run(["systemctl", "--user", "daemon-reload"], check=False, live=False)

    step.apply = apply_and_reload
    return step


def has_modem(c: Ctx) -> bool:
    """True with a mobile broadband modem (built-in WWAN or SIM dongle)."""
    return bool(c.sys.files.listdir("/sys/class/wwan")) or bool(c.sys.files.glob("/sys/class/net", "wwan*"))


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

    rule.apply = apply_rule
    yield rule
    yield ydotool_retry(ctx)
    yield Step("services.ydotool", "ydotool running (Handy types through it)",
               lambda c: None if c.sys.user_unit_enabled("ydotool.service") else Change("ydotool running"),
               lambda c: c.sys.proc.run(["systemctl", "--user", "enable", "--now", "ydotool.service"], live=False),
               optional=True, hint="it starts after a reboot")
    yield Heading("ModemManager")
    # Only needed for mobile broadband modems; phone hotspots and USB/Bluetooth tethering do not use it
    if has_modem(ctx):
        yield Step("services.modem", "Mobile broadband modem found: kept", lambda c: None, lambda c: None)
    else:
        yield Step("services.modem", "Disabled (undo: sudo systemctl unmask --now ModemManager)",
                   lambda c: None if c.sys.unit_state("ModemManager.service") in ("masked", "")
                   else Change("Disabled (undo: sudo systemctl unmask --now ModemManager)"),
                   lambda c: c.sys.proc.run(["systemctl", "mask", "--now", "ModemManager.service"], root=True,
                                            live=False), root=True)
    yield Heading("OpenVPN system service")
    # Only starts tunnels from /etc/openvpn; NetworkManager VPNs do not need it
    yield Step("services.openvpn", "Not active",
               lambda c: Change("Disabled") if c.sys.unit_state("openvpn.service") == "enabled" else None,
               lambda c: c.sys.proc.run(["systemctl", "disable", "--now", "openvpn.service"], root=True, live=False),
               root=True)


BLOCK = Block("services", "Services", "Dictation input and services a desktop does not need", steps)
