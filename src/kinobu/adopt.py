"""The list of what Kinobu installed (system/ledger.py) kept true: rebuilt from the computer when it is
missing (a computer that comes from 0.4.0, a deleted file), and without what is no longer there."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from kinobu import APP_ID, NAME, VERSION, catalogue
from kinobu.apps.theme import SETTINGS_KEYS
from kinobu.blocks import ai, apt, branding, context, desktop, look, own, services, shell, shortcuts
from kinobu.blocks import kinobu as kinobu_block
from kinobu.blocks.apps import repo_source
from kinobu.blocks.common import render
from kinobu.engine.step import Ctx
from kinobu.system.dconf import SHARED, from_gvariant, ini_values
from kinobu.system.ledger import SYSTEM, USER, Item

Adder = Callable[..., None]


def open_list(ctx: Ctx, writing: bool) -> set[str]:
    """Read both lists, rebuild the missing ones of what Kinobu had already set up (the parts rebuilt are
    returned) and take off what is gone. A fresh computer starts with empty ones; one whose list cannot be read is not
    fresh, though its first install was cut before it set a version down."""
    missing = ctx.sys.ledger.open(ctx.paths, VERSION, writing)
    rebuilt = {part for part in missing if part in ctx.sys.ledger.broken or ctx.sys.files.is_file(version_file(ctx, part))}
    for part in sorted(rebuilt):
        adopt(ctx, part)
    ctx.sys.ledger.prune(gone(ctx))
    ctx.sys.ledger.save()
    return rebuilt


def version_file(ctx: Ctx, part: str) -> Path:
    """The file that says which Kinobu set a part up."""
    return ctx.paths.system_version if part == SYSTEM else ctx.paths.user_version


# --- what is no longer there ---
def gone(ctx: Ctx) -> Callable[[Item], bool]:
    """A check for Ledger.prune: True for what is no longer on the computer."""
    files, sys = ctx.sys.files, ctx.sys
    packages, snaps = sys.apt.all_installed(), sys.all_snaps() if sys.ledger.items("snap") else set()
    groups = {f"{user}:{line.split(':')[0]}" for line in files.read_text("/etc/group").splitlines()
              if line.count(":") == 3 for user in line.split(":")[3].split(",")}

    def check(item: Item) -> bool:
        """By its kind; a kind this version does not know is never gone."""
        name, data = item.name, item.data
        match item.kind:
            case "file" | "tree" | "json":
                return not files.exists(name)
            case "link":
                return files.read_link(name) != data.get("target")
            case "block":
                return data.get("begin", "") not in files.read_text(name)
            case "apt" | "driver":
                return name not in packages
            case "gone":
                return name in packages
            case "snap":
                return name not in snaps
            case "tool":
                return not ai.has(ctx, name)
            case "extension":
                return not files.exists(desktop.extension_folder(ctx, name))
            case "unit":
                scope, _, unit = name.partition(":")
                return sys.unit_state(unit, scope) != data.get("now")
            case "group":
                return name not in groups
            case "choice":
                return sys.choice(name) != data.get("now")
        return False

    return check


# --- rebuilding it ---
def adopt(ctx: Ctx, part: str) -> None:
    """Rebuild a part of the list from what is on the computer. What is Kinobu's by its name or its content
    is sure; a program may have been there before, so it is not."""
    version = ctx.sys.files.read_text(version_file(ctx, part)).strip()
    ledger = ctx.sys.ledger

    def add(kind: str, name: object, sure: bool = True, program: str = "", **data) -> None:
        """One more thing found, with the version that was installed and no date."""
        if ledger.find(kind, str(name)) is None:
            item = ledger.record(kind, str(name), user=part == USER, program=program, **data)
            if item is not None:
                item.version, item.date, item.sure = version, "", sure

    if part == SYSTEM:
        system_files(ctx, add)
        system_units(ctx, add)
        system_programs(ctx, add)
    else:
        user_files(ctx, add)
        user_json(ctx, add)
        user_programs(ctx, add)
        user_settings(ctx, add)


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
                 *files.glob(paths.applications, "os.kinobu.*.desktop"),
                 *files.glob(paths.icons, "hicolor/scalable/apps/os.kinobu.*.svg"),
                 *(paths.icons / theme / look.SHOW_APPS for theme in look.SHOW_APPS_THEMES),
                 *(paths.system_units / unit for unit in branding.UNITS), paths.user_units / branding.SOUND_UNIT):
        add_file(ctx, add, path)
    add_file(ctx, add, apt.V3_FILE, apt.V3_TEXT)
    add_file(ctx, add, services.UINPUT_RULE, services.RULE, "handy")
    if files.is_dir(own.extension_dir(ctx)):
        add("tree", own.extension_dir(ctx))
    for pack, _url, _sha, folders in look.PACKS:
        if files.exists(look.pack_mark(ctx, pack)):
            add_file(ctx, add, look.pack_mark(ctx, pack))
            for folder in look.pack_folders(ctx, folders):
                if files.is_dir(folder):
                    add("tree", folder)
    for repo in catalogue.REPOS:
        source, text = repo_source(ctx, repo)
        if files.read_text(source) == text:
            add_file(ctx, add, source, program=repo.software)
            add_file(ctx, add, repo.keyring, program=repo.software)
    for folder in files.glob("/opt/java", "graalvm-jdk-*"):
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
    asked = ctx.sys.apt.all_installed() & ctx.sys.apt.manual()
    snaps = ctx.sys.all_snaps()
    for program in (*(p.id for p in catalogue.PROGRAMS), *(s.id for s in catalogue.software())):
        kind, names = catalogue.packages_of(program)
        for name in names:
            if name in (asked if kind == "apt" else snaps):
                add(kind, name, sure=False, program=program)
    if ai.has(ctx, "ollama"):
        add("tool", "ollama", sure=False, program="ollama")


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
    for folder in (home / ".oh-my-bash", home / shell.FONT_FOLDER):
        if files.is_dir(folder):
            add("tree", folder)


def add_block(ctx: Ctx, add: Adder, path: Path, begin: str, end: str) -> None:
    """A file with Kinobu's marked block."""
    if begin in ctx.sys.files.read_text(path):
        add("block", path, begin=begin, end=end, created=False)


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
            if data.get(key) == value:
                keys[key] = {"was": None, "now": value}
        if keys:
            add("json", ctx.paths.home / settings, created=False, keys=keys)
    key, path = shell.VSCODE_FONT_KEY, ctx.paths.home / shell.VSCODE_SETTINGS
    if read_json(ctx, path).get(key) == shell.NERD_FONT_FAMILY:
        add("json", path, created=False, keys={key: {"was": None, "now": shell.NERD_FONT_FAMILY}})


def read_json(ctx: Ctx, path: Path) -> dict:
    """A JSON object from a file, {} when it is not one."""
    try:
        data = json.loads(ctx.sys.files.read_text(path) or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def user_programs(ctx: Ctx, add: Adder) -> None:
    """The tools and extensions that may have been there before, Handy's typing and the user's choices."""
    for tool in (*catalogue.AGENT_TOOLS, "uv"):
        if ai.has(ctx, tool):
            add("tool", tool, sure=False, program=tool)
    for uuid in desktop.EGO_EXTENSIONS:
        if ctx.sys.files.is_dir(desktop.extension_folder(ctx, uuid)):
            add("extension", uuid, sure=False, program="extensions")
    if ctx.sys.unit_state("ydotool.service", "user") == "enabled":
        add("unit", "user:ydotool.service", program="handy", was="disabled", now="enabled")
    browser = ctx.sys.choice("browser")
    for software, launcher in catalogue.BROWSERS:
        if browser == launcher:
            add("choice", "browser", program=software, was="firefox_firefox.desktop", now=browser)
    if ctx.sys.choice("npm-prefix") == str(ctx.paths.home / ".local"):
        add("choice", "npm-prefix", program="devbase", was="", now=str(ctx.paths.home / ".local"))


def first_settings(ctx: Ctx) -> dict[str, str]:
    """GNOME's settings as they were before Kinobu: its first copy of them, which is never deleted."""
    copies = ctx.sys.files.glob(ctx.paths.state, "dconf-*.ini")
    return ini_values(ctx.sys.files.read_text(copies[0])) if copies else {}


def kinobus(key: str, item: str) -> bool:
    """True for an item Kinobu puts in (or takes out of) a list it shares with the user."""
    if key.endswith("-extensions"):
        return item in (*desktop.SYSTEM_EXTENSIONS, *desktop.EGO_EXTENSIONS, *desktop.OFF_EXTENSIONS, own.OWN_EXTENSION,
                        own.USER_THEMES)
    if key.endswith("/custom-keybindings"):
        return f"/{APP_ID}-" in item
    return item in [folder[0] for folder in desktop.APP_FOLDERS]


def user_settings(ctx: Ctx, add: Adder) -> None:
    """The GNOME settings Kinobu writes that are not as they were in its first copy of them."""
    before, read = first_settings(ctx), ctx.sys.dconf.read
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
    for key in SETTINGS_KEYS:
        if before.get(key, "") != read(key):
            add("setting", key, look=True, was=before.get(key) or None)
