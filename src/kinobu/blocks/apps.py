"""Block "apps": vendor repositories, the system upgrade, the base packages and the chosen apps,
snaps and vendor .debs, Handy, the GraalVM JDK, cleanup and the default browser."""

import json
import os
import shutil
import tarfile

from kinobu import catalogue
from kinobu.blocks.common import packages_step, render
from kinobu.check import os_release
from kinobu.engine.step import UPDATE, Block, Change, Ctx, Heading, Note, Step
from kinobu.errors import E_CHECKSUM, E_DOWNLOAD, KinobuError

# APT packages installed always (the rest is chosen in the menus, catalogue.py)
APT_PACKAGES = [
    # Command line essentials
    "curl", "wget", "git", "jq", "unzip", "fastfetch", "ripgrep", "fd-find", "gh",
    # Development: build tools, Node.js and Python as a system-wide base
    "build-essential", "nodejs", "npm", "python3-pip", "python3-venv", "python-is-python3",
    # GNOME apps (they sync with Google, Microsoft... through Settings > Online Accounts)
    "gnome-contacts", "gnome-calendar", "gnome-weather", "gnome-clocks", "gnome-calculator",
    "gnome-characters", "geary",
    # GNOME extensions support
    "gnome-shell-extensions", "gnome-shell-ubuntu-extensions", "gnome-browser-connector",
    # System helpers: VPN, AppImages, graphics info, typing on Wayland
    "wireguard", "libfuse2t64", "vulkan-tools", "mesa-utils", "ydotool",
    # What Willow's safe actions use (kinobu-do): music players and screen brightness
    "playerctl", "brightnessctl",
    # The themes' icons, cursors and fonts from Ubuntu (Seasons; the others are in look.py)
    "papirus-icon-theme", "numix-icon-theme-circle", "elementary-icon-theme", "bibata-cursor-theme",
    "breeze-cursor-theme", "fonts-inter", "fonts-jetbrains-mono",
    # Builds Kinobu's login screen theme (glib-compile-resources; kinobu-login-screen)
    "libgio-2.0-dev-bin",
    # GTK 4 and libadwaita from Python: Kinobu's own windows
    "python3-gi", "gir1.2-gtk-4.0", "gir1.2-adw-1",
    # Tells Kinobu's GNOME extension when a USB device is plugged in (Echo)
    "gir1.2-gudev-1.0",
]
APT_REMOVE = ["yelp"]
# Packages for services a desktop does not use (enterprise login, systemd-networkd, cloud)
APT_PURGE_UNUSED = ["sssd", "networkd-dispatcher", "cloud-init", "cloud-init-base"]

# Java: GraalVM JDK (Oracle tarball, not in APT). Oracle publishes no checksum for this build:
# its SHA-256 was taken from the download on 2026-12-11 (specs/facts.md) and is checked every time.
GRAAL_VERSION = "25.0.5"
GRAAL_URL = f"https://gds.oracle.com/download/graal/25/archive/graalvm-jdk-{GRAAL_VERSION}_linux-x64_bin.tar.gz"
GRAAL_SHA256 = "2ae8b03dfcb0a5bbcb55ffd122e8ffee24e3afce04bccc82932789acd005d1e1"
JAVA_DIR = f"/opt/java/graalvm-jdk-{GRAAL_VERSION}"

# Handy: dictation (Super+Space) and the ears of the voice assistant
HANDY_API = "https://api.github.com/repos/cjpais/Handy/releases/latest"
HANDY_STORE = ".local/share/com.pais.handy/settings_store.json"
# Only what differs from Handy's own defaults; the language follows the desktop's
HANDY_SETTINGS = {
    "clipboard_handling": "copy_to_clipboard",
    "typing_tool": "ydotool",
    "shortcut_activation": "toggle",
    "overlay_style": "none",
    "start_hidden": True,
    "autostart_enabled": True,
}
HANDY_WORDS = ["Willow", "Kinobu", "Seasons"]     # names Handy should hear right; added to the user's own


# --- repositories ---
def repo_step(repo: catalogue.Repo) -> Step:
    """A vendor repository: its key (checked by fingerprint) and its source file."""
    source_path = f"/etc/apt/sources.list.d/{repo.source}"

    def source(ctx: Ctx) -> str:
        """The source file, with Ubuntu's codename filled in."""
        return render(f"apt/{repo.source}", CODENAME=os_release(ctx.sys, "UBUNTU_CODENAME"))

    def check(ctx: Ctx) -> Change | None:
        """Key present and source as wanted."""
        files = ctx.sys.files
        if files.is_file(repo.keyring) and files.read_text(source_path) == source(ctx):
            return None
        return Change(f"{repo.name} source added")

    def apply(ctx: Ctx) -> None:
        """Download and check the key, then write it and the source."""
        key = ctx.sys.apt.key_file(repo.key_url, repo.fingerprints)
        ctx.sys.files.put(repo.keyring, ctx.sys.apt.key_bytes(key, repo.keyring))
        ctx.sys.files.put(source_path, source(ctx))

    return Step(f"apps.repo.{repo.software}", repo.name, check, apply, optional=True, root=True,
                hint=f"{repo.name} will not be installed")


# --- upgrade ---
def upgrade(ctx: Ctx) -> None:
    """apt update and full-upgrade; a new kernel (or anything else) asking for a restart is noted."""
    ctx.sys.apt.get("update")
    ctx.sys.apt.get("full-upgrade")
    asked = ctx.sys.apt.reboot_required()
    if asked:
        ctx.ui.report.need_reboot(f"system updates ({', '.join(asked[:4])})")


def chosen_sources(ctx: Ctx, kind: str) -> list[str]:
    """The sources of a kind ("apt", "snap", "deb") of the chosen software."""
    out = []
    for entry in catalogue.software():
        if entry.id in ctx.chosen and entry.source.startswith(kind + ":"):
            out.append(entry.source[len(kind) + 1:])
    return out


def wanted_packages(ctx: Ctx) -> list[str]:
    """The base packages and the chosen apps' APT packages."""
    extra = [pkg for source in chosen_sources(ctx, "apt") for pkg in source.split()]
    return APT_PACKAGES + extra


# --- virtual machines ---
def in_group(ctx: Ctx, group: str) -> bool:
    """True when the user is listed in a group (/etc/group)."""
    user = os.environ.get("USER", "")
    for line in ctx.sys.files.read_text("/etc/group").splitlines():
        field = line.split(":")
        if field[0] == group and len(field) > 3:
            return user in field[3].split(",")
    return False


def vm_steps(ctx: Ctx, was_in_libvirt: bool):
    """virt-manager: kept out of the libvirt group (close to root) and the default network on."""
    yield Heading("Virtual machines")
    if ctx.hw.kvm:
        yield Note("Hardware virtualisation is available")
    else:
        ctx.ui.warn("Virtual machines will be slow: turn on virtualisation (Intel VT-x or AMD-V) in the BIOS")
    user = os.environ.get("USER", "")
    yield Step("apps.libvirt-group", "You are kept out of the libvirt group",
               lambda c: Change("virt-manager will ask for your password (you are kept out of the libvirt group)")
               if not was_in_libvirt and in_group(c, "libvirt") else None,
               lambda c: c.sys.proc.run(["gpasswd", "-d", user, "libvirt"], root=True, live=False), root=True)

    def network_on(c: Ctx) -> Change | None:
        """The default network starts with the computer (asked as root: not in a plan)."""
        if c.plan:
            return Change("The virtual network is turned on")
        info = c.sys.proc.run(["virsh", "-c", "qemu:///system", "net-info", "default"], root=True,
                              capture=True, check=False, live=False).out
        autostart = [line.split()[1:] for line in info.splitlines() if line.startswith("Autostart:")]
        return None if autostart and autostart[0] == ["yes"] else Change("The virtual network is turned on")

    def turn_on(c: Ctx) -> None:
        """Autostart and start the default network."""
        c.sys.proc.run(["virsh", "-c", "qemu:///system", "net-autostart", "default"], root=True, live=False)
        c.sys.proc.run(["virsh", "-c", "qemu:///system", "net-start", "default"], root=True, live=False, check=False)

    yield Step("apps.libvirt-network", "The virtual network starts with the computer", network_on, turn_on,
               optional=True, root=True, hint="virsh net-autostart default")


# --- snaps and vendor .debs ---
def snap_step(spec: str) -> Step:
    """A snap installed (with its flags, e.g. --classic)."""
    name, *flags = spec.split()
    return Step(f"apps.snap.{name}", f"{name} already installed",
                lambda c: None if c.sys.snap_installed(name) else Change(f"{name} installed"),
                lambda c: c.sys.proc.run(["snap", "install", name, *flags], root=True), optional=True, root=True,
                hint="the Snap Store may be busy: run it again later")


def deb_step(software_id: str, spec: str) -> Step:
    """A vendor .deb that adds its own repository (apt keeps it updated); its package name checked."""
    package, url = spec.split()
    name = catalogue.name(software_id)

    def apply(c: Ctx) -> None:
        """Download, check it is the package it should be, install with apt (dependencies)."""
        deb = c.sys.files.temp_file(f"{software_id}.deb")
        c.sys.net.download(url, deb)
        real = c.sys.files.p(deb)
        found = c.sys.proc.out(["dpkg-deb", "-f", str(real), "Package"]).strip()
        if found and found != package:
            raise KinobuError(E_CHECKSUM, f"the download is {found}, not {package}")
        c.sys.apt.get("install", str(real))

    return Step(f"apps.deb.{software_id}", f"{name} already installed",
                lambda c: None if c.sys.apt.installed(package) else Change(f"{name} installed (it keeps itself "
                                                                           "updated with the system)"),
                apply, optional=True, root=True, hint=f"{name} can be installed later from its website")


# --- Handy ---
def handy_steps(ctx: Ctx, configure: bool):
    """Handy installed (its release checked against GitHub's digest) and set up."""
    cache: dict[str, object] = {}

    def latest(c: Ctx) -> tuple[str, str, str]:
        """(version, .deb URL, sha256) of Handy's latest release; empty strings when unknown."""
        if "release" not in cache:
            data = c.sys.net.get_json(HANDY_API) or {}
            version = str(data.get("tag_name", "")).lstrip("v")
            asset = next((a for a in data.get("assets", []) if str(a.get("name", "")).endswith("_amd64.deb")), {})
            digest = str(asset.get("digest") or "")
            cache["release"] = (version, str(asset.get("browser_download_url", "")),
                                digest.split(":", 1)[1] if digest.startswith("sha256:") else "")
        return cache["release"]  # type: ignore[return-value]

    def check(c: Ctx) -> Change | None:
        """Missing or older than the latest release → a change."""
        version, url, _ = latest(c)
        current = c.sys.apt.version("handy")
        if not url:
            if current:
                c.ui.info(f"Could not check for a newer Handy ({current} kept)")
                return None
            return Change("Handy installed")
        if current and c.sys.apt.version_ge(current, version):
            return None
        return Change(f"Handy {version} installed")

    def apply(c: Ctx) -> None:
        """Download the .deb, check its SHA-256 against GitHub's digest, install it."""
        version, url, sha = latest(c)
        if not url:
            raise KinobuError(E_DOWNLOAD, "Handy's release could not be found",
                              "get it from https://github.com/cjpais/Handy/releases")
        if not sha:
            raise KinobuError(E_CHECKSUM, f"Handy {version} has no published checksum: not installed",
                              "get it from https://github.com/cjpais/Handy/releases")
        deb = c.sys.files.temp_file("handy.deb")
        c.sys.net.download(url, deb, sha256=sha)
        c.sys.apt.get("install", str(c.sys.files.p(deb)))

    yield Heading("Handy (dictation that stays on this computer)")
    yield Step("apps.handy", "Handy is up to date", check, apply, optional=True, root=True)
    if configure:
        yield handy_settings_step()


def handy_language() -> str:
    """The transcription language from the desktop's (auto for C/POSIX)."""
    lang = os.environ.get("LANG", "").split("_")[0].split(".")[0]
    return "auto" if lang in ("", "C", "POSIX") else lang


def handy_change(data: dict) -> dict:
    """Kinobu's Handy settings applied to Handy's settings store."""
    settings = dict(data.get("settings") or {})
    settings.update(HANDY_SETTINGS)
    settings["selected_language"] = handy_language()
    settings["custom_words"] = sorted(set(settings.get("custom_words") or []) | set(HANDY_WORDS))
    return {**data, "settings": settings}


def handy_settings_step() -> Step:
    """Handy types what you say, starts hidden with the computer, in the desktop's language."""

    def path(c: Ctx) -> str:
        """Handy's settings store of this user."""
        return str(c.paths.home / HANDY_STORE)

    def check(c: Ctx) -> Change | None:
        """Kinobu's settings missing → a change."""
        if not c.sys.apt.installed("handy"):
            return None
        text = c.sys.files.read_text(path(c))
        try:
            data = json.loads(text) if text.strip() else {}
        except json.JSONDecodeError:
            return None
        return None if handy_change(data) == data else Change(
            f"Handy set up: types what you say, starts hidden with the computer, language {handy_language()}")

    def apply(c: Ctx) -> None:
        """Stop a running Handy (it would write its old settings back), change, start it again."""
        running = c.sys.proc.ok(["pgrep", "-x", "handy"])
        if running:
            c.sys.proc.run(["pkill", "-x", "handy"], check=False, live=False)
        c.sys.files.edit_json(path(c), handy_change)
        if running:
            c.sys.proc.spawn(["handy"])

    return Step("apps.handy-settings", "Handy is already set up", check, apply, optional=True)


# --- GraalVM ---
def graal_installed(c: Ctx) -> bool:
    """True when this GraalVM version is installed."""
    return c.sys.files.is_file(f"{JAVA_DIR}/bin/java")


def install_graal(c: Ctx) -> None:
    """Download, check, unpack beside the target, then move it into place whole."""
    archive = c.sys.files.temp_file("graalvm.tar.gz")
    c.sys.net.download(GRAAL_URL, archive, sha256=GRAAL_SHA256, resume=True)
    out = c.sys.files.temp_dir() / "graalvm"
    shutil.rmtree(out, ignore_errors=True)
    with tarfile.open(c.sys.files.p(archive)) as tar:
        tar.extractall(out, filter="tar")
    tops = [p for p in out.iterdir() if p.is_dir()]
    if len(tops) != 1:
        raise KinobuError(E_CHECKSUM, "the GraalVM archive does not hold one folder")
    c.sys.files.install_tree(tops[0], JAVA_DIR)


def graal_step() -> Step:
    """The GraalVM JDK in /opt/java."""
    return Step("apps.graalvm", "Already installed", lambda c: None if graal_installed(c) else
                Change(f"Installed in {JAVA_DIR}"), install_graal, root=True, optional=True,
                hint="Java can be installed later: run Kinobu again")


# --- cleanup and the browser ---
def unneeded(c: Ctx) -> tuple[list[str], list[str]]:
    """(packages to remove, packages to purge) that are installed; a configured sssd is kept."""
    remove = [p for p in APT_REMOVE if c.sys.apt.installed(p)]
    purge = [p for p in APT_PURGE_UNUSED if c.sys.apt.installed(p)
             and not (p == "sssd" and c.sys.files.exists("/etc/sssd/sssd.conf"))]
    return remove, purge


def remove_unneeded(c: Ctx) -> None:
    """Remove and purge what a desktop does not need."""
    remove, purge = unneeded(c)
    if remove:
        c.sys.apt.get("remove", *remove)
    if purge:
        c.sys.apt.get("purge", *purge)


def cleanup(c: Ctx) -> None:
    """autoremove and clean."""
    c.sys.apt.get("autoremove", "--purge")
    c.sys.apt.get("clean")


def browser_steps(ctx: Ctx):
    """The first chosen browser that is installed becomes the default; Firefox stays otherwise."""
    yield Heading("Default web browser")
    for software_id, desktop in catalogue.BROWSERS:
        if software_id not in ctx.chosen:
            continue
        name = catalogue.name(software_id)

        def check(c: Ctx, desktop=desktop, name=name) -> Change | None:
            """Installed but not the default → a change."""
            if not c.sys.files.is_file(f"/usr/share/applications/{desktop}"):
                return None
            current = c.sys.proc.out(["xdg-settings", "get", "default-web-browser"]).strip()
            return None if current == desktop else Change(f"{name} (Firefox stays installed)")

        yield Step(f"apps.browser.{software_id}", f"{name} (Firefox stays installed)", check,
                   lambda c, desktop=desktop: c.sys.proc.run(["xdg-settings", "set", "default-web-browser", desktop],
                                                             live=False),
                   optional=True, hint="choose it in Settings > Apps")
        return
    yield Note("Firefox (no other browser chosen)")


def steps(ctx: Ctx):
    """The block's steps (install) or its update form."""
    if ctx.mode == UPDATE:
        yield from update_steps(ctx)
        return
    yield Heading("Software sources for the apps you chose")
    repos = [r for r in catalogue.REPOS if r.software in ctx.chosen]
    for repo in repos:
        yield repo_step(repo)
    if not repos:
        yield Note("None needed")
    yield Heading("Updating Ubuntu (this can take a while)")
    yield Step("apps.upgrade", "Ubuntu is up to date", lambda c: Change("Ubuntu is up to date"), upgrade,
               always=True, root=True)
    was_in_libvirt = in_group(ctx, "libvirt")
    yield Heading("Base tools and your apps")
    yield packages_step("apps.packages", f"All {len(wanted_packages(ctx))} packages already installed",
                        wanted_packages, done="Installed what was missing")
    if "docker" in ctx.chosen:
        yield Note("Docker: use it as sudo docker (you are kept out of the docker group on purpose)")
    if "virtmanager" in ctx.chosen:
        yield from vm_steps(ctx, was_in_libvirt)
    snaps = chosen_sources(ctx, "snap")
    if snaps:
        yield Heading("Apps from the Snap Store")
        for spec in snaps:
            yield snap_step(spec)
    for entry in catalogue.software():
        if entry.id in ctx.chosen and entry.source.startswith("deb:"):
            yield Heading(entry.name)
            yield deb_step(entry.id, entry.source[4:])
    yield from handy_steps(ctx, configure=True)
    yield Heading(f"Java (GraalVM JDK {GRAAL_VERSION})")
    yield graal_step()
    yield Heading("Removing what a desktop does not need")
    yield Step("apps.remove", "Nothing to remove",
               lambda c: Change("Removed: " + " ".join(sum(unneeded(c), []))) if any(unneeded(c)) else None,
               remove_unneeded, root=True)
    yield Step("apps.autoremove", "Unused packages removed", lambda c: Change("Unused packages removed"), cleanup,
               always=True, root=True)
    yield from browser_steps(ctx)


def update_steps(ctx: Ctx):
    """Update what is installed: Ubuntu, snaps, Handy, GraalVM. No new apps (Handy when missing)."""
    yield Heading("Updating Ubuntu (this can take a while)")
    yield Step("apps.upgrade", "Ubuntu is up to date", lambda c: Change("Ubuntu is up to date"), upgrade,
               always=True, root=True)
    yield Heading("Apps from the Snap Store")
    yield Step("apps.snap-refresh", "Up to date", lambda c: Change("Up to date"),
               lambda c: c.sys.proc.run(["snap", "refresh"], root=True), always=True, optional=True, root=True,
               hint="they update themselves later")
    # Handy's settings are the user's after the first run: only a new install gets Kinobu's
    yield from handy_steps(ctx, configure=not ctx.sys.apt.installed("handy"))
    if ctx.sys.files.glob("/opt/java", "graalvm-jdk-*"):
        yield Heading(f"Java (GraalVM JDK {GRAAL_VERSION})")
        yield graal_step()
    yield Heading("Cleaning up")
    yield Step("apps.autoremove", "Unused packages removed", lambda c: Change("Unused packages removed"), cleanup,
               always=True, root=True)


BLOCK = Block("apps", "Applications", "The apps you choose, the development base and a system upgrade", steps,
              update_desc="Ubuntu, the Snap Store apps, Handy and Java; no new apps are added")

