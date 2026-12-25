"""Block "apps": vendor repositories, the system upgrade, the base packages and the chosen apps,
snaps and vendor .debs, Handy, the GraalVM JDK, cleanup and the default browser."""

import os
import shutil
import tarfile
from pathlib import Path

from kinobu import APP_ID, NAME, catalogue
from kinobu.blocks.common import AGAIN, LATER, packages_step, render
from kinobu.check import os_release
from kinobu.engine.step import UPDATE, Block, Change, Ctx, Heading, Note, Step
from kinobu.errors import E_CHECKSUM, E_DOWNLOAD, KinobuError
from kinobu.system.apt import sources_in

# APT packages installed always (the rest is chosen in the menus)
APT_PACKAGES = catalogue.base_packages()
# Packages for services a desktop does not use (enterprise login, systemd-networkd, cloud)
APT_PURGE_UNUSED = ["sssd", "networkd-dispatcher", "cloud-init", "cloud-init-base"]

# Java: GraalVM JDK (Oracle tarball, not in APT). Oracle publishes no checksum for this build:
# its SHA-256 was taken from the download on 2026-12-11 (specs/facts.md) and is checked every time.
# Another version is put beside the one before, which stays: a project of the person's may name it by its folder.
GRAAL_VERSION = "25.0.5"
GRAAL_URL = f"https://gds.oracle.com/download/graal/25/archive/graalvm-jdk-{GRAAL_VERSION}_linux-x64_bin.tar.gz"
GRAAL_SHA256 = "2ae8b03dfcb0a5bbcb55ffd122e8ffee24e3afce04bccc82932789acd005d1e1"
JAVA_DIR = f"/opt/java/graalvm-jdk-{GRAAL_VERSION}"

# Handy: dictation (Super+Space) and the ears of the voice assistant
HANDY = "cjpais/Handy"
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
# Names Handy should hear right; added to the user's own. Only what no ordinary word sounds like: with some models
# Handy swaps similar words, and "Ollama" would change "llama", or "Claude" alone "callado" (specs/facts.md)
HANDY_WORDS = ["Willow", "Kinobu", "Grove", "Claude Code", "Wayland"]


# --- repositories ---
def repo_source(ctx: Ctx, repo: catalogue.Repo) -> tuple[str, str]:
    """(path, text) of a vendor's source file, with Ubuntu's codename filled in."""
    return (f"/etc/apt/sources.list.d/{repo.source}",
            render(f"apt/{repo.source}", CODENAME=os_release(ctx.sys, "UBUNTU_CODENAME")))


def there_already(ctx: Ctx, repo: catalogue.Repo) -> str:
    """The file where the person has this source, on, from before or by the maker's own instructions; "" without one. Two with
    another key file for the same address, and APT does not read any source of the computer."""
    path, text = repo_source(ctx, repo)
    wanted, folder = sources_in(path, text), "/etc/apt/sources.list.d"
    others = [f"{folder}/{name}" for name in ctx.sys.files.listdir(folder) if name.endswith((".list", ".sources"))]
    return next((other for other in ["/etc/apt/sources.list", *others]
                 if other != path and wanted & sources_in(other, ctx.sys.files.read_text(other))), "")


def repo_step(repo: catalogue.Repo) -> Step:
    """A vendor repository: its key (checked by fingerprint) and its source file."""

    def check(ctx: Ctx) -> Change | None:
        """The maker's key and the source as wanted, or the one that the person had and no other."""
        files, (path, text) = ctx.sys.files, repo_source(ctx, repo)
        if there_already(ctx, repo):
            return Change(f"{repo.name}'s source is the one you had") if files.exists(path) else None
        if files.read_text(path) == text and ctx.sys.apt.is_key(repo.keyring, repo.fingerprints):
            return None
        return Change(f"{repo.name} source added")

    def apply(ctx: Ctx) -> None:
        """Download and check the key, then write it and the source."""
        if there_already(ctx, repo):
            ctx.sys.files.remove(repo_source(ctx, repo)[0])
            return
        key, files, (path, text) = ctx.sys.apt.key_file(repo.key_url, repo.fingerprints), ctx.sys.files, repo_source(ctx, repo)
        with files.noted("file", repo.keyring, user=False), files.noted("file", path, user=False):
            files.put(repo.keyring, ctx.sys.apt.key_bytes(key, repo.keyring))
            files.put(path, text)

    return Step(f"apps.repo.{repo.software}", repo.name, check, apply, optional=True, root=True,
                program=repo.software, failed=f"The source of {repo.name} could not be added",
                hint=f"{repo.name} will not be installed; {LATER}")


def key_step(repo: catalogue.Repo) -> Step:
    """In an update: the maker's key again when the one of Kinobu's source has ended, or is not one that this version knows. The
    source stays as it is: the person may have turned it off."""

    def check(ctx: Ctx) -> Change | None:
        """The key that the source names, no good any more."""
        named = repo.keyring in ctx.sys.files.read_text(repo_source(ctx, repo)[0])
        return Change(f"The key of {repo.name}'s source is renewed") if named and not ctx.sys.apt.is_key(repo.keyring, repo.fingerprints) \
            else None

    def apply(ctx: Ctx) -> None:
        """Download it, check it and write it."""
        ctx.sys.files.put(repo.keyring, ctx.sys.apt.key_bytes(ctx.sys.apt.key_file(repo.key_url, repo.fingerprints), repo.keyring))

    return Step(f"apps.key.{repo.software}", f"The key of {repo.name}'s source", check, apply, optional=True, root=True, program=repo.software,
                failed=f"The key of {repo.name}'s source could not be renewed", hint=f"until then {repo.name} is not updated")


# --- Steam ---
def steam_elsewhere(ctx: Ctx) -> str:
    """How Steam is there already, when it is not in Kinobu's way; "" when it is not there, or in that way."""
    if ctx.sys.apt.installed(catalogue.STEAM):
        return ""
    flatpak = "flatpak/app/com.valvesoftware.Steam"
    return "Ubuntu's own package" if ctx.sys.apt.installed("steam-installer") else "a snap" if ctx.sys.snap_installed("steam") else \
        "a Flatpak" if any(ctx.sys.files.exists(folder / flatpak) for folder in (Path("/var/lib"), ctx.paths.home / ".local/share")) else ""


def i386_step() -> Step:
    """Ubuntu may install programs of 32 bits, that Steam and many games still are."""
    return Step("apps.i386", "Ubuntu may install 32-bit programs",
                lambda c: None if catalogue.BITS_32 in c.sys.apt.architectures() else Change("Ubuntu may install 32-bit programs, for the games"),
                lambda c: c.sys.apt.allow(catalogue.BITS_32), optional=True, root=True, program="steam",
                failed="Ubuntu could not be told that it may install 32-bit programs", hint=f"Steam will not be installed; {LATER}")


# --- upgrade ---
def upgrade(ctx: Ctx) -> None:
    """What the sources have, and every update; a new kernel (or anything else) asking for a restart is noted."""
    ctx.sys.apt.update()
    ctx.sys.apt.upgrade()
    asked = ctx.sys.apt.reboot_required()
    if asked:
        ctx.ui.report.need_reboot(f"system updates ({', '.join(asked[:4])})")


def wanted_packages(ctx: Ctx) -> list[str]:
    """The base packages and the chosen apps' that Ubuntu has. Not its npm when there is another one: Node.js from its maker, or
    from nvm, has its own."""
    its_own = ctx.sys.proc.which("npm") and not ctx.sys.apt.installed("npm")
    theirs = {repo.software for repo in catalogue.REPOS}
    chosen = [s.source[4:] for s in catalogue.software()
              if s.id in ctx.chosen and s.source.startswith("apt:") and s.id not in theirs]
    return [p for p in APT_PACKAGES if p != "npm" or not its_own] + [package for source in chosen for package in source.split()]


def vendor_step(repo: catalogue.Repo) -> Step:
    """An app that comes from its maker's own source: apart from the rest, which goes on without it if it fails."""
    app = next(s for s in catalogue.software() if s.id == repo.software)
    return packages_step(f"apps.vendor.{app.id}", f"{app.name} already installed", lambda c: app.source[4:].split(),
                         done=f"{app.name} installed", optional=True, failed=f"{app.name} could not be installed",
                         hint=LATER, program=app.id, whole=True)


# --- virtual machines ---
def in_group(ctx: Ctx, group: str) -> bool:
    """True when the user was put in a group."""
    return f"{os.environ.get('USER', '')}:{group}" in ctx.sys.members()


def door_files(ctx: Ctx) -> dict[str, str]:
    """What makes the virtual machines ask for the password (files/libvirt/), by its path. The last one opens the door, once the
    others are there: who takes them out begins by it."""
    paths = {"50-kinobu-libvirt.rules": f"{ctx.paths.prefix}/share/polkit-1/rules.d/50-kinobu-libvirt.rules",
             "service.conf": "/etc/systemd/system/libvirtd.service.d/kinobu.conf", "socket.conf": "/etc/systemd/system/libvirtd.socket.d/kinobu.conf"}
    return {path: render(f"libvirt/{name}", APP_NAME=NAME) for name, path in paths.items()}


def door_step() -> Step:
    """virt-manager asks for the password. Ubuntu lets in who is in the group "libvirt", with no password though it is as good as
    being root, and its package puts every administrator there at each of its updates: out of it, nobody could use it."""

    def check(c: Ctx) -> Change | None:
        """A file missing or different → a change."""
        return None if all(c.sys.files.read_text(path) == text for path, text in door_files(c).items()) else Change("virt-manager asks for your password")

    def apply(c: Ctx) -> None:
        """Write them, and have them read; the machines that are on go on."""
        for path, text in door_files(c).items():
            c.sys.files.put(path, text)
        c.sys.reload_units()
        for argv in (["try-reload-or-restart", "polkit.service"], ["stop", "libvirtd.service"], ["restart", "libvirtd.socket"]):
            c.sys.proc.run(["systemctl", *argv], root=True, live=False)

    return Step("apps.libvirt-door", "virt-manager asks for your password", check, apply, optional=True, root=True, program="virtmanager",
                failed="virt-manager could not be told to ask for your password", hint="it may work only after you restart the computer")


def vm_steps(ctx: Ctx, was_in_libvirt: bool):
    """virt-manager: it asks for the password, but for who had chosen another way before, and the default network on."""
    yield Heading("Virtual machines")
    if ctx.hw.kvm:
        yield Note("Hardware virtualisation is available")
    elif ctx.hw.vt_off:
        ctx.ui.warn("Virtual machines will be slow: turn on virtualisation (Intel VT-x or AMD-V) in the BIOS")
    else:
        ctx.ui.warn("Virtual machines will be slow: this processor cannot help them")
    if was_in_libvirt and not ctx.sys.files.is_file(list(door_files(ctx))[-1]):
        yield Note('virt-manager does not ask for your password: you were already in the group "libvirt"')
    else:
        yield door_step()

    def network_on(c: Ctx) -> Change | None:
        """The default network starts with the computer (asked as root: not in a plan)."""
        if c.plan:
            return Change("The virtual network is turned on")
        info = c.sys.proc.run(["env", "LC_ALL=C", "virsh", "-c", "qemu:///system", "net-info", "default"], root=True,
                              capture=True, check=False, live=False).out
        autostart = [line.split()[1:] for line in info.splitlines() if line.startswith("Autostart:")]
        return None if autostart and autostart[0] == ["yes"] else Change("The virtual network is turned on")

    def turn_on(c: Ctx) -> None:
        """Autostart and start the default network."""
        c.sys.proc.run(["virsh", "-c", "qemu:///system", "net-autostart", "default"], root=True, live=False)
        c.sys.proc.run(["virsh", "-c", "qemu:///system", "net-start", "default"], root=True, live=False, check=False)

    yield Step("apps.libvirt-network", "The virtual network starts with the computer", network_on, turn_on,
               optional=True, root=True, failed="The virtual network could not be turned on",
               hint="sudo virsh -c qemu:///system net-autostart default")


# --- snaps and vendor .debs ---
def snap_step(software_id: str, spec: str) -> Step:
    """A snap installed (with its flags, e.g. --classic)."""
    name, *flags = spec.split()
    return Step(f"apps.snap.{name}", f"{name} already installed",
                lambda c: None if c.sys.snap_installed(name) else Change(f"{name} installed"),
                lambda c: c.sys.snap_install(name, *flags), optional=True, root=True, program=software_id,
                failed=f"{catalogue.name(software_id)} could not be installed",
                hint=f"the Snap Store may be busy: {LATER}")


def deb_step(software_id: str, spec: str, updates: str = " (it keeps itself updated with the system)") -> Step:
    """A vendor's .deb, its package's name checked; `updates`: how it is updated (most add their own repository to APT)."""
    package, url = spec.split()
    name = catalogue.name(software_id)

    def apply(c: Ctx) -> None:
        """Download, check it is the package it should be, install with apt (dependencies)."""
        deb = c.sys.files.temp_file(f"{software_id}.deb")
        sha, real = c.sys.net.download(url, deb), c.sys.files.p(deb)
        found = c.sys.proc.out(["dpkg-deb", "-f", str(real), "Package"]).strip()
        if found != package:
            raise KinobuError(E_CHECKSUM, f"the download is {found or 'something else'}, not {package}")
        c.sys.apt.install_file(package, real, sha)

    return Step(f"apps.deb.{software_id}", f"{name} already installed",
                lambda c: None if c.sys.apt.installed(package) else Change(f"{name} installed{updates}"),
                apply, optional=True, root=True, program=software_id,
                failed=f"{name} could not be installed", hint=f"{LATER}, or see its website")


# --- Handy ---
def handy_steps(ctx: Ctx, configure: bool):
    """Handy installed (its release checked against GitHub's digest) and set up."""

    def latest(c: Ctx) -> tuple[str, str, str]:
        """(version, .deb URL, sha256) of Handy's latest release; empty strings when unknown."""
        release = c.sys.net.latest(HANDY)
        name = next((n for n in release.files if n.endswith("_amd64.deb")), "") if release else ""
        return (release.version, release.url(name), release.digest(name)) if release and name else ("", "", "")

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
        c.sys.apt.install_file("handy", c.sys.files.p(deb), sha)

    yield Heading("Handy (dictation that stays on this computer)")
    verb = "updated" if ctx.sys.apt.installed("handy") else "installed"
    yield Step("apps.handy", "Handy is up to date", check, apply, optional=True, root=True, program="handy",
               failed=f"Handy could not be {verb}", hint=AGAIN)
    if configure and (ctx.plan or ctx.sys.apt.installed("handy")):
        yield handy_settings_step()


def handy_language() -> str:
    """The transcription language from the desktop's (auto for C/POSIX)."""
    lang = os.environ.get("LANG", "").split("_")[0].split(".")[0]
    return "auto" if lang in ("", "C", "POSIX") else lang


def handy_change(data: dict, first: bool = True) -> dict:
    """Kinobu's Handy settings applied to Handy's settings store: after the first time, only the ones that are not in it."""
    theirs = dict(data.get("settings") or {})
    ours = {**HANDY_SETTINGS, "selected_language": handy_language(), "custom_words": sorted({*(theirs.get("custom_words") or []), *HANDY_WORDS})}
    return {**data, "settings": {**theirs, **ours} if first else {**ours, **theirs}}


def handy_settings_step() -> Step:
    """Handy types what you say, starts hidden with the computer, in the desktop's language. Then its settings are the person's."""

    def path(c: Ctx) -> str:
        """Handy's settings store of this user."""
        return str(c.paths.home / HANDY_STORE)

    def check(c: Ctx) -> Change | None:
        """Kinobu's settings missing → a change."""
        data = c.sys.files.read_object(path(c))
        return None if data is None or handy_change(data, c.first) == data else Change(
            f"Handy set up: types what you say, starts hidden with the computer, language {handy_language()}")

    def apply(c: Ctx) -> None:
        """Stop a running Handy (it would write its old settings back), change, start it again."""
        running = c.sys.proc.ok(["pgrep", "-x", "handy"])
        if running:
            c.sys.proc.run(["pkill", "-x", "handy"], check=False, live=False)
        c.sys.files.edit_json(path(c), lambda d: handy_change(d, c.first), record=False)      # they are Handy's
        if running:
            c.sys.proc.spawn(["handy"])

    return Step("apps.handy-settings", "Handy is already set up", check, apply, optional=True, program="handy",
                failed="Handy could not be set up")


# --- GraalVM ---
def graal_installed(c: Ctx) -> bool:
    """True when this GraalVM version is installed."""
    return c.sys.files.is_file(f"{JAVA_DIR}/bin/java")


def install_graal(c: Ctx) -> None:
    """Download (a cut one goes on in the next run), check, unpack beside the target, then move it into place whole."""
    archive = c.paths.home / ".cache" / APP_ID / f"graalvm-{GRAAL_VERSION}.tar.gz"
    c.sys.net.download(GRAAL_URL, archive, sha256=GRAAL_SHA256, resume=True)
    out = c.sys.files.temp_dir() / "graalvm"
    shutil.rmtree(out, ignore_errors=True)
    try:
        with tarfile.open(c.sys.files.p(archive)) as tar:
            tar.extractall(out, filter="tar")
    finally:
        c.sys.files.remove_user(archive)
    tops = [p for p in out.iterdir() if p.is_dir()]
    if len(tops) != 1:
        raise KinobuError(E_CHECKSUM, "the GraalVM archive does not hold one folder")
    c.sys.files.install_tree(tops[0], JAVA_DIR)


def graal_step() -> Step:
    """The GraalVM JDK in /opt/java."""
    return Step("apps.graalvm", "Already installed", lambda c: None if graal_installed(c) else
                Change(f"Installed in {JAVA_DIR}"), install_graal, root=True, optional=True, program="java",
                failed=f"Java (GraalVM JDK {GRAAL_VERSION}) could not be installed",
                hint=LATER)


# --- cleanup and the browser ---
def unneeded(c: Ctx) -> list[str]:
    """The packages to purge that are installed and nothing the person has needs; a configured sssd is kept, and what they brought back."""
    return [p for p in APT_PURGE_UNUSED if c.sys.apt.installed(p) and not c.sys.ledger.undone("gone", p)
            and not (p == "sssd" and c.sys.files.exists("/etc/sssd/sssd.conf")) and not c.sys.apt.beyond([p])]


def autoremove_step() -> Step:
    """What nothing needs any more goes, in every run."""
    return Step("apps.autoremove", "Unused packages removed", lambda c: Change("Unused packages removed"),
                lambda c: c.sys.apt.autoremove(), always=True, root=True, optional=True,
                failed="The packages that nothing needs could not be removed")


def browser_steps(ctx: Ctx):
    """The first chosen browser that is installed becomes the default; Firefox stays otherwise, and so does the one that the person
    chose after Kinobu."""
    yield Heading("Default web browser")
    if ctx.sys.ledger.undone("choice", "browser"):
        yield Note("The one that you chose")
        return
    for software_id, desktop in catalogue.BROWSERS:
        if software_id not in ctx.chosen or not (ctx.plan or ctx.sys.files.is_file(f"/usr/share/applications/{desktop}")):
            continue
        name = catalogue.name(software_id)
        yield Step(f"apps.browser.{software_id}", f"{name} (Firefox stays installed)",
                   lambda c, desktop=desktop, name=name: None if c.sys.choice("browser") == desktop else Change(f"{name} (Firefox stays installed)"),
                   lambda c, desktop=desktop: c.sys.choose("browser", desktop), optional=True, program=software_id,
                   failed=f"{name} could not be made the default browser", hint="choose it in Settings > Apps")
        return
    yield Note("Firefox (no other browser is there)")


def steps(ctx: Ctx):
    """The block's steps (install) or its update form."""
    if ctx.mode == UPDATE:
        yield from update_steps(ctx)
        return
    yield Heading("Software sources for the apps you chose")
    other_steam = steam_elsewhere(ctx) if "steam" in ctx.chosen else ""
    repos = [r for r in catalogue.REPOS if r.software in ctx.chosen and not (r.software == "steam" and other_steam)]
    if other_steam:
        yield Note(f"Steam: you have it already, as {other_steam}, and it stays as it is")
    if any(r.software == "steam" for r in repos):
        yield i386_step()
    for repo in repos:
        yield repo_step(repo)
    if not repos and not other_steam:
        yield Note("None needed")
    yield Heading("Updating Ubuntu (this can take a while)")
    yield Step("apps.upgrade", "Ubuntu is up to date", lambda c: Change("Ubuntu is up to date"), upgrade,
               always=True, root=True)
    was_in_libvirt = in_group(ctx, "libvirt")
    yield Heading("Base tools and your apps")
    yield packages_step("apps.packages", f"All {len(wanted_packages(ctx))} packages already installed",
                        wanted_packages, done="Installed what was missing")
    for repo in repos:
        yield vendor_step(repo)
    if "docker" in ctx.chosen:
        yield Note("Docker: use it as sudo docker (you are kept out of the docker group on purpose)")
    if "virtmanager" in ctx.chosen:
        yield from vm_steps(ctx, was_in_libvirt)
    snaps = [s for s in catalogue.software() if s.id in ctx.chosen and s.source.startswith("snap:")]
    if snaps:
        yield Heading("Apps from the Snap Store")
        for entry in snaps:
            yield snap_step(entry.id, entry.source[5:])
    for entry in catalogue.software():
        if entry.id in ctx.chosen and entry.source.startswith("deb:"):
            yield Heading(entry.name)
            yield deb_step(entry.id, entry.source[4:])
    yield from handy_steps(ctx, configure=True)
    yield Heading(f"Java (GraalVM JDK {GRAAL_VERSION})")
    yield graal_step()
    yield Heading("Removing what a desktop does not need")
    yield Step("apps.remove", "Nothing to remove",
               lambda c: Change("Removed: " + " ".join(unneeded(c))) if unneeded(c) else None,
               lambda c: c.sys.apt.remove(unneeded(c), purge=True), root=True, optional=True,
               failed="What a desktop does not need could not be removed")
    yield autoremove_step()
    yield from browser_steps(ctx)


def update_steps(ctx: Ctx):
    """Update what is installed: Ubuntu, snaps, Handy, GraalVM. No new apps (Handy when missing)."""
    old = [step for step in map(key_step, catalogue.REPOS) if step.check(ctx)]
    if old:
        yield Heading("Keys of your apps' sources")
        yield from old
    yield Heading("Updating Ubuntu (this can take a while)")
    yield Step("apps.upgrade", "Ubuntu is up to date", lambda c: Change("Ubuntu is up to date"), upgrade,
               always=True, root=True, optional=True, failed="Ubuntu could not be updated",
               hint="the rest goes on; run it again with internet")
    yield Heading("Apps from the Snap Store")
    yield Step("apps.snap-refresh", "Up to date", lambda c: Change("Up to date"),
               lambda c: c.sys.snap_refresh(), always=True, optional=True, root=True,
               failed="The apps from the Snap Store could not be updated", hint="they update themselves later")
    if ctx.left_out("apt", "handy"):
        yield Heading("Handy")
        yield Note("You took it out, and it stays so (kinobu install puts it back)")
    else:                                 # its settings are the user's after the first run: only a new one gets Kinobu's
        yield from handy_steps(ctx, configure=not ctx.sys.apt.installed("handy"))
    if ctx.sys.files.glob("/opt/java", "graalvm-jdk-*"):
        yield Heading(f"Java (GraalVM JDK {GRAAL_VERSION})")
        yield graal_step()
    if ctx.sys.files.is_file(list(door_files(ctx))[-1]):
        yield Heading("Virtual machines")
        yield door_step()
    yield Heading("Cleaning up")
    yield autoremove_step()


BLOCK = Block("apps", "Applications", "The apps you choose, the development base and a system upgrade", steps,
              update_desc="Ubuntu, the Snap Store apps, Handy and Java; no new apps are added")

