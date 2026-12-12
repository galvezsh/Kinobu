"""The software menus: one checklist per menu (B goes back); the result is the chosen ids."""

from kinobu import catalogue
from kinobu.catalogue import MENU_TEXT, MENU_TITLE, MENUS, Section, Software
from kinobu.engine.step import Ctx
from kinobu.ui import checklist as cl
from kinobu.ui.term import Ui


def offered(ctx: Ctx, entry: Software) -> bool:
    """True when a software can be chosen in this run: its block runs and, in a user run (no
    password), it installs in the user's own folder, which only the coding agents do."""
    if not ctx.planned(catalogue.block_of(entry.id)):
        return False
    if entry.id == "face" and ctx.sys.apt.installed("howdy"):        # the person's own: not touched
        return False
    return not ctx.user_mode or entry.id in catalogue.AGENT_TOOLS


def menus_offered(ctx: Ctx) -> list[str]:
    """The menus with something to offer in this run."""
    return [m for m in MENUS if any(e.menu == m and offered(ctx, e) for e in catalogue.software())]


def preselected(ctx: Ctx) -> set[str]:
    """The preselected software that this run offers (also what is taken without a terminal)."""
    return {e.id for e in catalogue.software() if offered(ctx, e) and (e.on or (e.id == "face" and ctx.sys.infrared()))}


def description(ctx: Ctx, entry: Software) -> str:
    """What a software is for; face unlock without its camera says so."""
    if entry.id == "face" and not ctx.sys.infrared():
        return "needs an infrared camera, like Windows Hello's: none found"
    return entry.desc


def items(ctx: Ctx, menu: str, picked: set[str]) -> list[cl.Item]:
    """The lines of one menu, with their section headings, ticked as in picked."""
    out: list[cl.Item] = []
    heading = ""
    for entry in catalogue.CATALOGUE:
        if entry.menu != menu:
            continue
        if isinstance(entry, Section):
            heading = entry.title
            continue
        if not offered(ctx, entry):
            continue
        if heading:
            out.append(cl.Item("-", heading))
            heading = ""
        out.append(cl.Item(entry.id, entry.name, description(ctx, entry), entry.id in picked))
    return out


def choose_software(ui: Ui, ctx: Ctx, checklist=cl.checklist, has_tty=None) -> set[str] | None:
    """Ask what to install, one menu after another; None when the user quits."""
    from kinobu.cli import has_tty as tty_check

    picked = preselected(ctx)
    menus = menus_offered(ctx)
    i = 0
    while (has_tty or tty_check)() and i < len(menus):
        menu = menus[i]
        lines = items(ctx, menu, picked)
        result, ticked = checklist(ui, MENU_TITLE[menu], MENU_TEXT[menu], f"{i + 1}/{len(menus)}", lines)
        if result == cl.QUIT:
            return None
        picked -= {line.id for line in lines if not line.heading}
        picked |= set(ticked)
        i = i - 1 if result == cl.BACK else i + 1
    return {e.id for e in catalogue.software() if e.id in picked and offered(ctx, e)}


def software_summary(ui: Ui, ctx: Ctx) -> None:
    """Print what was chosen, one line per menu."""
    menus = menus_offered(ctx)
    if not menus:
        return
    ui.section("Your software")
    for menu in menus:
        names = [e.name for e in catalogue.software() if e.menu == menu and e.id in ctx.chosen]
        ui.fact(MENU_TITLE[menu], ", ".join(names) or "nothing selected")
    ui.write()
