"""The quick system check that runs first: it asks for no password and changes nothing."""

import contextlib
import os
import queue
import re
import socket
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from kinobu import NAME, SUPPORTED_UBUNTU
from kinobu.paths import Paths
from kinobu.system import System
from kinobu.ui.term import Ui

MIN_FREE_GB = 25                                   # free space the full setup needs on /
LATER_FREE_GB = 5                                  # what an update needs, or a setup that was cut and goes on: the rest is there
DISCRETE_GPU = re.compile(r"NVIDIA|Radeon (RX|Pro)|\[Arc [AB][0-9]")   # dedicated cards (integrated Arc is not)
SERVERS = (("archive.ubuntu.com", 443), ("security.ubuntu.com", 443),
           ("connectivity-check.ubuntu.com", 80), ("archive.ubuntu.com", 80))


@dataclass(frozen=True)
class Hardware:
    """What the setup offers depends on these facts; none of them stops it."""

    v3: bool = False          # x86-64-v3: Ubuntu's optimised packages
    kvm: bool = False         # hardware virtualisation available
    vt_off: bool = False      # the processor has it but the firmware turned it off
    gpu: str = ""             # name of a dedicated graphics card, "" for integrated graphics
    secure_boot: str = "off"  # on | off | legacy
    touchpad: bool = False    # one that udev knows (its database is readable by everyone)


def os_release(sys: System, key: str) -> str:
    """One KEY of /etc/os-release, unquoted."""
    for line in sys.files.read_text("/etc/os-release").splitlines():
        name, _, value = line.partition("=")
        if name == key:
            return value.strip().strip('"')
    return ""


def way_out() -> tuple[tuple[str, int], ...]:
    """Where to knock to know if there is internet: Ubuntu's servers, or the proxy that this computer goes out through (an
    office's, a university's), as curl knows it."""
    for name in ("https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
        if value := os.environ.get(name, "").strip():
            with contextlib.suppress(ValueError):                   # a port that is not a number
                proxy = urlsplit(value if "://" in value else f"http://{value}")
                if proxy.hostname:
                    return ((proxy.hostname, proxy.port or 1080),)
    return SERVERS


def online(timeout: float = 3, limit: float = 10) -> bool:
    """True when one of Ubuntu's servers answers, or the proxy. All are asked at once, and none for longer than the limit: one
    of their addresses may be slow, and a network that says nothing would keep the person waiting a minute."""
    answers: queue.SimpleQueue[bool] = queue.SimpleQueue()

    def knock(way: tuple[str, int]) -> None:
        """Ask one of them."""
        try:
            with socket.create_connection(way, timeout=timeout):
                answers.put(True)
        except OSError:
            answers.put(False)

    ways, end = way_out(), time.monotonic() + limit
    for way in ways:
        threading.Thread(target=knock, args=(way,), daemon=True).start()
    with contextlib.suppress(queue.Empty):
        return any(answers.get(timeout=max(0.01, end - time.monotonic())) for _ in ways)
    return False


def probe(sys: System) -> Hardware:
    """Read the hardware facts (no password, nothing changed)."""
    loader = sys.proc.out(["/lib64/ld-linux-x86-64.so.2", "--help"])
    cpu = sys.files.read_text("/proc/cpuinfo")
    gpus = [line for line in sys.proc.out(["lspci"]).splitlines()
            if any(k in line for k in ("VGA", "3D", "Display")) and DISCRETE_GPU.search(line)]
    gpu = ""
    if gpus:
        gpu = gpus[0].split(": ", 1)[-1].split(" (rev")[0].replace(" Corporation", "")
    sb = sys.proc.out(["mokutil", "--sb-state"])
    secure = "on" if "enabled" in sb else ("off" if sys.files.is_dir("/sys/firmware/efi") else "legacy")
    kvm = sys.files.exists("/dev/kvm")
    inputs = sys.files.glob("/run/udev/data", "c13:*")
    return Hardware(
        v3="x86-64-v3 (supported" in loader,
        kvm=kvm,
        touchpad=any("E:ID_INPUT_TOUCHPAD=1" in sys.files.read_text(path) for path in inputs),
        vt_off=not kvm and (" vmx" in cpu or " svm" in cpu),
        gpu=gpu,
        secure_boot=secure,
    )


def free_gb(sys: System) -> int:
    """Free space on / in GB."""
    st = os.statvfs(sys.files.p("/"))
    return st.f_bavail * st.f_frsize // (1024 ** 3)


def administrator(sys: System) -> bool:
    """True when the user may use sudo."""
    return bool({"sudo", "admin"} & set(sys.proc.out(["id", "-nG"]).split()))


def requirements(ui: Ui, sys: System, paths: Paths, user_mode: bool, is_online=online,
                 light: bool = False, offline: bool = False) -> list[str]:
    """Print the requirements; return the reasons that stop the setup (empty when all is in order). light, for
    taking Kinobu out: neither disk space nor internet, nor a Kinobu on the computer. offline, for an update: it can go without
    internet, which may be what has to be mended."""
    fails: list[str] = []
    ui.section("System")
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or "you"
    if os.geteuid() == 0:
        ui.line_fail("Regular user", "running as root")
        fails.append(f"Run {NAME} as your normal user, without sudo. It asks for your password when it needs it.")
    else:
        ui.line_ok("Regular user", user)

    if user_mode and light:
        pass                          # what is left of it may be only this user's part
    elif user_mode:
        if sys.files.is_file(paths.system_version):
            ui.line_ok(f"{NAME} on this computer", sys.files.read_text(paths.system_version).strip())
        else:
            ui.line_fail(f"{NAME} on this computer", "not installed")
            fails.append(f"{NAME} is not installed on this computer yet: an administrator must run "
                         f"./kinobu install first.")
    elif administrator(sys):
        ui.line_ok("Administrator rights")
    else:
        ui.line_fail("Administrator rights", f"{user} cannot use sudo")
        fails.append(f"Your user is not an administrator. Ask one to run: sudo usermod -aG sudo {user} "
                     "(then log out and in).")

    name, version = os_release(sys, "ID"), os_release(sys, "VERSION_ID")
    if name != "ubuntu":
        ui.line_fail(f"Ubuntu {SUPPORTED_UBUNTU} LTS", f"this is {os_release(sys, 'PRETTY_NAME') or 'unknown'}")
        fails.append(f"{NAME} is made for Ubuntu {SUPPORTED_UBUNTU} LTS.")
    elif version != SUPPORTED_UBUNTU:
        ui.line_warn(f"Ubuntu {SUPPORTED_UBUNTU} LTS", f"this is {version}: not tested, some steps may fail")
    else:
        ui.line_ok(f"Ubuntu {SUPPORTED_UBUNTU} LTS")

    arch = sys.proc.out(["dpkg", "--print-architecture"]).strip() or os.uname().machine
    if arch in ("amd64", "x86_64"):
        ui.line_ok("64-bit Intel or AMD processor")
    else:
        ui.line_fail("64-bit Intel or AMD processor", f"this is {arch}")
        fails.append(f"{NAME} only supports 64-bit Intel and AMD computers (amd64).")

    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    display = os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")
    if "GNOME" in desktop and display:
        ui.line_ok("GNOME desktop session", os.environ.get("XDG_SESSION_TYPE", "").capitalize())
    else:
        ui.line_fail("GNOME desktop session", "not found")
        fails.append(f"Open a terminal inside the GNOME desktop and run {NAME} there (not over SSH or a "
                     "text console).")

    if light:
        return fails
    free, needed = free_gb(sys), LATER_FREE_GB if sys.files.exists(paths.current) else MIN_FREE_GB
    if user_mode:
        ui.line_ok("Free disk space", f"{free} GB free")
    elif free >= needed:
        ui.line_ok("Free disk space", f"{free} GB free, {needed} GB needed")
    else:
        ui.line_fail("Free disk space", f"{free} GB free, {needed} GB needed")
        fails.append(f"Free at least {needed} GB on the system disk.")

    if is_online():
        ui.line_ok("Internet connection")
    elif offline:
        ui.line_warn("Internet connection", "none: what is installed is applied again")
    else:
        ui.line_fail("Internet connection", "Ubuntu's servers cannot be reached")
        fails.append("Connect to the internet and try again.")
    return fails


def show_hardware(ui: Ui, hw: Hardware) -> None:
    """Print the hardware facts."""
    ui.section("Hardware")
    ui.fact("Optimised packages (x86-64-v3)",
            "supported" if hw.v3 else "not supported: standard packages will be used")
    if hw.kvm:
        ui.fact("Hardware virtualisation", "available")
    elif hw.vt_off:
        ui.fact("Hardware virtualisation", "turned off: enable Intel VT-x or AMD-V in the BIOS for virtual machines")
    else:
        ui.fact("Hardware virtualisation", "not available: virtual machines will be slow")
    ui.fact("Dedicated graphics card", hw.gpu or "none: integrated graphics")
    ui.fact("Secure Boot", {"on": "on: new drivers may ask you to set a password at the next restart",
                            "off": "off", "legacy": "not used (legacy BIOS)"}[hw.secure_boot])


def verdict(ui: Ui, fails: list[str]) -> bool:
    """Print the result of the check; True when everything is in order."""
    ui.write()
    if fails:
        ui.write(f"  {ui.c.err}{ui.c.bold}✖ This computer is not ready yet:{ui.c.reset}")
        for reason in fails:
            ui.write(f"    · {reason}")
        ui.write()
        return False
    ui.write(f"  {ui.c.ok}{ui.c.bold}✔ Everything is in order.{ui.c.reset}\n")
    return True
