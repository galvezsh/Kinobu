"""The questions of `kinobu remove`: which programs go, what goes and what stays, who else uses Kinobu here."""

import textwrap
from pathlib import Path

from kinobu import APP_ID, NAME, catalogue
from kinobu.blocks.remove import ASKED, leftovers
from kinobu.engine.step import REMOVE, Ctx
from kinobu.errors import E_NOT_INSTALLED, KinobuError
from kinobu.face import PACKAGE as FACE
from kinobu.paths import PYTHON, ROOT
from kinobu.system.ledger import Item as Thing
from kinobu.ui import checklist as cl
from kinobu.ui.term import Ui, plural

OWN = "own"
TITLE = f"What goes with {NAME}"
TEXT = "Tick what you want to take out. What is not ticked stays, and Ubuntu keeps it up to date."
DESC = {"claude": "your conversations and your account stay", "ollama": "with its models",
        "uv": "with the Pythons and the tools that you installed with it"}
OWN_KINDS = (("/themes/", "theme"), ("/wallpapers/", "picture"), ("/sounds/", "sound"))


def own_files(ctx: Ctx) -> tuple[str, ...]:
    """The person's own themes, wallpapers and sounds inside Kinobu's folders. When it cannot be known which ones are theirs, all
    that there are: they would go without a word."""
    said = ctx.sys.proc.run([PYTHON, "-I", "-X", "utf8", str(ROOT / "src/kinobu/run.py"), "theme", OWN], capture=True, live=False, check=False)
    if said.ok:
        return tuple(line for line in said.out.split("\n") if line.startswith("/"))
    folders = (ctx.paths.config / "themes", ctx.paths.user_data / "wallpapers", ctx.paths.user_data / "sounds")
    return tuple(str(folder / name) for folder in folders for name in ctx.sys.files.listdir(folder))


def make_room(ctx: Ctx) -> None:
    """First of all, what goes in any case and weighs: Willow's voices and what was downloaded. A removal is what somebody
    with a full disk would run, and a full one does not take the settings either."""
    for folder in (ctx.paths.home / ".cache" / APP_ID, ctx.paths.user_data / "voice"):
        ctx.sys.files.remove_user(folder)


def check_there(ctx: Ctx) -> None:
    """Stop when there is nothing of Kinobu's to take out (what a removal leaves does not count)."""
    if not leftovers(ctx) and not (ctx.mode == REMOVE and ctx.sys.files.exists(ctx.paths.system_dir)):
        raise KinobuError(E_NOT_INSTALLED, f"{NAME} is not on this computer: there is nothing to take out"
                          if ctx.mode == REMOVE else f"Your user does not have {NAME}: there is nothing to take out")


def programs(ctx: Ctx) -> dict[str, list[Thing]]:
    """The programs this mode can take out, in the order of the menus, with their things."""
    found: dict[str, list[Thing]] = {}
    lists = ctx.sys.ledger.lists
    for thing in [*(lists["system"].values() if ctx.mode == REMOVE else ()), *lists["user"].values()]:
        if thing.program and (thing.kind in (*ASKED, "extension") or (thing.kind == "tree" and thing.program == "java")):
            found.setdefault(thing.program, []).append(thing)
    order = [s.id for s in catalogue.software()] + [p.id for p in catalogue.PROGRAMS]
    return dict(sorted(found.items(), key=lambda pair: order.index(pair[0]) if pair[0] in order else len(order)))


def items(ctx: Ctx) -> list[cl.Item]:
    """The lines of the question: what the person may be using is not ticked, what only Kinobu uses is."""
    groups: dict[str, list[cl.Item]] = {"Programs": [], f"Only {NAME} uses these": [],
                                        f"They may be older than {NAME}": [], "Yours": []}
    names = list(groups)
    for program, things in programs(ctx).items():
        group = 2 if not all(t.sure for t in things) else 1 if catalogue.only_kinobu(program) else 0
        groups[names[group]].append(cl.Item(program, catalogue.program_name(program),
                                            DESC.get(program, catalogue.program_desc(program)), group == 1))
    if ctx.kept:
        counts = [(sum(kind in path for path in ctx.kept), word) for kind, word in OWN_KINDS]
        groups["Yours"].append(cl.Item(OWN, "Your own themes, wallpapers and sounds",
                                       ", ".join(plural(n, word) for n, word in counts if n)))
    return [line for title, lines in groups.items() if lines for line in (cl.Item("-", title), *lines)]


def by_default(ctx: Ctx) -> set[str]:
    """What is ticked when nobody answers (`kinobu plan remove`)."""
    return {item.id for item in items(ctx) if item.on and not item.heading}


def choose(ui: Ui, ctx: Ctx, checklist=cl.checklist) -> set[str] | None:
    """Ask which programs go; None when the person quits."""
    lines = items(ctx)
    if not lines:
        return set()
    result, ticked = checklist(ui, TITLE, TEXT, "", lines)
    return None if result == cl.QUIT else set(ticked)


def others(ctx: Ctx) -> list[str]:
    """The other people of this computer who have Kinobu (it needs the password)."""
    names = []
    for line in ctx.sys.proc.out(["getent", "passwd"]).splitlines():
        field = line.split(":")
        if len(field) < 7 or not field[2].isdigit() or not 1000 <= int(field[2]) <= 59999 or Path(field[5]) == ctx.paths.home:
            continue
        found = ctx.sys.proc.run(["test", "-f", f"{field[5]}/.config/kinobu/version"], root=True, check=False, live=False)
        if found.code == 0:
            names.append(field[0])
    return names


def show(ui: Ui, ctx: Ctx, other_users: list[str]) -> None:
    """The last screen before anything changes: what goes and what stays."""
    whole = ctx.mode == REMOVE
    named = {program: catalogue.program_name(program) for program in programs(ctx)}
    going = [name for program, name in named.items() if program in ctx.chosen]
    staying = [name for program, name in named.items() if program not in ctx.chosen]
    drivers = [i.name for i in ctx.sys.ledger.items("driver")]
    goes = [f"{NAME} and its apps" if whole else f"{NAME}'s part of your user",
            f"Its look, shortcuts and settings: GNOME goes back to how it was before {NAME}",
            "Its login screen, start-up screen and sounds" if whole else "",
            "Its part in Claude Code and in the terminal",
            "What you asked Willow to remember" if ctx.sys.files.exists(ctx.paths.config / "willow-memory.md") else "",
            f"Programs: {', '.join(going)}" if going else ""]
    stays = ["Your documents and projects: none of them is touched",
             f"Programs: {', '.join(staying)}, with their updates" if staying else "",
             f"What you changed yourself in Settings after {NAME}",
             f"The drivers: {', '.join(drivers)}" if whole and drivers else "",
             "Each program's own data",
             "Your face, if you added it: delete it in Grove before, or it goes on unlocking your screen"
             if not whole and ctx.sys.apt.installed(FACE) else "",
             "Your own themes, wallpapers and sounds, in ~/.config/kinobu and ~/.local/share/kinobu"
             if ctx.kept and OWN not in ctx.chosen else "",
             "The logs and a copy of your settings as they are now, in ~/.local/state/kinobu"]
    for title, lines in (("This goes", goes), ("This stays", stays)):
        ui.section(title)
        for line in filter(None, lines):
            ui.write("\n".join(textwrap.wrap(line, max(40, ui.columns() - 6), initial_indent="    · ",
                                             subsequent_indent="      ")))
    ui.write()
    if other_users:
        who = " and ".join(other_users) + (" also use" if len(other_users) > 1 else " also uses")
        ui.write(f"  {ui.c.warn}! {who} {NAME} here.{ui.c.reset} Their desktop keeps the settings but loses what they "
                 'point to. Better: each of them runs "kinobu remove user" first.')
        ui.write("    (Afterwards they can still do it, with ./kinobu remove user in the downloaded folder.)")
        ui.write()
    ui.note("Save your work and close your apps first: an open one may close when its icons change.")
    ui.note("Log out and in when it ends.")
    ui.write()
