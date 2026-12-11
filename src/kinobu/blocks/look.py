"""Block "look": Seasons and the theme engine for every user, the icon and cursor packs Ubuntu lacks,
and each user's look (their look.toml decides; a new user starts with the Kinobu theme).
The themes, their CSS templates and the translations are read from the active version's files/."""

import shutil
import tarfile
import zipfile

from kinobu import APP_ID
from kinobu.blocks.common import render, system_file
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
ACCENT_LEFTOVER = ("CustomAccentExtension Start", "CustomAccentExtension End")


def pack_step(name: str, url: str, sha256: str, folders: str) -> Step:
    """One pack, installed in PREFIX/share/icons for every user; its mark file holds its checksum."""

    def mark(c: Ctx) -> str:
        """The pack's mark file."""
        return str(c.paths.icons / f".{APP_ID}" / name)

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
        c.sys.files.put(mark(c), sha256 + "\n")

    return Step(f"look.pack.{name}", name, lambda c: None if c.sys.files.read_text(mark(c)).strip() == sha256
                else Change(f"{name} installed"), apply, optional=True, root=True,
                hint="themes that use it show Yaru's instead")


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
    for theme in ("Yaru", "hicolor"):
        yield system_file(f"look.show-apps.{theme}",
                          str(ctx.paths.icons / theme / "scalable/actions/view-app-grid-ubuntu-symbolic.svg"),
                          lambda c: render("branding/show-apps-symbolic.svg"), f"Show Apps icon ({theme})")
    yield Heading("Icons and cursors for the themes")
    for pack in PACKS:
        yield pack_step(*pack)
    yield Note("And the packs from Ubuntu: Papirus, Numix Circle, elementary, Bibata, Breeze")


def accent_leftover(c: Ctx) -> list[str]:
    """GTK CSS files that still import the removed Custom Accent Colors extension's file."""
    found = []
    for folder in ("gtk-4.0", "gtk-3.0"):
        css = c.paths.home / ".config" / folder / "gtk.css"
        if ACCENT_LEFTOVER[0] in c.sys.files.read_text(css) and not c.sys.files.exists(css.parent / "custom-accent.css"):
            found.append(str(css))
    return found


def drop_accent_leftover(c: Ctx) -> None:
    """Remove the extension's block from those files."""
    for css in accent_leftover(c):
        kept, skip = [], False
        for line in c.sys.files.read_text(css).splitlines(keepends=True):
            if ACCENT_LEFTOVER[0] in line:
                skip = True
            if not skip:
                kept.append(line)
            if ACCENT_LEFTOVER[1] in line:
                skip = False
        c.sys.files.put_user(css, "".join(kept))


def has_theme(c: Ctx) -> bool:
    """True when the user's look.toml names a theme."""
    for line in c.sys.files.read_text(c.paths.config / "look.toml").splitlines():
        key, _, value = line.partition("=")
        if key.strip() == "theme" and value.strip().strip('"'):
            return True
    return False


def apply_look(c: Ctx) -> None:
    """kinobu-theme refresh (the user's choices) or set THEME (a new user); its notes are shown."""
    action = ["refresh"] if has_theme(c) else ["set", THEME]
    out = c.sys.proc.run([str(c.paths.command("kinobu-theme")), *action], capture=True).out
    for line in out.splitlines():
        if line.startswith("· "):
            c.ui.info(line[2:])


def user_steps(ctx: Ctx):
    """The user's look."""
    yield Heading("Your look")
    yield Step("look.accent-leftover", "No leftovers of the old accent extension",
               lambda c: Change("Removed the old accent extension's leftovers") if accent_leftover(c) else None,
               drop_accent_leftover)
    if ctx.plan or ctx.sys.files.is_file(ctx.paths.command("kinobu-theme")):
        new = not has_theme(ctx)
        yield Step("look.apply", "Your theme and your picks are kept (Seasons changes them)",
                   lambda c: Change(f"The {THEME} theme: choose another one, and your icons, cursor, fonts and "
                                    "wallpapers, in Seasons" if new else
                                    "Your theme and your picks are kept (Seasons changes them)"),
                   apply_look, always=True, optional=True, hint="open Seasons to choose one")
    else:
        ctx.ui.warn("The theme engine is not installed: run kinobu install")


def steps(ctx: Ctx):
    """The block's steps."""
    if ctx.sys.system_writes:
        yield from system_steps(ctx)
    yield from user_steps(ctx)


BLOCK = Block("look", "Look", "Themes (Seasons), icons, cursors and your look", steps,
              update_desc="The themes, icons and cursors, and your look (your choices are kept)")
