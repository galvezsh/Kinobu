"""Block "shell": Oh My Bash, the Nerd Font, ~/.bashrc, fastfetch, the terminals' font, the account
picture."""

import json
import random
import re
import tarfile
from pathlib import Path

from kinobu import NAME, VERSION
from kinobu.blocks.apps import JAVA_DIR
from kinobu.blocks.common import AGAIN, LATER, packages_step, render, unless_out, user_file
from kinobu.blocks.services import ydotool_retry
from kinobu.engine.step import Block, Change, Ctx, Heading, Note, Step
from kinobu.errors import E_FILE, KinobuError

# Shell: Oh My Bash + a Nerd Font for its icons
OMB_URL = "https://github.com/ohmybash/oh-my-bash.git"
# The one version of it that is brought, read before: git names a commit by the checksum of all that is in it, so nothing else can
# come in its place. Its date (`git log -1 --format=%ct`) tells an older one from one that the person renewed by themselves
OMB_COMMIT, OMB_TIME = "94c2977eda06f230aafa9628fcd869123f01896b", 1793179367       # 2026-10-28
# Without the person's settings of git (another address, no certificates) nor questions: git asks on the terminal by itself, and
# nobody would see it
GIT_ALONE = {"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
OMB_LIMIT = 120                         # seconds
OMB_THEME = "powerbash10k"
OMB_PLUGINS = ["git"]
OMB_COMPLETIONS = ["git", "ssh"]
OMB_ALIASES = ["general"]
# Used by files/shell/bashrc.sh, each if it is there; wl-clipboard, by the agents to read and write the clipboard
TERMINAL_TOOLS = ("fzf", "zoxide", "eza", "bat", "btop", "tealdeer", "wl-clipboard")
SHELL_ALIASES = {"ll": "ls -lhav"}      # loaded after Oh My Bash, so they win
NERD_FONT_VERSION = "v3.5.1"
NERD_FONT_ARCHIVE = "UbuntuSans"       # https://github.com/ryanoasis/nerd-fonts/releases
NERD_FONT_SHA256 = "abcbf48bb68e2dd09d43dc0ea04f6878cc8ee46334a9f9ce52b51e06f31aa0d0"
NERD_FONT_FILES = re.compile(r"UbuntuSansMonoNerdFontMono-.*\.ttf$")
NERD_FONT_FAMILY = "UbuntuSansMono Nerd Font Mono"
NERD_FONT_STYLES = {f":style={style}" for style in ("Regular", "Bold", "Italic", "Bold Italic")}
FONT_FOLDER = f".local/share/fonts/NerdFonts/{NERD_FONT_ARCHIVE}"     # in the user's folder
TERMINAL_FONT_SIZE = 11
VSCODE_SETTINGS = ".config/Code/User/settings.json"
VSCODE_FONT_KEY = "terminal.integrated.fontFamily"
PTYXIS = "/org/gnome/Ptyxis"
ACCOUNT_FACES = "/usr/share/pixmaps/faces"   # GNOME's own account pictures
JETBRAINS_IDES = ("intellij-idea", "pycharm", "webstorm", "clion", "goland", "rider", "phpstorm", "rubymine",
                  "rustrover", "datagrip", "android-studio")
PTYXIS_SCHEMA = "/usr/share/glib-2.0/schemas/org.gnome.Ptyxis.gschema.xml"
BEGIN, END = "# >>> kinobu >>>", "# <<< kinobu <<<"
ACCOUNTS = "org.freedesktop.Accounts"


# --- Oh My Bash and the font ---
def clone_omb(c: Ctx) -> None:
    """Its version put in ~/.oh-my-bash, as a clone would leave it. One that a cut left halfway goes first."""
    folder = c.paths.home / ".oh-my-bash"
    if c.sys.files.exists(folder / ".git"):
        c.sys.files.remove_user(folder)
    elif c.sys.files.exists(folder):
        raise KinobuError(E_FILE, "there is a ~/.oh-my-bash that is something else")
    with c.sys.files.beside(folder) as new:
        c.sys.proc.run(["git", "init", "--quiet", "--initial-branch=master", str(new)], env=GIT_ALONE)
        for todo in (["remote", "add", "origin", OMB_URL], ["fetch", "--depth", "1", OMB_URL, OMB_COMMIT], ["reset", "--hard", "--quiet", OMB_COMMIT]):
            c.sys.proc.run(["git", "-C", str(new), *todo], env=GIT_ALONE)


def theirs_in(c: Ctx, folder: str) -> bool:
    """True when the person put something of theirs in Oh My Bash (its custom/ is for that) or next to the terminal's font."""
    if folder == str(c.paths.home / FONT_FOLDER):
        return any(not NERD_FONT_FILES.search(name) for name in c.sys.files.listdir(folder) if not name.startswith("."))
    if folder != str(c.paths.home / ".oh-my-bash"):
        return False
    said = c.sys.proc.run(["git", "-C", folder, "status", "--porcelain", "--ignored", "--", ".", ":!cache", ":!log"], env=GIT_ALONE,
                          capture=True, check=False, live=False)
    return not said.ok or bool(said.out.strip())            # when git cannot say it, it may be so


def omb_step() -> Step:
    """Oh My Bash, cloned (its installer would replace ~/.bashrc)."""
    return Step("shell.omb", "Oh My Bash already installed",
                lambda c: None if c.sys.files.is_file(c.paths.home / ".oh-my-bash/oh-my-bash.sh")
                else Change("Oh My Bash installed in ~/.oh-my-bash"),
                clone_omb, optional=True, failed="Oh My Bash could not be installed", hint=LATER)


def renew_omb(c: Ctx) -> None:
    """Kinobu's version of it over an older one, with what the person has in it; and out with the lock that its own question left when its
    terminal was closed."""
    folder = c.paths.home / ".oh-my-bash"
    c.sys.files.remove_user(folder / "log/update.lock")
    for todo in (["fetch", "--quiet", OMB_URL, OMB_COMMIT], ["merge", "--ff-only", "--quiet", OMB_COMMIT]):
        c.sys.proc.run(["git", "-C", str(folder), *todo], env=GIT_ALONE, timeout=OMB_LIMIT)


def omb_renewed(ctx: Ctx) -> Step | None:
    """Oh My Bash brought to Kinobu's version; nothing for one that the person put in another way, or has in another branch."""
    folder = ctx.paths.home / ".oh-my-bash"
    if ctx.sys.files.read_text(folder / ".git/HEAD").strip() != "ref: refs/heads/master":
        return None

    def check(c: Ctx) -> Change | None:
        """An older one, or one that git cannot say → a change. A newer one is the person's."""
        said = c.sys.proc.run(["git", "-C", str(folder), "log", "-1", "--format=%ct"], env=GIT_ALONE, capture=True, check=False, live=False)
        when = said.out.strip()
        return None if said.ok and when.isdigit() and int(when) >= OMB_TIME else Change("Oh My Bash is up to date")

    return Step("shell.omb.update", "Oh My Bash is up to date", check, renew_omb, optional=True, failed="Oh My Bash could not be updated", hint=AGAIN)


def font_installed(c: Ctx) -> bool:
    """True when fontconfig has the Nerd Font with its four styles, whoever put it: one that was cut has some, or is not in its place."""
    styles = set(c.sys.proc.out(["fc-list", f":family={NERD_FONT_FAMILY}", "style"]).split("\n"))
    return NERD_FONT_STYLES <= styles and not c.sys.files.exists(c.paths.home / f"{FONT_FOLDER}.new")


def install_font(c: Ctx) -> None:
    """Download (checksum verified), unpack only the mono files beside its folder, which is there when it is whole; refresh the font cache."""
    archive = c.sys.files.temp_file("nerdfont.tar.xz")
    c.sys.net.download(f"https://github.com/ryanoasis/nerd-fonts/releases/download/{NERD_FONT_VERSION}/"
                       f"{NERD_FONT_ARCHIVE}.tar.xz", archive, sha256=NERD_FONT_SHA256)
    path = c.paths.home / FONT_FOLDER
    for name in filter(NERD_FONT_FILES.search, c.sys.files.listdir(path)):       # what a cut run of before left; an empty folder does not count
        c.sys.files.remove_user(path / name)
    with c.sys.files.beside(path) as new, tarfile.open(c.sys.files.p(archive)) as tar:
        new.mkdir(parents=True)
        members = [m for m in tar.getmembers() if m.isfile() and NERD_FONT_FILES.search(m.name)]
        for member in members:
            member.name = member.name.rsplit("/", 1)[-1]
        tar.extractall(new, members=members, filter="data")
    c.sys.proc.run(["fc-cache", "-f", str(c.sys.files.p(path))], live=False, check=False)


def font_step() -> Step:
    """The font of the terminals: the signs of its prompt are in it."""
    return Step("shell.font", "Already installed", lambda c: None if font_installed(c) else
                Change("Installed in ~/.local/share/fonts (checksum verified)"), install_font, optional=True,
                failed=f"{NERD_FONT_FAMILY} could not be installed", hint=f"the terminals keep their own; {LATER}")


# --- ~/.bashrc and fastfetch ---
def javas(c: Ctx) -> list[Path]:
    """The folders of the Javas Kinobu put on the computer, the newest one last."""
    parent = Path(JAVA_DIR).parent
    found = [f for f in c.sys.files.glob(parent, "graalvm-jdk-*") if re.fullmatch(r"[a-z-]+[\d.+_]+", f.name) and c.sys.files.is_dir(f)]
    return sorted(found, key=lambda f: [int(n) for n in re.findall(r"\d+", f.name)])


def bashrc_block() -> str:
    """Kinobu's block of ~/.bashrc (files/shell/bashrc.sh)."""
    aliases = "".join(f"alias {k}='{v}'\n" for k, v in SHELL_ALIASES.items())
    return render("shell/bashrc.sh", APP_NAME=NAME, JAVA_DIR=JAVA_DIR, OMB_THEME=OMB_THEME,
                  OMB_PLUGINS=" ".join(OMB_PLUGINS), OMB_COMPLETIONS=" ".join(OMB_COMPLETIONS),
                  OMB_ALIASES=" ".join(OMB_ALIASES), ALIAS_LINES=aliases).rstrip("\n")


def tools_step() -> Step:
    """What ~/.bashrc uses when it is there; an update brings it too."""
    return packages_step("shell.tools", "The terminal's tools are there", lambda c: list(TERMINAL_TOOLS), optional=True,
                         failed="The terminal's tools could not be installed",
                         hint=f"the terminal works the same without them; {AGAIN}")


def bashrc_step() -> Step:
    """The managed block of ~/.bashrc: environment, Oh My Bash, aliases, ff and fastfetch."""

    def path(c: Ctx) -> str:
        """~/.bashrc."""
        return str(c.paths.home / ".bashrc")

    def apply(c: Ctx) -> None:
        """Write the block (a backup is kept); the next terminal shows it."""
        c.sys.files.block(path(c), BEGIN, END, bashrc_block())
        c.ui.report.next_step("Open a new terminal to see the new prompt")

    return Step("shell.bashrc", "Shell profile already up to date",
                lambda c: None if c.sys.files.with_block(path(c), BEGIN, END, bashrc_block())
                == c.sys.files.read_text(path(c)) else Change("Shell profile updated (backup: ~/.bashrc.kinobu.bak)"),
                apply)


def fastfetch_steps(ctx: Ctx):
    """The fastfetch config (a config without the "Managed by" line is the user's and is kept)."""
    yield Heading("System summary (fastfetch)")
    config = ctx.paths.home / ".config/fastfetch/config.jsonc"
    text = ctx.sys.files.read_text(config)
    if text and f"Managed by {NAME}" not in text:
        yield Note("Your own ~/.config/fastfetch/config.jsonc was kept")
        return
    # Read from the active version, so an update changes them for every user at once
    logo = ctx.paths.current / "files/shell/fastfetch-logo.txt"
    taglines = ctx.paths.current / "files/branding/taglines.txt"
    yield unless_out(ctx, "file", config, "The settings of the summary", user_file(
        "shell.fastfetch", str(config), lambda c: render("shell/fastfetch.jsonc", NAME=NAME, VERSION=VERSION, LOGO=logo, TAGLINES=taglines),
        "Already written", done="Written to ~/.config/fastfetch/"))


# --- terminals ---
def keys(_: Ctx) -> list[str]:
    """The GNOME settings this block writes."""
    return [f"{PTYXIS}/{key}" for key in ("restore-session", "use-system-font", "font-name", "profile-uuids",
                                          "default-profile-uuid")]


def ptyxis_steps(ctx: Ctx, full: bool, font: bool = False):
    """Ptyxis: one new window each time and, on first setup, the palette's profile and the Nerd Font, when it is there (font)."""
    yield Heading("Terminal: Ptyxis (font and palette)" if full else "Terminal: one new window each time (Ptyxis)")
    if not ctx.sys.files.is_file(PTYXIS_SCHEMA):
        yield Note("Ptyxis is not installed")
        return
    if not ctx.sys.dconf.available():
        ctx.ui.warn("No desktop session: Ptyxis was not set up (run kinobu install again from the GNOME desktop)")
        return
    wanted, what = {f"{PTYXIS}/restore-session": "false"}, "One new window each time"
    if font:
        what = f"{NERD_FONT_FAMILY} {TERMINAL_FONT_SIZE}, one new window each time"
        wanted[f"{PTYXIS}/use-system-font"] = "false"
        wanted[f"{PTYXIS}/font-name"] = f"'{NERD_FONT_FAMILY} {TERMINAL_FONT_SIZE}'"

    def differs(c: Ctx) -> list[str]:
        """Keys not as wanted, but for the ones that the person changed after Kinobu set them."""
        return [k for k, v in wanted.items() if c.sys.dconf.read(k) != v and not c.sys.dconf.theirs(k, emptied=c.updating)]

    yield Step("shell.ptyxis", what, lambda c: Change(what) if differs(c) else None,
               lambda c: c.sys.dconf.write_all({k: wanted[k] for k in differs(c)}))
    if full:
        # The palette belongs to a profile: Ptyxis creates the default one on first start
        def make_profile(c: Ctx) -> None:
            """A default profile Kinobu's theme engine can colour."""
            uuid = "".join(random.choice("0123456789abcdef") for _ in range(32))
            c.sys.dconf.write_all({f"{PTYXIS}/profile-uuids": f"['{uuid}']", f"{PTYXIS}/default-profile-uuid": f"'{uuid}'"})

        yield Step("shell.ptyxis-profile", "Ptyxis has its default profile",
                   lambda c: None if c.sys.dconf.read(f"{PTYXIS}/default-profile-uuid").strip("'")
                   else Change("Ptyxis's default profile created"), make_profile)


def vscode_step() -> Step:
    """VS Code's terminal uses the Nerd Font (added only when missing; a file with comments is left alone)."""
    key = VSCODE_FONT_KEY

    def path(c: Ctx) -> str:
        """VS Code's user settings."""
        return str(c.paths.home / VSCODE_SETTINGS)

    def check(c: Ctx) -> Change | None:
        """The key missing from plain JSON → a change."""
        data = c.sys.files.read_object(path(c))
        return None if data is None or key in data else Change("Set in settings.json")

    return Step("shell.vscode-font", "Nothing to change", check,
                lambda c: c.sys.files.edit_json(path(c), lambda d: {key: NERD_FONT_FAMILY, **d}))


def jetbrains_steps(ctx: Ctx):
    """JetBrains IDEs' terminal font (options/terminal-font.xml, since 2025.1.1), the folder from the
    IDE's own product-info.json; never before an updated IDE imported its settings."""
    yield Heading("Terminal font: JetBrains-based IDEs")
    found = 0
    for snap in JETBRAINS_IDES:
        info_file = f"/snap/{snap}/current/product-info.json"
        if not ctx.sys.files.is_file(info_file):
            continue
        found += 1
        try:
            info = json.loads(ctx.sys.files.read_text(info_file))
        except json.JSONDecodeError:
            info = {}
        vendor, data_dir = info.get("productVendor", "JetBrains"), info.get("dataDirectoryName", "")
        if not data_dir:
            ctx.ui.warn(f"{snap}: config folder unknown, set its terminal font by hand")
            continue
        base = ctx.paths.home / ".config" / vendor
        prefix = data_dir.rstrip("0123456789.")
        if not ctx.sys.files.is_dir(base / data_dir) and ctx.sys.files.glob(base, f"{prefix}[0-9]*"):
            yield Note(f"{data_dir}: open it once to import your settings, then run kinobu install again")
            continue
        target = base / data_dir / "options/terminal-font.xml"
        yield Step(f"shell.jetbrains.{snap}", f"{data_dir}: terminal font already set",
                   lambda c, t=target, d=data_dir: None if c.sys.files.size(t) else Change(f"{d} terminal font set"),
                   lambda c, t=target: c.sys.files.put_user(t, render("shell/jetbrains-terminal-font.xml",
                                                                      FONT=NERD_FONT_FAMILY)))
    if not found:
        yield Note("No JetBrains-based IDE installed")


# --- the account picture ---
def gdbus(c: Ctx, path: str, method: str, *args: str) -> str:
    """A call to AccountsService (each user may change their own picture, no sudo)."""
    return c.sys.proc.out(["gdbus", "call", "--system", "--dest", ACCOUNTS, "--object-path", path,
                           "--method", method, *args])


def quoted(text: str) -> str:
    """The first '…' value of a gdbus answer."""
    match = re.search(r"'([^']*)'", text)
    return match.group(1) if match else ""


def user_object(c: Ctx) -> str:
    """The AccountsService object of this user, "" when the service did not answer."""
    import getpass
    path = quoted(gdbus(c, "/org/freedesktop/Accounts", f"{ACCOUNTS}.FindUserByName", getpass.getuser()))
    return path if path.startswith("/org/freedesktop/Accounts/") else ""


def picture_step() -> Step:
    """A user with no account picture gets one of GNOME's at random (never replaces one)."""

    def check(c: Ctx) -> Change | None:
        """No picture (or a missing file) and GNOME's pictures there → a change."""
        obj = user_object(c)
        if not obj:
            return None
        icon = quoted(gdbus(c, obj, "org.freedesktop.DBus.Properties.Get", f"{ACCOUNTS}.User", "IconFile"))
        if icon and c.sys.files.is_file(icon) and c.sys.files.p(icon).stat().st_size > 0:
            return None
        faces = [f for f in c.sys.files.glob(ACCOUNT_FACES, "*") if f.suffix in (".jpg", ".png")]
        return Change("One of GNOME's at random (change it in Settings > System > Users)") if faces else None

    def apply(c: Ctx) -> None:
        """Pick one of GNOME's pictures at random."""
        faces = [f for f in c.sys.files.glob(ACCOUNT_FACES, "*") if f.suffix in (".jpg", ".png")]
        c.sys.proc.run(["gdbus", "call", "--system", "--dest", ACCOUNTS, "--object-path", user_object(c),
                        "--method", f"{ACCOUNTS}.User.SetIconFile", str(random.choice(faces))], live=False)

    return Step("shell.picture", "Your account picture is kept", check, apply, optional=True,
                failed="Your account picture could not be set", hint="choose one in Settings > System > Users")


def steps(ctx: Ctx):
    """The block's steps, or its update form."""
    yield Heading("Terminal tools (fzf, zoxide, eza, bat, btop, tldr)")
    yield tools_step()
    if ctx.updating:
        yield Heading("Shell profile (.bashrc)")
        yield unless_out(ctx, "block", ctx.paths.home / ".bashrc", f"{NAME}'s part of ~/.bashrc", bashrc_step())
        if renewed := omb_renewed(ctx):
            yield Heading("Oh My Bash")
            yield renewed
        yield from fastfetch_steps(ctx)
        if NERD_FONT_FAMILY in ctx.sys.dconf.read(f"{PTYXIS}/font-name") and not font_installed(ctx):
            yield Heading(f"Nerd Font ({NERD_FONT_FAMILY})")
            yield unless_out(ctx, "tree", ctx.paths.home / FONT_FOLDER, "The terminal's font", font_step())
        yield from ptyxis_steps(ctx, full=False)
        yield Heading("Dictation typing (ydotool)")
        yield ydotool_retry(ctx)
        return
    yield Heading("Oh My Bash")
    yield omb_step()
    yield Heading(f"Nerd Font ({NERD_FONT_FAMILY})")
    yield font_step()
    yield Heading("Shell profile (.bashrc)")
    yield bashrc_step()
    yield from fastfetch_steps(ctx)
    font = ctx.plan or font_installed(ctx)                   # without it, no terminal is told to use it
    yield from ptyxis_steps(ctx, full=True, font=font)
    if font:
        yield Heading("Terminal font: VS Code")
        there = ctx.sys.apt.installed("code") or ctx.sys.snap_installed("code") or ctx.plan and ctx.is_chosen("vscode")
        yield vscode_step() if there else Note("VS Code is not installed")
        yield from jetbrains_steps(ctx)
    if ctx.user_mode:                                        # the block "services" does it for who installs
        yield Heading("Dictation typing (ydotool)")
        yield ydotool_retry(ctx)
    if ctx.first:                                            # later, one who has none took it out
        yield Heading("Account picture")
        yield picture_step()


BLOCK = Block("shell", "Shell and terminals", "Prompt, terminal font and the Kinobu system summary", steps,
              update_desc="Kinobu's part of the shell, the system summary and the terminal's start (palette and "
                          "fonts are kept)", extra=True)

