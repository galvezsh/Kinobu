"""`kinobu list`: what Kinobu has put on this computer, in plain words. It only reads."""

from collections.abc import Iterable
from datetime import date

from kinobu import APP_ID, NAME, VERSION, catalogue
from kinobu.adopt import open_list
from kinobu.engine.step import Ctx
from kinobu.system.ledger import SYSTEM, USER, Item
from kinobu.ui.term import tilde

GROUPS = {"adm": "reads the system logs"}
FILES = ("file", "tree", "link", "block", "json")
OUTS = {**dict.fromkeys(("apt", "snap", "tool", "file", "tree", "link"), "{}"), "block": f"{NAME}'s part of {{}}"}


def show(ctx: Ctx, everything: bool) -> int:
    """Print the list in groups; with everything, each file and each setting too. The exit code."""
    ui, ledger = ctx.ui, ctx.sys.ledger
    rebuilt = open_list(ctx, writing=False)
    if not ledger.items():
        ui.write()
        ui.note(f"{NAME} has not installed anything on this computer.")
        ui.write()
        return 0
    files, paths = ctx.sys.files, ctx.paths
    version = files.read_text(paths.system_version).strip() or files.read_text(paths.user_version).strip() or VERSION
    ui.section(f"What {NAME} {version} has put on this computer")
    if rebuilt:
        ui.note("This list was made from what is on the computer now: the next kinobu update writes it down.")
    programs = by_program(ledger.items("apt", "snap", "tool") + [i for i in ledger.items("tree") if i.program == "java"])
    group(ctx, "Programs", (line for line, sure in programs if sure))
    group(ctx, f"Programs that may be older than {NAME}", (line for line, sure in programs if not sure))
    extensions = [i.name.partition("@")[0] for i in ledger.items("extension")]
    group(ctx, "GNOME extensions", [(", ".join(extensions), "")] if extensions else [])
    group(ctx, "Changed in the system", system_changes(ctx))
    taken = [i.name for i in ledger.items("gone")]
    group(ctx, "Taken out of Ubuntu",
          [("Programs", " ".join(taken)), ("To bring them back", f"sudo apt install {' '.join(taken)}")] if taken else [])
    group(ctx, "Drivers", [(i.name, "") for i in ledger.items("driver")])
    out = {OUTS[i.kind].format(tilde(i.name, paths.home)): None for i in map(Item.before, ledger.items("out")) if i.kind in OUTS}
    group(ctx, "You took it out, and an update leaves it so", [*((text, "") for text in out), ("To have it back", f"{APP_ID} install")] if out else [])
    shared, mine = ([i for i in ledger.lists[part].values() if i.kind in FILES] for part in (SYSTEM, USER))
    settings = ledger.items("setting")
    if not everything:
        group(ctx, f"{NAME}'s own", [(f"{len(shared)} files for every user, {len(mine)} files and {len(settings)} "
                                      "settings of yours", f"{APP_ID} list all shows them")])
    else:
        group(ctx, "Files for every user", [(i.name, "") for i in shared])
        group(ctx, "Your files", [(tilde(i.name, paths.home), "") for i in mine])
        group(ctx, "Your settings", [setting(ctx, i) for i in settings])
    ui.write()
    return 0


def group(ctx: Ctx, title: str, lines: Iterable[tuple[str, str]]) -> None:
    """A heading and its lines (label, detail); nothing when there are none."""
    lines = list(lines)
    if lines:
        ctx.ui.section(title)
        for label, detail in lines:
            ctx.ui.fact(label, detail)


def by_program(items: list[Item]) -> list[tuple[tuple[str, str], bool]]:
    """One line for each program, in the order of the menus, and whether it is sure that Kinobu brought it."""
    order = [p.id for p in catalogue.PROGRAMS] + [s.id for s in catalogue.software()]
    programs: dict[str, list[Item]] = {}
    for item in items:
        programs.setdefault(item.program or item.name, []).append(item)
    lines = []
    for program in sorted(programs, key=lambda p: order.index(p) if p in order else len(order)):
        parts = programs[program]
        details = ["snap"] if any(i.kind == "snap" for i in parts) else []
        if len(parts) > 1:
            details.append(" ".join(i.name for i in parts if i.kind != "tree"))
        details += [spoken_date(min(dates))] if (dates := [i.date for i in parts if i.date]) else []
        lines.append(((catalogue.program_name(program), " · ".join(details)), all(i.sure for i in parts)))
    return lines


def spoken_date(text: str) -> str:
    """"2026-12-12" → "12 Dec 2026"; anything else as it is."""
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return text
    return f"{day.day} {day:%b %Y}"


def system_changes(ctx: Ctx) -> list[tuple[str, str]]:
    """Services (Kinobu's own left out), the default browser, npm's folder, the groups and the programs of 32 bits."""
    ledger, lines = ctx.sys.ledger, []
    for item in ledger.items("unit"):
        unit = item.name.partition(":")[2].removesuffix(".service")
        if not unit.startswith(f"{APP_ID}-"):
            lines.append((unit, "turned on" if item.data.get("now") == "enabled" else "turned off"))
    for item in ledger.items("choice"):
        if item.name == "browser":
            software = next((s for s, launcher in catalogue.BROWSERS if launcher == item.data.get("now")), "")
            lines.append(("Default browser", catalogue.program_name(software) if software else str(item.data.get("now"))))
        else:
            lines.append(("npm", f"global tools in {tilde(str(item.data.get('now')), ctx.paths.home)}"))
    for item in ledger.items("group"):
        name = item.name.rpartition(":")[2]
        lines.append(("Groups", f"{name} ({GROUPS[name]})" if name in GROUPS else name))
    if ledger.items("arch"):
        lines.append(("32-bit programs", "Ubuntu may install them"))
    return lines


def setting(ctx: Ctx, item: Item) -> tuple[str, str]:
    """A setting with what it was and what it is; for a list shared with the user, Kinobu's part."""
    data = item.data
    if "added" in data:
        return item.name, ", ".join([f"+ {i}" for i in data["added"]] + [f"− {i}" for i in data["taken"]])
    now = ctx.sys.dconf.read(item.name) if data.get("look") else data.get("now")
    return item.name, f"{data.get('was') or '(not set)'} → {now or '(not set)'}"
