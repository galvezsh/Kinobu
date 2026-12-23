"""Ollama for the whole computer, as its page says to put it by hand (https://docs.ollama.com/linux), from its release on
GitHub. Not with its installer, that takes out the one that is there before it has the new one, gets it whole (1.8 GB) in each
update though it is the same, and with an NVIDIA card without its driver adds NVIDIA's own source of programs, over Ubuntu's."""

import getpass
import re

from kinobu import APP_ID
from kinobu.engine.step import Ctx
from kinobu.errors import E_CHECKSUM, E_DOWNLOAD, KinobuError
from kinobu.system.net import Release

REPOSITORY = "ollama/ollama"
PAGE = "https://ollama.com/download"
PROGRAM, LIBRARY, KEEPS = "/usr/local/bin/ollama", "/usr/local/lib/ollama", "/usr/share/ollama"
SERVICE = "ollama.service"
UNIT = f"/etc/systemd/system/{SERVICE}"
UNIT_TEXT = f"""[Unit]
Description=Ollama Service
After=network-online.target

[Service]
ExecStart={PROGRAM} serve
User=ollama
Group=ollama
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
"""
NEW, OLD = f"{LIBRARY}.new", f"{LIBRARY}.old"


def version(ctx: Ctx) -> str:
    """The version of the one that is there, "" when it does not start. It is not to ask its service, that may be an older one."""
    said = ctx.sys.proc.out([PROGRAM, "--version"], env={"OLLAMA_HOST": "127.0.0.1:1"}, timeout=20)
    return next(reversed(re.findall(r"version is (\d\S*)", said)), "")


def old(ctx: Ctx, release: Release) -> bool:
    """True when the release is newer than what there is."""
    now = version(ctx)
    return not now or not ctx.sys.apt.version_ge(now.replace("-", "~"), release.version.replace("-", "~"))


def archives(ctx: Ctx, release: Release | None) -> list[str]:
    """The files of the release that this computer needs, each with its SHA-256; an error without one."""
    amd = "AMD" in ctx.sys.proc.out(["lspci", "-d", "1002:"])
    names = ["ollama-linux-amd64.tar.zst", *(["ollama-linux-amd64-rocm.tar.zst"] if amd else [])]
    if release is None or not all(release.url(name) for name in names):
        raise KinobuError(E_DOWNLOAD, "Ollama's release could not be found", f"run Kinobu again later, or see {PAGE}")
    if not all(release.digest(name) for name in names):
        raise KinobuError(E_CHECKSUM, f"Ollama {release.version} has no published checksum: not installed", f"see {PAGE}")
    return names


def put(ctx: Ctx, release: Release | None) -> None:
    """The programs of a release in their place, all or none: the one that is there goes on until the new one is whole."""
    names, files = archives(ctx, release), ctx.sys.files
    cache, wanted = ctx.paths.home / ".cache" / APP_ID, {name: f"{release.version}-{name}" for name in names}
    for left in files.glob(cache, "*-ollama-linux-*"):                 # of another version, cut halfway
        if left.name.removesuffix(".part") not in wanted.values():
            files.remove_user(left)
    files.remove(NEW)
    try:
        for name in names:
            archive = cache / wanted[name]
            ctx.ui.info(f"Downloading Ollama {release.version} ({release.size(name) / 1e9:.1f} GB)")
            ctx.sys.net.download(release.url(name), archive, sha256=release.digest(name), resume=True)
            try:
                files.unpack(archive, release.digest(name), NEW)
            finally:
                files.remove_user(archive)
        if not files.is_file(f"{NEW}/bin/ollama") or not files.is_dir(f"{NEW}/lib/ollama"):
            raise KinobuError(E_CHECKSUM, f"Ollama {release.version} does not have the files that were expected", f"see {PAGE}")
        files.on_disk(NEW)
        files.remove(OLD)
        if files.exists(LIBRARY):
            files.set_aside(LIBRARY, OLD, user=False)
        files.mkdir("/usr/local/bin")
        files.set_aside(f"{NEW}/lib/ollama", LIBRARY, user=False)
        files.set_aside(f"{NEW}/bin/ollama", PROGRAM, user=False)
    finally:
        files.remove(NEW)
    files.remove(OLD)


def missing(ctx: Ctx) -> bool:
    """True when it is there and nothing starts it."""
    return ctx.sys.files.is_file(PROGRAM) and not ctx.sys.unit_state(SERVICE)


def serve(ctx: Ctx) -> None:
    """The service that the apps talk to (127.0.0.1:11434), as a user of its own that reaches the graphics card and keeps the models; the
    person, in its group, reads them. The user and the group go with the tool (undo.py), not as things of their own in the list."""
    run = ctx.sys.proc.run
    if "\nollama:" not in "\n" + ctx.sys.files.read_text("/etc/passwd"):
        run(["useradd", "-r", "-s", "/bin/false", "-U", "-G", "render,video", "-m", "-d", KEEPS, "ollama"], root=True, live=False)
    run(["usermod", "-aG", "ollama", getpass.getuser()], root=True, live=False)
    ctx.sys.files.put(UNIT, UNIT_TEXT)
    ctx.sys.unit("enable", SERVICE, now=True)


def renew(ctx: Ctx, release: Release | None) -> None:
    """A newer one, and its service started again if it was on."""
    put(ctx, release)
    if ctx.sys.unit_state(SERVICE):
        ctx.sys.unit("try-restart", SERVICE)
