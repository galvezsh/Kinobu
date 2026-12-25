"""The blocks of `kinobu remove` and `kinobu remove user`: what Kinobu put on this computer, taken from its list
(system/ledger.py), put back as it was. What is done or must stay leaves the list, so a run that was cut goes on
from there. Kinobu's own files are the last to go."""

from collections.abc import Callable, Iterable
from pathlib import Path

from kinobu import APP_ID, NAME, REPOSITORY, VERSION, catalogue
from kinobu.blocks import desktop
from kinobu.blocks.kinobu import TOOLS
from kinobu.blocks.own import SCROLL_UNIT
from kinobu.blocks.services import UINPUT_RULE
from kinobu.engine.step import REMOVE, Block, Change, Ctx, Step
from kinobu.paths import PYTHON, ROOT
from kinobu.system.dconf import ini_values
from kinobu.system.ledger import SYSTEM, USER, Item
from kinobu.tools.boot_splash import TARGET as SPLASH
from kinobu.ui.term import tilde
from kinobu.undo import ordered, stays, undo

GDM_SETTINGS = "/usr/share/gdm/dconf/95-kinobu-login"
PTYXIS = "/org/gnome/Ptyxis"
HANDY_AUTOSTART = ".config/autostart/Handy.desktop"
ASKED = ("apt", "snap", "tool")                 # what goes only when the person ticked its program


def goes(ctx: Ctx, item: Item) -> bool:
    """True when this thing is part of what the person takes out."""
    if item.kind in ASKED or (item.kind == "tree" and item.program == "java"):
        return item.program in ctx.chosen
    return not item.program or item.program in ctx.chosen


def things(ctx: Ctx, part: str, kinds: Iterable[str], which: Callable[[Item], bool] = lambda item: True) -> list[Item]:
    """The things of a list that go now, in the order to undo them."""
    return ordered(i for i in ctx.sys.ledger.lists[part].values() if i.kind in kinds and goes(ctx, i) and which(i))


def put_back(ctx: Ctx, items: list[Item]) -> None:
    """Undo these, but the ones that must stay: the end of the run says why. They leave the list once GNOME has its settings,
    which it gets all at the end: a run that is cut before does them again."""
    with ctx.sys.dconf.together():
        for item in items:
            if why := stays(ctx, item):
                note_stays(ctx, item, why)
            else:
                undo(ctx, item)
    for item in items:
        ctx.sys.ledger.drop(item)


def note_stays(ctx: Ctx, item: Item, why: str) -> None:
    """A line for the end; the settings are only counted there, their keys are in the log."""
    what = "Ubuntu may install 32-bit programs" if item.kind == "arch" else tilde(Path(item.name), ctx.paths.home)
    text = f"{what}: {why}"
    if item.kind == "setting":
        ctx.ui.report.settings_kept += 1
        ctx.ui.log(f"  stays · {text}")
    elif text not in ctx.ui.report.stays:
        ctx.ui.report.stays.append(text)


def part_step(id: str, title: str, pick: Callable[[Ctx], list[Item]], *, root: bool = False, optional: bool = False,
              failed: str = "", after: Callable[[Ctx], None] | None = None) -> Step:
    """A step that puts back the things pick() finds."""

    def check(ctx: Ctx) -> Change | None:
        """Something of it is still in the list; `plan` also gathers what would stay."""
        items = pick(ctx)
        for item in items if ctx.plan else []:
            if why := stays(ctx, item):
                note_stays(ctx, item, why)
        return Change(title) if items else None

    def apply(ctx: Ctx) -> None:
        """Each one, and what must follow."""
        put_back(ctx, pick(ctx))
        if after:
            after(ctx)

    return Step(id, f"{title}: nothing left", check, apply, root=root, optional=optional, failed=failed)


def tool(ctx: Ctx, name: str, *args: str, root: bool = False, check: bool = True) -> None:
    """Run one of Kinobu's tools from the copy that is running: the commands may be gone already."""
    ctx.sys.proc.run([PYTHON, "-I", "-X", "utf8", str(ROOT / "src/kinobu/run.py"), name, *args], root=root, check=check)


# --- 1: the desktop ---
def desktop_steps(ctx: Ctx):
    """GNOME's settings, the user's services, the browser and npm's folder. The extensions first, so that none answers to
    what goes back; and everything in as few changes as can be (Dconf.together). Before them, what Kinobu's own extension
    reads: GNOME takes its time to turn them off, and starts it again as each of the others goes. With the note of the mode
    that is dressed it would take the settings that go back for its "Dark Style", pressed, and put the theme on again
    (modes.js); with the list of the wallpapers it would write its own over the one that goes back (wallpapers.js)."""
    mode = ctx.paths.state / "look.mode"
    yield Step("remove.mode", "The theme follows GNOME's mode no more", lambda c: Change("The theme follows GNOME's mode no more")
               if c.sys.files.exists(mode) else None, lambda c: c.sys.files.remove_user(mode))
    yield Step("remove.wallpapers", "One wallpaper for every workspace", lambda c: Change("One wallpaper for every workspace again")
               if c.sys.files.exists(c.paths.wallpapers) else None, lambda c: c.sys.files.remove_user(c.paths.wallpapers))
    yield part_step("remove.extensions", "GNOME's list of extensions as it was",
                    lambda c: things(c, USER, ["setting"], lambda i: i.name in desktop.EXTENSION_KEYS))
    yield part_step("remove.settings", "GNOME's settings as they were",
                    lambda c: things(c, USER, ["setting"], lambda i: i.name not in desktop.EXTENSION_KEYS))

    def colours(ctx: Ctx) -> None:
        """Kinobu's palettes out of every profile."""
        with ctx.sys.dconf.together():
            for key in palettes(ctx):
                ctx.sys.dconf.reset(key)
    yield Step("remove.palettes", "The terminal has its own colours",
               lambda c: Change("The terminal has its own colours again") if palettes(c) else None, colours)
    yield part_step("remove.units", f"{NAME}'s services of your session", lambda c: things(c, USER, ["unit"]))
    yield part_step("remove.choices", "Your default browser and npm's folder", lambda c: things(c, USER, ["choice"]),
                    optional=True, failed="Your default browser and npm's folder could not be put back")
    yield Step("remove.scroll", "The touchpad scrolls at Ubuntu's speed",
               lambda c: Change("The touchpad scrolls at Ubuntu's speed (from your next login)")
               if c.sys.files.exists(c.paths.home / SCROLL_UNIT) else None, remove_scroll)


def palettes(ctx: Ctx) -> list[str]:
    """The terminal's profiles that use one of Kinobu's palettes: the ones written, not the ones in its list, which
    is Kinobu's when the terminal had never been opened, and is out by now."""
    written = ini_values(ctx.sys.dconf.dump(f"{PTYXIS}/Profiles/"))
    return [f"{PTYXIS}/Profiles{key}" for key, value in written.items()
            if key.endswith("/palette") and value.startswith(f"'{APP_ID}-")]


def remove_scroll(ctx: Ctx) -> None:
    """The touchpad's scroll speed: the file that loads its library."""
    path = ctx.paths.home / SCROLL_UNIT
    ctx.sys.files.remove_user(path)
    ctx.sys.files.prune_made(path, str(path.parent), user=True)
    ctx.sys.reload_units("user")


# --- 2: the user's files ---
def files_steps(ctx: Ctx):
    """The look's files, the shell, the agents and the rest of what Kinobu wrote in the home folder."""
    bashrc = str(ctx.paths.home / ".bashrc")
    yield Step("remove.look", "The look's files", lambda c: Change("The look's files are out of your folders"),
               lambda c: tool(c, "theme", "remove"), always=True, optional=True,
               failed="The look's files could not be taken out")
    yield part_step("remove.shell", "Your terminal as it was",
                    lambda c: things(c, USER, ["block"], lambda i: i.name == bashrc))
    yield part_step("remove.agents", f"{NAME}'s part in your agents and your editor",
                    lambda c: things(c, USER, ["block", "json"], lambda i: i.name != bashrc))
    yield part_step("remove.files", f"{NAME}'s files in your home folder",
                    lambda c: things(c, USER, ["file", "tree", "link", "extension", "out"]))
    yield part_step("remove.tools", "The tools you ticked", lambda c: things(c, USER, ["tool"]))


# --- 3: the programs ---
def program_steps(ctx: Ctx):
    """The packages, the snaps and Ollama that the person ticked."""
    yield Step("remove.packages", "No package to take out", packages_check, remove_packages, root=True,
               done="The programs you ticked are out")
    yield Step("remove.unused", "What nothing needs any more", lambda c: Change("What nothing needs any more is out"),
               remove_unused, always=True, optional=True, root=True,
               failed="What nothing needs any more could not be taken out")
    yield part_step("remove.arch", "Ubuntu installs no 32-bit programs, as before", lambda c: things(c, SYSTEM, ["arch"]), root=True, optional=True,
                    failed="Ubuntu could not be told to install no more 32-bit programs")
    for item in things(ctx, SYSTEM, ["snap"]):
        yield snap_step(item)
    yield part_step("remove.ollama", "Ollama and its models", lambda c: things(c, SYSTEM, ["tool"]), root=True)


def packages_check(ctx: Ctx) -> Change | None:
    """The packages that go, by their program's name."""
    items = things(ctx, SYSTEM, ["apt"])
    if ctx.plan and items:
        note_packages(ctx, ctx.sys.apt.split([i.name for i in items])[1])
    names = dict.fromkeys(catalogue.program_name(i.program) for i in items)
    return Change(f"Out: {', '.join(names)}") if items else None


def note_packages(ctx: Ctx, stayed: dict[str, str]) -> None:
    """Why some packages stay, for the end."""
    for name, needs in stayed.items():
        line = f"{name}: {needs} needs it"
        if line not in ctx.ui.report.stays:
            ctx.ui.report.stays.append(line)


def remove_unused(ctx: Ctx) -> None:
    """What APT no longer needs, and the keys that the package of a source of Kinobu's left by itself and is out: no package owns
    them, and they count for every source."""
    ctx.sys.apt.autoremove()
    for repo in catalogue.REPOS:
        folder, _, start = repo.strays.rpartition("/")
        if folder and ctx.sys.ledger.find("file", repo.keyring) and not any(map(ctx.sys.apt.there, catalogue.packages_of(repo.software)[1])):
            for name in ctx.sys.files.listdir(folder):
                if name.startswith(start):
                    ctx.sys.files.remove(f"{folder}/{name}")


def remove_packages(ctx: Ctx) -> None:
    """Purge them in one go. Handy is closed first, and so goes the entry it writes to open at login."""
    items = things(ctx, SYSTEM, ["apt"])
    if any(i.name == "handy" for i in items):
        ctx.sys.proc.run(["pkill", "-x", "handy"], check=False, live=False)
        ctx.sys.files.remove_user(ctx.paths.home / HANDY_AUTOSTART)
    note_packages(ctx, ctx.sys.apt.remove([i.name for i in items], purge=True))
    for item in items:
        ctx.sys.ledger.drop(item)


def snap_step(item: Item) -> Step:
    """One snap; snapd keeps a copy of its data for a month."""
    name = item.name

    def apply(ctx: Ctx) -> None:
        """Take it out."""
        if ctx.sys.snap_installed(name):
            ctx.sys.proc.run(["snap", "remove", name], root=True)
        ctx.sys.ledger.drop(item)

    return Step(f"remove.snap.{name}", f"{name} is out",
                lambda c: Change(f"{name} is out") if c.sys.ledger.find("snap", name) else None, apply, root=True,
                optional=True, failed=f"{name} could not be taken out", hint=f"sudo snap remove {name}")


# --- 4: the computer ---
def computer_steps(ctx: Ctx):
    """The login and start-up screens, the services, the groups and the files for every user."""
    files = ctx.sys.files
    yield Step("remove.login", "Ubuntu's login screen",
               lambda c: Change("Ubuntu's login screen is back")
               if files.exists(c.paths.login_dir) or files.exists(GDM_SETTINGS) else None,
               lambda c: tool(c, "login-screen", "--remove", root=True), root=True)
    yield Step("remove.boot", "Ubuntu's start-up screen",
               lambda c: Change("Ubuntu's start-up screen is back") if files.exists(SPLASH) else None,
               remove_boot, root=True, optional=True, failed="The start-up image could not be rebuilt",
               hint="Ubuntu's start-up screen comes back with the next update of its kernel")
    yield part_step("remove.system-units", "Ubuntu's services as they were", lambda c: things(c, SYSTEM, ["unit"]),
                    root=True)
    yield part_step("remove.groups", "The groups as they were", lambda c: things(c, SYSTEM, ["group"]), root=True)
    yield part_step("remove.system-files", f"{NAME}'s files for every user", shared_files, root=True, after=reread)


def remove_boot(ctx: Ctx) -> None:
    """Ubuntu's start-up screen (seen at the next start)."""
    tool(ctx, "boot-splash", "--remove", root=True)
    ctx.ui.report.need_reboot("the start-up screen")


def shared_files(ctx: Ctx) -> list[Item]:
    """The computer's files that go, but for Kinobu's commands, which are the last."""
    return things(ctx, SYSTEM, ["file", "tree", "link", "out"], lambda i: not Path(i.name).is_relative_to(ctx.paths.bin))


def reread(ctx: Ctx) -> None:
    """systemd and udev read their files again."""
    ctx.sys.reload_units()
    if not ctx.sys.files.exists(UINPUT_RULE):
        ctx.sys.proc.run(["udevadm", "control", "--reload-rules"], root=True, live=False, check=False)


# --- 5: Kinobu itself ---
def own_steps(ctx: Ctx):
    """The user's folders, and then Kinobu. Nothing can be imported after the last step."""
    taken = [i.name for i in ctx.sys.ledger.items("gone")]
    yield Step("remove.own-user", f"{NAME}'s folders in your home",
               lambda c: Change(f"{NAME}'s folders in your home are out") if leftovers(c) or unmarked(c) else None,
               remove_own_user)
    report = ctx.ui.report
    report.next_step(f"Log out and in: GNOME lets go of {NAME}'s extension then")
    if ctx.mode != REMOVE:
        return
    if taken:
        report.next_step(f"To have back what {NAME} took out of Ubuntu: sudo apt install --no-install-recommends "
                         + " ".join(taken))
    report.next_step(f"If you want {NAME} again: https://github.com/{REPOSITORY}")
    yield Step("remove.own-system", f"{NAME} itself",
               lambda c: Change(f"{NAME} is out of this computer") if own_system(c) else None, remove_own_system,
               root=True)


def unmarked(ctx: Ctx) -> bool:
    """True when the mark of `kinobu remove user` is missing."""
    return ctx.mode != REMOVE and not ctx.sys.files.is_file(ctx.paths.removed)


def leftovers(ctx: Ctx) -> list[Path]:
    """What goes of the user's Kinobu folders: all but what they made and keep, the logs, the copies of the
    settings and the mark."""
    files, paths = ctx.sys.files, ctx.paths
    # The last two are what `paths.runtime` makes where there is no folder of the session
    out = [folder for name in (APP_ID, f"{APP_ID}-notify", f"{APP_ID}-willow") if files.exists(folder := paths.home / ".cache" / name)]
    kept = [Path(k) for k in ctx.kept] + ([paths.removed] if ctx.mode != REMOVE else [])

    def clear(folder: Path) -> None:
        """This folder whole, or only what is not kept in it."""
        if not any(k.is_relative_to(folder) for k in kept):
            out.append(folder)
            return
        for name in files.listdir(folder) if folder not in kept else []:
            clear(folder / name)

    for folder in (paths.config, paths.user_data):
        if files.exists(folder):
            clear(folder)
    out += [paths.state / name for name in files.listdir(paths.state)
            if not name.endswith(".log") and not (name.endswith(".ini") and name.startswith(("removed-", "old-dconf-")))]
    return out


def remove_own_user(ctx: Ctx) -> None:
    """Those go; the old copies of the settings get another name, so that a later install makes a first copy
    of its own."""
    ctx.sys.ledger.forget(USER)
    for path in leftovers(ctx):
        if path.parent == ctx.paths.state and path.match("dconf-*.ini"):
            ctx.sys.files.p(path).rename(ctx.sys.files.p(path.with_name(f"old-{path.name}")))
        else:
            ctx.sys.files.remove_user(path)
    if ctx.mode != REMOVE:
        ctx.sys.files.put_user(ctx.paths.removed, VERSION + "\n")


def own_system(ctx: Ctx) -> list[str]:
    """What is left of Kinobu for every user: its library, its commands (this version's, and any other that is in
    the list) and its folder, which it runs from and is the last."""
    paths = ctx.paths
    commands = {paths.command(name) for name in TOOLS} | {
        path for path in (Path(i.name) for i in ctx.sys.ledger.lists[SYSTEM].values() if i.kind == "file") if path.parent == paths.bin}
    return [str(p) for p in (paths.prefix / "lib" / APP_ID, *sorted(commands), paths.system_dir) if ctx.sys.files.exists(p)]


def remove_own_system(ctx: Ctx) -> None:
    """All of it, and the list before its folder."""
    paths = own_system(ctx)
    ctx.sys.ledger.forget(SYSTEM)
    for path in paths:
        ctx.sys.files.remove(path)


BLOCKS = (
    Block("remove-desktop", "Your desktop", "GNOME's settings and your services go back to how they were", desktop_steps),
    Block("remove-files", "Your files", f"{NAME}'s part leaves your home folder; yours stays", files_steps),
    Block("remove-programs", "Programs", "The ones you ticked, with their vendor's source", program_steps),
    Block("remove-computer", "The computer", "Ubuntu's login screen, start-up screen, services and groups", computer_steps),
    Block("remove-own", f"{NAME} itself", "The last thing to go", own_steps),
)
USER_BLOCKS = tuple(b for b in BLOCKS if b.name in ("remove-desktop", "remove-files", "remove-own"))
