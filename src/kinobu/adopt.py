"""The list of what Kinobu installed (system/ledger.py) kept true: rebuilt from the computer when it is
missing (somebody deleted it) or cannot be read, and without what is no longer there."""

import functools
import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from kinobu import APP_ID, NAME, VERSION, catalogue, ollama
from kinobu.blocks import ai, apt, branding, context, desktop, gaming, look, own, services, shell, shortcuts
from kinobu.blocks import kinobu as kinobu_block
from kinobu.blocks.apps import door_files, repo_source
from kinobu.blocks.common import render
from kinobu.engine.step import Ctx
from kinobu.errors import KinobuError
from kinobu.look.base import SETTINGS_KEYS
from kinobu.look.wallpapers import EACH, ORIGINAL
from kinobu.selfupdate import as_tuple
from kinobu.system.dconf import SHARED, from_gvariant, ini_values
from kinobu.system.ledger import OUT, SYSTEM, Item, once

Adder = Callable[..., None]
ENDS = (shortcuts.WELCOME, own.SCROLL_UNIT)      # in the home folder: Kinobu's own windows delete them, Sprout its first time and Grove at GNOME's speed


def open_list(ctx: Ctx, writing: bool) -> set[str]:
    """Read both lists, rebuild the missing ones of what Kinobu had already set up (the parts rebuilt are returned),
    complete the ones that a run cut halfway was writing, and take off what is gone. A fresh computer starts with empty
    ones; one whose list cannot be read is not fresh, though its first install was cut before it set a version down."""
    ledger = ctx.sys.ledger
    missing = ledger.open(ctx.paths, VERSION, writing)
    rebuilt = {part for part in missing if part in ledger.broken or ctx.sys.files.is_file(version_file(ctx, part))}
    for part in sorted(rebuilt):
        ledger.lists[part].update(found(ctx, part))
    for part, run in ledger.cut.items():
        complete(ledger.lists[part], found(ctx, part, run))
    seen_again(ctx)
    drivers = [item.name for item in ledger.items("apt") if gaming.of_the_driver(item.name)]
    ledger.prune(gone(ctx), [*(str(ctx.paths.home / one) for one in ENDS), *drivers])
    ledger.save()
    return rebuilt


def seen_again(ctx: Ctx) -> None:
    """After a `kinobu rollback` to 0.8.0, which does not see the packages of 32 bits and took them for taken out: what a newer Kinobu than
    the one that was here put, and is there, was never out. It goes when `ROLLBACK_FROM` is 0.8.1."""
    ledger, there = ctx.sys.ledger, gone(ctx)                          # of something taken out, "gone" is that it is there
    last = as_tuple(ctx.sys.files.read_text(ctx.paths.system_version).strip())
    for out in ledger.items(OUT):
        item = out.before()
        if item.kind == "apt" and as_tuple(out.version) > last and there(out):
            ledger.drop(out)
            ledger.lists[SYSTEM][(item.kind, item.name)] = item


def complete(there: dict[tuple[str, str], Item], more: dict[tuple[str, str], Item]) -> None:
    """Add what a list does not have. What it has is truer than what can be seen now, but for what a run that was cut put
    in a list shared with the user."""
    for key, item in more.items():
        old = there.setdefault(key, item)
        for name in ("added", "taken") if old is not item else ():
            if name in old.data and name in item.data:
                old.data[name] = once([*old.data[name], *item.data[name]])


def version_file(ctx: Ctx, part: str) -> Path:
    """The file that says which Kinobu set a part up."""
    return ctx.paths.system_version if part == SYSTEM else ctx.paths.user_version


# --- what is no longer there ---
def gone(ctx: Ctx) -> Callable[[Item], bool]:
    """A check for Ledger.prune: True for what is no longer on the computer. What cannot be known now (snapd that is starting
    again, a session without systemd) stays in the list."""
    files, sys = ctx.sys.files, ctx.sys
    groups = sys.members()

    @functools.cache
    def known(ask: Callable[[], set[str]]) -> set[str] | None:
        """What a program says that there is, asked once; None when it cannot say it."""
        try:
            return ask()
        except KinobuError:
            return None

    def without(ask: Callable[[], set[str]], name: str) -> bool:
        """True when it says what there is, and this is not there."""
        there = known(ask)
        return there is not None and name not in there

    def sure(item: Item) -> bool:
        """True when it is known to be gone."""
        try:
            return check(item)
        except KinobuError:
            return False

    def check(item: Item) -> bool:
        """By its kind; a kind this version does not know is never gone. Nor is what left behind, empty, the folder that was
        made for it, after a removal that was cut: it has still to take it out."""
        name, data, ledger = item.name, item.data, sys.ledger
        if item.kind == OUT:
            return not check(item.before())                  # it is there again
        if ledger.part(item) in ledger.cut and any(not files.listdir(folder) for folder in files.made_for(name, data.get("made", ""))[:1]):
            return False
        match item.kind:
            case "file" | "tree" | "json":
                return not files.exists(name)
            case "link":
                return files.read_link(name) != data.get("target")
            case "block":
                return data.get("begin", "") not in files.read_text(name)
            case "apt" | "driver":
                return without(sys.apt.all_there, name)
            case "gone":
                return name in (known(sys.apt.all_there) or ())
            case "snap":
                return without(sys.all_snaps, name)
            case "tool":
                return not ai.has(ctx, name)
            case "extension":
                return not files.exists(desktop.extension_folder(ctx, name))
            case "unit":
                scope, _, unit = name.partition(":")
                return sys.unit_state(unit, scope) != data.get("now")
            case "group":
                return name not in groups
            case "arch":
                return without(sys.apt.architectures, name)
            case "choice":
                now = sys.choice(name)
                return now != data.get("now") and bool(now or name != "browser")       # there is always one
        return False

    return sure


# --- rebuilding it ---
def found(ctx: Ctx, part: str, cut: str = "") -> dict[tuple[str, str], Item]:
    """What there is of Kinobu's on the computer. What is Kinobu's by its name or its content is sure; a program may have
    been there before, so it is not. After a run that was cut (its name): only what it may have done without writing it
    down, which is never a program, and the settings against the copy of them that it made as it started."""
    version = ctx.sys.files.read_text(version_file(ctx, part)).strip() or VERSION
    out: dict[tuple[str, str], Item] = {}

    def add(kind: str, name: object, sure: bool = True, program: str = "", **data) -> None:
        """One more thing found, with the version that was installed and no date."""
        if kind in ("file", "tree", "link"):
            data = {"there": False, "made": "", **data}
        out[(kind, str(name))] = Item(kind, str(name), version, "", sure, program, data)

    if part == SYSTEM:
        system_files(ctx, add)
        system_units(ctx, add)
        if not cut:
            system_programs(ctx, add)
    else:
        user_files(ctx, add)
        user_json(ctx, add)
        user_choices(ctx, add)
        user_settings(ctx, add, cut)
        if not cut:
            user_programs(ctx, add)
    return out


def add_file(ctx: Ctx, add: Adder, path: object, content: str | bytes | None = None, program: str = "") -> None:
    """A file that is there, and whose content is Kinobu's when it is given."""
    raw = ctx.sys.files.read_bytes(str(path))
    wanted = content.encode() if isinstance(content, str) else content
    if raw is not None and (wanted is None or raw == wanted):
        add("file", path, program=program, sha256=hashlib.sha256(raw).hexdigest())


def system_files(ctx: Ctx, add: Adder) -> None:
    """Kinobu's files and folders for every user, the vendors' sources and Java."""
    paths, files = ctx.paths, ctx.sys.files
    for command in kinobu_block.TOOLS:
        add_file(ctx, add, paths.command(command))
    for path in (paths.autostart / "kinobu-user.desktop", paths.autostart / f"{APP_ID}-login-sound.desktop",
                 *own.launchers(ctx, own.APPS),           # by name: one of a newer Kinobu goes in a rollback
                 *(paths.icons / theme / look.SHOW_APPS for theme in look.SHOW_APPS_THEMES),
                 *(paths.system_units / unit for unit in branding.UNITS), paths.user_units / branding.SOUND_UNIT):
        add_file(ctx, add, path)
    add_file(ctx, add, apt.V3_FILE, apt.V3_TEXT)
    add_file(ctx, add, services.UINPUT_RULE, services.RULE, "handy")
    for path, text in door_files(ctx).items():
        add_file(ctx, add, path, text, "virtmanager")
    if files.is_dir(own.extension_dir(ctx)):
        add("tree", own.extension_dir(ctx))
    for pack, _url, _sha, folders in look.PACKS:
        if files.exists(look.pack_mark(ctx, pack)):
            add_file(ctx, add, look.pack_mark(ctx, pack))
            for folder in look.pack_folders(ctx, folders):
                if files.is_dir(folder):
                    add("tree", folder)
    for name in gaming.SHOWN_AS:
        if text := gaming.hidden(ctx, name):
            add_file(ctx, add, paths.applications / name, text, "steam")
            add("apt", gaming.TERMINAL, sure=False, program="steam")
    for repo in catalogue.REPOS:
        source, text = repo_source(ctx, repo)
        if files.read_text(source) == text:
            add_file(ctx, add, source, program=repo.software)
            add_file(ctx, add, repo.keyring, program=repo.software)
    for folder in shell.javas(ctx):
        add("tree", folder, program="java")


def system_units(ctx: Ctx, add: Adder) -> None:
    """The services Kinobu turned on, and OpenVPN's, which it turned off."""
    for scope, unit in (*(("system", u) for u in branding.UNITS), ("global", branding.SOUND_UNIT)):
        if ctx.sys.unit_state(unit, scope) == "enabled":
            add("unit", f"{scope}:{unit}", was="disabled", now="enabled")
    if ctx.sys.unit_state("openvpn.service") == "disabled":
        add("unit", "system:openvpn.service", was="enabled", now="disabled")


def system_programs(ctx: Ctx, add: Adder) -> None:
    """The packages and snaps Kinobu installs that someone asked for: they may be older than Kinobu."""
    asked = ctx.sys.apt.all_there() & ctx.sys.apt.manual()
    snaps = ctx.sys.all_snaps()
    for program in (*(p.id for p in catalogue.PROGRAMS), *(s.id for s in catalogue.software())):
        kind, names = catalogue.packages_of(program)
        for name in names:
            if name in (asked if kind == "apt" else snaps):
                add(kind, name, sure=False, program=program)
    if catalogue.STEAM in asked:
        for arch in ctx.sys.apt.architectures():
            add("arch", arch, sure=False, program="steam")
        for name in set(gaming.halves(ctx)) & asked:
            add("apt", name, sure=False, program="steam")
    if ctx.sys.files.exists(ollama.PROGRAM):
        add("tool", "ollama", sure=False, program="ollama")
        add_file(ctx, add, ollama.UNIT, ollama.UNIT_TEXT, "ollama")              # not the one that its own installer writes
        if ctx.sys.files.read_text(ollama.UNIT) == ollama.UNIT_TEXT and ctx.sys.unit_state(ollama.SERVICE) == "enabled":
            add("unit", f"system:{ollama.SERVICE}", program="ollama", was="", now="enabled")


def user_files(ctx: Ctx, add: Adder) -> None:
    """Kinobu's files, links and blocks in the user's folder."""
    home, files = ctx.paths.home, ctx.sys.files
    add_file(ctx, add, home / f".config/autostart/{APP_ID}-welcome.desktop")
    add_file(ctx, add, home / ".local/share/desktop-directories/Kinobu-Settings.directory")
    add_file(ctx, add, home / services.RETRY_FILE, program="handy")
    add_file(ctx, add, home / own.SCROLL_UNIT)
    geary = files.read_bytes(desktop.GEARY_ENTRY)
    if geary is not None:
        add_file(ctx, add, home / ".config/autostart/geary-autostart.desktop", geary, "geary")
    font = render("shell/jetbrains-terminal-font.xml", FONT=shell.NERD_FONT_FAMILY)
    for path in files.glob(home / ".config", "*/*/options/terminal-font.xml"):
        add_file(ctx, add, path, font)
    if f"Managed by {NAME}" in files.read_text(home / ".config/fastfetch/config.jsonc"):
        add_file(ctx, add, home / ".config/fastfetch/config.jsonc")
    for folder, note, subagent, _settings in context.AGENTS.values():
        for skill in context.SKILLS:
            target = str(ctx.paths.skills / skill)
            if files.read_link(home / folder / skill) == target:
                add("link", home / folder / skill, target=target)
        if f"Managed by {NAME}" in files.read_text(home / subagent):
            add_file(ctx, add, home / subagent)
        add_block(ctx, add, home / note, context.BEGIN, context.END)
    add_block(ctx, add, home / ".bashrc", shell.BEGIN, shell.END)


def add_block(ctx: Ctx, add: Adder, path: Path, begin: str, end: str) -> None:
    """A file with Kinobu's marked block; one with nothing else goes with it."""
    if begin in ctx.sys.files.read_text(path):
        add("block", path, begin=begin, end=end, created=True)


def user_json(ctx: Ctx, add: Adder) -> None:
    """Kinobu's keys in the agents' settings and in VS Code's."""
    for _folder, _note, _subagent, settings in context.AGENTS.values():
        data = read_json(ctx, ctx.paths.home / settings)
        keys: dict[str, dict] = {}
        for event, groups in (data.get("hooks") or {}).items():
            ours = [g for g in groups if isinstance(g, dict) and any(context.is_ours(h) for h in g.get("hooks", []))]
            if ours:
                keys[f"hooks.{event}"] = {"added": ours, "taken": []}
        for key, value in (("verbose", False), ("outputStyle", "Concise")):
            if keys and data.get(key) == value:                 # they come with the hooks: alone, they are the person's
                keys[key] = {"was": None, "now": value}
        if keys:
            add("json", ctx.paths.home / settings, created=True, keys=keys)
    key, path = shell.VSCODE_FONT_KEY, ctx.paths.home / shell.VSCODE_SETTINGS
    if read_json(ctx, path).get(key) == shell.NERD_FONT_FAMILY:
        add("json", path, created=True, keys={key: {"was": None, "now": shell.NERD_FONT_FAMILY}})


def read_json(ctx: Ctx, path: Path) -> dict:
    """A JSON object from a file, {} when it is not one."""
    try:
        data = json.loads(ctx.sys.files.read_text(path) or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def user_programs(ctx: Ctx, add: Adder) -> None:
    """The tools and extensions that may have been there before, Oh My Bash and the terminal's font."""
    for tool in (*catalogue.AGENT_TOOLS, "uv"):
        if ai.has(ctx, tool):
            add("tool", tool, sure=False, program=tool)
    for uuid in (*desktop.EGO_EXTENSIONS, ORIGINAL):                # that one, by an older Kinobu: own.py takes it out
        if ctx.sys.files.is_dir(desktop.extension_folder(ctx, uuid)):
            add("extension", uuid, sure=False, program="extensions")
    for folder in (ctx.paths.home / ".oh-my-bash", ctx.paths.home / shell.FONT_FOLDER):
        if ctx.sys.files.is_dir(folder):
            add("tree", folder)


def user_choices(ctx: Ctx, add: Adder) -> None:
    """Handy's typing, the default browser and npm's folder."""
    if ctx.sys.unit_state("ydotool.service", "user") == "enabled":
        add("unit", "user:ydotool.service", program="handy", was="disabled", now="enabled")
    browser = ctx.sys.choice("browser")
    for software, launcher in catalogue.BROWSERS:
        if browser == launcher:
            add("choice", "browser", program=software, was="firefox_firefox.desktop", now=browser)
    if ctx.sys.choice("npm-prefix") == str(ctx.paths.home / ".local"):
        add("choice", "npm-prefix", program="devbase", was="", now=str(ctx.paths.home / ".local"))


def settings_before(ctx: Ctx, run: str = "") -> dict[str, str] | None:
    """GNOME's settings as they were before Kinobu (its first copy of them, which is never deleted) or before a run;
    None without that copy."""
    copies = ctx.sys.files.glob(ctx.paths.state, f"dconf-{run or '*'}.ini")
    return ini_values(ctx.sys.files.read_text(copies[0])) if copies else None


def kinobus(key: str, item: str) -> bool:
    """True for an item Kinobu puts in (or takes out of) a list it shares with the user."""
    if key.endswith("-extensions"):
        return item in (*desktop.SYSTEM_EXTENSIONS, *desktop.EGO_EXTENSIONS, *desktop.OFF_EXTENSIONS, own.OWN_EXTENSION,
                        own.USER_THEMES, ORIGINAL)
    if key.endswith("/custom-keybindings"):
        return f"/{APP_ID}-" in item
    return item in [folder[0] for folder in desktop.APP_FOLDERS]


def user_settings(ctx: Ctx, add: Adder, cut: str) -> None:
    """The GNOME settings Kinobu writes that are not as they were before it, or before the run that was cut."""
    before, read = settings_before(ctx, cut), ctx.sys.dconf.read
    if before is None:
        if cut:
            return
        before = {}
    for key in [key for block in (desktop, shell, own, shortcuts) for key in block.keys(ctx)]:
        was, now = before.get(key, ""), read(key)
        if key in SHARED:
            old, new = from_gvariant(was), from_gvariant(now)
            added = [i for i in new if i not in old and kinobus(key, i)]
            taken = [i for i in old if i not in new and kinobus(key, i)] if key == own.DISABLED else []
            if added or taken:
                add("setting", key, unset=not was, added=added, taken=taken)
        elif was != now:
            program = "geary" if key == desktop.GEARY_KEY else ""
            add("setting", key, program=program, was=was or None, now=now or None)
    for key in (*SETTINGS_KEYS, EACH):
        if before.get(key, "") != read(key):
            add("setting", key, look=True, was=before.get(key) or None)
