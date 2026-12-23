"""Block "kinobu": the tools Kinobu needs, Kinobu itself for every user (its version, its commands,
the login entry that sets up each user)."""

import hashlib
import shutil
from pathlib import Path

from kinobu import NAME, VERSION
from kinobu.blocks.common import packages_step, render, system_file
from kinobu.engine.step import Block, Change, Ctx, Heading, Step
from kinobu.paths import PYTHON, ROOT, installed_prefix
from kinobu.rollback import skipped
from kinobu.selfupdate import as_tuple

BOOTSTRAP = ["curl", "ca-certificates", "gnupg"]
# Kinobu's commands: name → what the wrapper runs ("kinobu" runs the version's own launcher)
TOOLS = {
    "kinobu": None,
    "kinobu-launch": "launch",
    "kinobu-notify": "notify",
    "kinobu-theme": "theme",
    "kinobu-do": "do",
    "kinobu-login-screen": "login-screen",
    "kinobu-boot-splash": "boot-splash",
    "kinobu-face": "face",
}
COPIED = ("kinobu", "src", "files", "LICENSE")    # what a version folder holds
STAMP = ".kinobu-stamp"
KEEP_VERSIONS = 2


def tree_hash(root: Path = ROOT) -> str:
    """A fingerprint of a version's code and files: the running one, to see any change in a checkout, or another."""
    digest = hashlib.sha256()
    for name in COPIED:
        base = root / name
        items = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for item in items:
            if "__pycache__" in item.parts:
                continue
            digest.update(str(item.relative_to(root)).encode())
            digest.update(item.read_bytes())
    return digest.hexdigest()


def running_installed(ctx: Ctx) -> bool:
    """True when this code already runs from this computer's versions folder."""
    prefix = installed_prefix()
    return prefix is not None and prefix == ctx.paths.prefix


def version_dir(ctx: Ctx) -> str:
    """Where this version lives on the computer."""
    return str(ctx.paths.versions / VERSION)


def check_version(ctx: Ctx) -> Change | None:
    """This version's files are in versions/<v> (same stamp as the running tree)."""
    if running_installed(ctx):
        return None
    if ctx.sys.files.read_text(f"{version_dir(ctx)}/{STAMP}").strip() == tree_hash():
        return None
    return Change(f"{NAME} {VERSION} copied to {version_dir(ctx)}")


def copy_version(ctx: Ctx) -> None:
    """Copy launcher, src/, files/ and LICENSE into a temp tree, stamp it, swap it into place."""
    tmp = ctx.sys.files.temp_dir() / "version"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    for name in COPIED:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, tmp / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(source, tmp / name)
    (tmp / STAMP).write_text(tree_hash() + "\n")
    ctx.sys.files.install_tree(tmp, version_dir(ctx))


def check_current(ctx: Ctx) -> Change | None:
    """`current` points at this version."""
    want = f"versions/{VERSION}"
    return None if ctx.sys.files.read_link(ctx.paths.current) == want else Change(f"{NAME} {VERSION} made the active version")


def others(ctx: Ctx) -> list[str]:
    """Installed versions beyond the KEEP_VERSIONS newest: this one is always kept, and the one the person went back from never is.
    One that is newer was never the active one (an update that was left at its question, or waits for an answer in another
    window): it neither goes nor takes the place of the one from before, which `kinobu rollback` needs."""
    names, back_from = ctx.sys.files.listdir(ctx.paths.versions), skipped(ctx.sys, ctx.paths)
    halfway = [n for n in names if n.endswith((".new", ".old"))]               # what a run that was cut left of another version
    earlier = sorted((n for n in names if n != back_from and () < as_tuple(n) < as_tuple(VERSION)), key=as_tuple, reverse=True)
    return [n for n in names if n in earlier[KEEP_VERSIONS - 1:] or n == back_from != VERSION or n in halfway]


def wrapper(ctx: Ctx, command: str) -> str:
    """The small sh script of one of Kinobu's commands."""
    current = ctx.paths.current
    tool = TOOLS[command]
    if tool is None:
        body = f'exec "{current}/kinobu" "$@"'
    else:
        body = f'exec {PYTHON} -I -X utf8 "{current}/src/kinobu/run.py" {tool} "$@"'
    return f"#!/bin/sh\n# {NAME}'s {command}: runs the active version. Rewritten by every {NAME} run.\n{body}\n"


def steps(ctx: Ctx):
    """The block's steps."""
    yield Heading("Tools Kinobu needs")
    yield packages_step("kinobu.bootstrap", "Already there", lambda c: BOOTSTRAP,
                        done=f"Installed the tools {NAME} needs", whole=True)
    yield Heading(f"{NAME} for every user of this computer")
    yield Step("kinobu.version", f"{NAME} {VERSION} is installed", check_version, copy_version, root=True)
    yield Step("kinobu.current", f"{NAME} {VERSION} is the active version", check_current,
               lambda c: c.sys.files.link(f"versions/{VERSION}", c.paths.current), root=True)
    yield Step("kinobu.prune", "No old versions left over",
               lambda c: Change(f"Old versions removed: {', '.join(others(c))}") if others(c) else None,
               lambda c: [c.sys.files.remove(c.paths.versions / n) for n in others(c)], root=True)
    for command in TOOLS:
        yield system_file(f"kinobu.bin.{command}", str(ctx.paths.command(command)),
                          lambda c, command=command: wrapper(c, command), f"The {command} command", mode=0o755)
    yield system_file("kinobu.login-entry", str(ctx.paths.autostart / "kinobu-user.desktop"),
                      lambda c: render("apps/user-setup.desktop", LAUNCHER=c.paths.command("kinobu-launch")),
                      "The login entry sets up each user", done="Login entry written: each user gets their part")


BLOCK = Block("kinobu", NAME, "Kinobu itself, for every user of this computer", steps,
              update_desc="Kinobu itself, for every user of this computer")

