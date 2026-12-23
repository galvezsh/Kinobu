"""Block "look": Seasons and the theme engine for every user, the icon and cursor packs Ubuntu lacks,
and each user's look (their look.toml decides; a new user starts with the Kinobu theme).
The themes, their CSS templates and the translations are read from the active version's files/."""

import shutil
import tarfile
import zipfile
from pathlib import Path

from kinobu import APP_ID
from kinobu.apps.theme import SETTINGS_KEYS
from kinobu.blocks.common import AGAIN, render, system_file
from kinobu.engine.step import Block, Change, Ctx, Heading, Note, Step
from kinobu.errors import E_CHECKSUM, KinobuError

THEME = "kinobu"                    # the theme a new user starts with; Seasons changes it
# Packs not in Ubuntu's archive that ship ready-made: (name, URL, SHA-256, folders "path[:installed name]")
PACKS = (
    ("kora", "https://codeload.github.com/bikass/kora/tar.gz/refs/tags/v2.0.6",
     "159bdb7a09409a12e54a71136ec8889c51b0bf7c145c8b20e3509dc1e90089bd", "kora-2.0.6/kora:kora kora-2.0.6/kora-pgrey:kora-pgrey"),
    ("phinger-cursors", "https://github.com/phisch/phinger-cursors/releases/download/v2.2/phinger-cursors-variants.tar.bz2",
     "46d4cfc30a38c19cada3339027b5a78f7b0bf74f3220eba7001c4fdd9d5a6e56", "phinger-cursors-dark phinger-cursors-light"),
    ("catppuccin-cursors-mocha",
     "https://github.com/catppuccin/cursors/releases/download/v2.0.0/catppuccin-mocha-dark-cursors.zip",
     "a4d976491bdb1b1311b2de88327cad3f1c66c2d9da896e0c56362a660c802585", "catppuccin-mocha-dark-cursors"),
    ("catppuccin-cursors-latte",
     "https://github.com/catppuccin/cursors/releases/download/v2.0.0/catppuccin-latte-light-cursors.zip",
     "4c0752cfa2da6c4cbcfe9539ca92585144b34651f22acf6cecf18850cb938880", "catppuccin-latte-light-cursors"),
    ("nordzy-cursors", "https://github.com/guillaumeboehm/Nordzy-cursors/releases/download/v2.4.0/Nordzy-cursors.tar.gz",
     "3451c1221d58562a5eb647c45f3f7b5e2bbfe0aacf10d9cbc899bc36e5239e5a", "Nordzy-cursors"),
    ("nordzy-cursors-white",
     "https://github.com/guillaumeboehm/Nordzy-cursors/releases/download/v2.4.0/Nordzy-cursors-white.tar.gz",
     "5873641192f7c89692f1335c525969879307482c0f70283142f3fa65cfa74ff6", "Nordzy-cursors-white"),
    ("macos-cursors", "https://github.com/ful1e5/apple_cursor/releases/download/v2.0.1/macOS.tar.xz",
     "9c6e5e13b068ce51a9e90a9abd6ce232ec7d25d4ceb05aa8ac76efbb99c76762", "macOS macOS-White"),
    ("whitesur-cursors",
     "https://codeload.github.com/vinceliuice/WhiteSur-cursors/tar.gz/e190baf618ed95ee217d2fd45589bd309b37672b",
     "35c817c2c26bc4d2c06801cfe6c924a068ad771d3846c5203b04d1c893dd5664",
     "WhiteSur-cursors-e190baf618ed95ee217d2fd45589bd309b37672b/dist:WhiteSur-cursors"),
)


# Kinobu's logo for Ubuntu Dock's Show Apps button, inside an icon theme
SHOW_APPS, SHOW_APPS_THEMES = "scalable/actions/view-app-grid-ubuntu-symbolic.svg", ("Yaru", "hicolor")


def pack_mark(ctx: Ctx, name: str) -> Path:
    """The file that says which version of a pack is installed."""
    return ctx.paths.icons / f".{APP_ID}" / name


def pack_folders(ctx: Ctx, folders: str) -> list[Path]:
    """Where the folders of a pack ("path[:installed name] …") are installed."""
    return [ctx.paths.icons / item.rsplit("/", 1)[-1].rpartition(":")[2] for item in folders.split()]


def pack_step(name: str, url: str, sha256: str, folders: str) -> Step:
    """One pack, installed in PREFIX/share/icons for every user; its mark file holds its checksum."""

    def apply(c: Ctx) -> None:
        """Download, check, unpack, put each folder in place whole, then the mark."""
        archive = c.sys.files.temp_file(f"pack-{name}")
        c.sys.net.download(url, archive, sha256=sha256)
        out = c.sys.files.temp_dir() / f"pack-{name}.d"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        real = c.sys.files.p(archive)
        if url.endswith(".zip"):
            with zipfile.ZipFile(real) as z:
                for member in z.namelist():
                    if member.startswith("/") or ".." in member.split("/"):
                        raise KinobuError(E_CHECKSUM, f"{name}: unsafe path in its archive")
                z.extractall(out)
        else:
            with tarfile.open(real) as tar:
                tar.extractall(out, filter="data")
        for item in folders.split():
            path, _, installed = item.partition(":")
            folder = out / path
            if not folder.is_dir():
                raise KinobuError(E_CHECKSUM, f"{name}: {path} is missing from its archive")
            c.sys.files.install_tree(folder, c.paths.icons / (installed or path.rsplit("/", 1)[-1]))
        c.sys.files.put(pack_mark(c, name), sha256 + "\n")

    def check(c: Ctx) -> Change | None:
        """Its mark and its folders. One that somebody took out comes back only with an install."""
        put, there = c.sys.files.read_text(pack_mark(c, name)).strip(), all(map(c.sys.files.is_dir, pack_folders(c, folders)))
        return None if (there and put == sha256) or (put and not there and c.updating) else Change(f"{name} installed")

    return Step(f"look.pack.{name}", name, check, apply, optional=True, root=True,
                failed=f"{name} could not be installed", hint=f"themes that use it show Yaru's until then; {AGAIN}")


def system_steps(ctx: Ctx):
    """Seasons in the app grid, Kinobu's Show Apps icon and the packs."""
    yield Heading("Themes: Seasons and the theme engine")
    launcher = ctx.paths.command("kinobu-launch")
    yield system_file("look.seasons", str(ctx.paths.applications / "os.kinobu.Themes.desktop"),
                      lambda c: render("apps/seasons.desktop", LAUNCHER=launcher), "Seasons is in the app grid")
    yield system_file("look.seasons-icon", str(ctx.paths.icons / "hicolor/scalable/apps/os.kinobu.Themes.svg"),
                      lambda c: render("apps/seasons.svg"), "Seasons' icon is installed")
    # Ubuntu Dock's Show Apps button looks for view-app-grid-ubuntu-symbolic: Kinobu's logo in its place,
    # in Yaru (found before Ubuntu's own in /usr/share) and in hicolor (for the other packs)
    for theme in SHOW_APPS_THEMES:
        yield system_file(f"look.show-apps.{theme}",
                          str(ctx.paths.icons / theme / SHOW_APPS),
                          lambda c: render("branding/show-apps-symbolic.svg"), f"Show Apps icon ({theme})")
    yield Heading("Icons and cursors for the themes")
    for pack in PACKS:
        yield pack_step(*pack)
    yield Note("And the packs from Ubuntu: Papirus, Numix Circle, elementary, Bibata, Breeze")


def has_theme(c: Ctx) -> bool:
    """True when the user's look.toml names a theme."""
    for line in c.sys.files.read_text(c.paths.config / "look.toml").splitlines():
        key, _, value = line.partition("=")
        if key.strip() == "theme" and value.strip().strip('"'):
            return True
    return False


def note_look(c: Ctx) -> None:
    """Write down what the settings a theme changes were before the first one (kinobu-theme writes them)."""
    for key in SETTINGS_KEYS:
        if c.sys.ledger.find("setting", key) is None:
            c.sys.ledger.record("setting", key, user=True, look=True, was=c.sys.dconf.read(key) or None)


def apply_look(c: Ctx) -> None:
    """kinobu-theme refresh (the user's choices) or set THEME (a new user); its notes are shown."""
    note_look(c)
    action = ["refresh"] if has_theme(c) else ["set", THEME]
    out = c.sys.proc.run([str(c.paths.command("kinobu-theme")), *action], capture=True).out
    for line in out.splitlines():
        if line.startswith("· "):
            c.ui.info(line[2:])


def user_steps(ctx: Ctx):
    """The user's look."""
    yield Heading("Your look")
    if ctx.plan or ctx.sys.files.is_file(ctx.paths.command("kinobu-theme")):
        new = not has_theme(ctx)
        yield Step("look.apply", "Your theme and your picks are kept (Seasons changes them)",
                   lambda c: Change(f"The {THEME} theme: choose another one, and your icons, cursor, fonts and "
                                    "wallpapers, in Seasons" if new else
                                    "Your theme and your picks are kept (Seasons changes them)"),
                   apply_look, always=True, optional=True, failed="The theme could not be applied",
                   hint="open Seasons to choose one")
    else:
        ctx.ui.warn("The theme engine is not installed: run kinobu install")


def steps(ctx: Ctx):
    """The block's steps."""
    if ctx.sys.system_writes:
        yield from system_steps(ctx)
    yield from user_steps(ctx)


BLOCK = Block("look", "Look", "Themes (Seasons), icons, cursors and your look", steps,
              update_desc="The themes, icons and cursors, and your look (your choices are kept)", extra=True)
