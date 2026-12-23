"""Updates from Kinobu's GitHub releases (core.md §8): `kinobu update` asks for the latest release, checks
it (SHA256SUMS, GitHub's digest, the release signature when the running version ships the release key),
unpacks it into versions/X.Y.Z and hands the run over to it. The new version's own `kinobu` block then
makes it the active one, so a cancelled update leaves the computer on the version it had."""

import hashlib
import io
import os
import re
import shutil
import tarfile
from collections.abc import Callable
from pathlib import Path

from kinobu import NAME, REPOSITORY, VERSION
from kinobu.errors import E_CHECKSUM, E_SIGNATURE, E_UPDATE, KinobuError
from kinobu.paths import Paths, files_dir, installed_prefix, is_checkout
from kinobu.system import System
from kinobu.system.files import sha256_of
from kinobu.ui.term import Ui

API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
RELEASE_KEY = "release-key.asc"      # files/release-key.asc: added by the owner, never by an agent
VERSION_LINE = re.compile(r'^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"$', re.M)


def as_tuple(version: str) -> tuple[int, ...]:
    """"0.4.10" → (0, 4, 10); () when it is not a plain release number."""
    return tuple(int(x) for x in version.split(".")) if re.fullmatch(r"[0-9]+(\.[0-9]+){2}", version) else ()


class Release:
    """The latest published release: its version and assets."""

    def __init__(self, data: dict) -> None:
        """Read the API's answer."""
        self.version = str(data.get("tag_name", "")).removeprefix("v")
        self.prerelease = bool(data.get("prerelease") or data.get("draft"))
        self.assets = {str(a.get("name")): a for a in data.get("assets", []) if isinstance(a, dict)}
        self.archive = f"{NAME.lower()}-{self.version}.tar.gz"

    def url(self, name: str) -> str:
        """An asset's download address ("" when the release lacks it)."""
        return str(self.assets.get(name, {}).get("browser_download_url", ""))

    def digest(self, name: str) -> str:
        """GitHub's own SHA-256 of an asset ("" when the API gives none)."""
        value = str(self.assets.get(name, {}).get("digest") or "")
        return value.removeprefix("sha256:") if value.startswith("sha256:") else ""

    def newer(self) -> bool:
        """True when this release is a newer plain release than the running version."""
        return not self.prerelease and as_tuple(self.version) > as_tuple(VERSION)


def latest(ui: Ui, system: System) -> Release | None:
    """The latest release, None when GitHub cannot be asked (the installed version is re-applied)."""
    data = system.net.get_json(API)
    if not isinstance(data, dict) or "tag_name" not in data:
        ui.warn(f"GitHub could not be asked for a newer {NAME} (offline, or too many requests): "
                f"{NAME} {VERSION} is applied again")
        return None
    return Release(data)


def expected_sum(sums: str, name: str) -> str:
    """The SHA-256 SHA256SUMS gives for a file ("" when it is not listed)."""
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name and re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            return parts[0]
    return ""


def check_signature(system: System, release: Release, sums: str) -> None:
    """SHA256SUMS.asc must verify against the release key the running version ships (when it ships one)."""
    key = files_dir() / RELEASE_KEY
    if not key.is_file():
        return
    signature = system.net.get_text(release.url("SHA256SUMS.asc")) if release.url("SHA256SUMS.asc") else None
    if not signature:
        raise KinobuError(E_SIGNATURE, f"{NAME} {release.version} is not signed", "the update was stopped")
    tmp = system.files.temp_dir()
    (tmp / "SHA256SUMS").write_text(sums)
    (tmp / "SHA256SUMS.asc").write_text(signature)
    system.proc.run(["gpg", "--batch", "--yes", "--dearmor", "-o", str(tmp / "release.gpg"), str(key)], live=False)
    done = system.proc.run(["gpgv", "--keyring", str(tmp / "release.gpg"), str(tmp / "SHA256SUMS.asc"),
                            str(tmp / "SHA256SUMS")], check=False, live=False)
    if not done.ok:
        raise KinobuError(E_SIGNATURE, f"The signature of {NAME} {release.version} does not match its key",
                          "the update was stopped; nothing was changed")


def contents(top: Path) -> dict[str, str]:
    """Every file under a folder with its checksum, every link with where it goes, and anything odd."""
    found = {}
    for path in top.rglob("*"):
        if path.is_symlink():
            found[str(path.relative_to(top))] = f"-> {path.readlink()}"
        elif path.is_file():
            found[str(path.relative_to(top))] = sha256_of(path)
        elif not path.is_dir():
            found[str(path.relative_to(top))] = "neither a file nor a folder"
    return found


def packed(tar: tarfile.TarFile) -> dict[str, str]:
    """The same for what is inside an archive, without its first folder."""
    found = {}
    for member in tar.getmembers():
        name = member.name.partition("/")[2]
        if member.issym():
            found[name] = f"-> {member.linkname}"
        elif (file := tar.extractfile(member)) is not None:
            found[name] = hashlib.sha256(file.read()).hexdigest()
    return found


def fetch(ui: Ui, system: System, release: Release) -> tuple[Path, dict[str, str]]:
    """Download and check the release archive; its unpacked folder, and what there must be in it (`packed`)."""
    sums = system.net.get_text(release.url("SHA256SUMS")) if release.url("SHA256SUMS") else None
    if not sums or not release.url(release.archive):
        raise KinobuError(E_UPDATE, f"{NAME} {release.version}'s release is incomplete", "try again later")
    check_signature(system, release, sums)
    sha = expected_sum(sums, release.archive)
    if not sha:
        raise KinobuError(E_CHECKSUM, f"{release.archive} is not in SHA256SUMS")
    if release.digest(release.archive) and release.digest(release.archive) != sha:
        raise KinobuError(E_CHECKSUM, f"{release.archive}: GitHub's checksum and SHA256SUMS differ")
    archive = system.files.temp_file(release.archive)
    ui.info(f"Downloading {NAME} {release.version}")
    system.net.download(release.url(release.archive), archive, sha256=sha)
    raw = system.files.p(archive).read_bytes()             # once: what is checked is what is unpacked
    if hashlib.sha256(raw).hexdigest() != sha:
        raise KinobuError(E_CHECKSUM, f"{release.archive} did not match its checksum: it was not used")
    out = system.files.temp_dir() / "release"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        inside = packed(tar)
        tar.extractall(out, filter="data")
    tops = [p for p in out.iterdir() if p.is_dir()]
    init = tops[0] / "src" / "kinobu" / "__init__.py" if len(tops) == 1 else None
    found = VERSION_LINE.search(init.read_text()) if init and init.is_file() else None
    if not found or found.group(1) != release.version:
        raise KinobuError(E_UPDATE, f"The archive of {NAME} {release.version} does not hold that version")
    return tops[0], inside


def maybe_switch(ui: Ui, system: System, paths: Paths, execv=os.execv, ask: Callable[[str], bool] | None = None) -> None:
    """When a newer release exists: check it, put it in versions/X.Y.Z and run its update instead. One the person
    went back from (`kinobu rollback`) only comes if ask(question) says so.
    A git checkout or a downloaded copy is the version the person chose: it is never replaced."""
    if is_checkout() or installed_prefix() != paths.prefix:
        return
    ui.step(f"Looking for a newer {NAME}")
    release = latest(ui, system)
    if release is None:
        return
    if not release.newer():
        ui.ok(f"{NAME} {VERSION} is the latest")
        return
    back_from = system.files.read_text(paths.skipped).partition("\n")[0].strip()
    if release.version == back_from and not (ask and ask(
            f"You went back from {NAME} {back_from}. Press Enter to try it again, or Q to stay with {NAME} {VERSION}.")):
        ui.ok(f"Staying with {NAME} {VERSION}")
        return
    ui.ok(f"{NAME} {release.version} is out (this computer has {VERSION})")
    top, inside = fetch(ui, system, release)
    target = paths.versions / release.version
    system.proc.sudo_start()
    from kinobu.engine.runner import Lock
    with Lock(paths.lock):                           # one that is there already may be running in another window
        if contents(system.files.p(target)) != inside:
            system.files.install_tree(top, target)
        if contents(system.files.p(target)) != inside:           # the folder it is copied from is the person's
            system.files.remove(target)
            raise KinobuError(E_CHECKSUM, f"The files of {NAME} {release.version} changed while they were being copied",
                              "the update was stopped; run it again")
    ui.ok(f"{NAME} {release.version} checked and unpacked; it carries on with the update")
    launcher = str(target / "kinobu")
    system.files.cleanup()
    execv("/bin/sh", ["sh", launcher, "update", "--continued"])
