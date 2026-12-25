"""One thing of the list of what Kinobu installed (system/ledger.py) put back as it was, for `kinobu remove`
and `kinobu rollback`: stays() says why one must be left as it is, undo() puts it back."""

import hashlib
import os
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote

from kinobu import APP_ID, NAME, ollama
from kinobu.blocks import ai, context, desktop, own, shell
from kinobu.engine.step import REMOVE_USER, Ctx
from kinobu.errors import E_FILE, KinobuError
from kinobu.system.dconf import SHARED, from_gvariant, gv_text, to_gvariant
from kinobu.system.files import json_text
from kinobu.system.ledger import OUT, USER, Item

CHANGED, OLDER, THEIRS = "you changed it", "it was there before Kinobu", "there is something of yours in it"
MAY_BE_OLDER, IN_USE = f"it may be older than {NAME}", "there are still some"
ELSEWHERE = f"{NAME} writes nothing there: its list is wrong"
PATHS = ("file", "tree", "link", "block", "json")
HOOKS = "hooks."                                 # the keys of an agent's settings that are its hooks
CUSTOM_KEYS = f"/custom-keybindings/{APP_ID}-"
SETTINGS_FOLDER = f"{desktop.FOLDERS}/Settings/"
PICTURES = "/picture-uri"
# What a vendor's installer leaves, in the user's folder (each vendor's own instructions: specs/facts.md). The program is the last
# to go: by it a run knows that there is something to take out yet
TOOL_PATHS = {
    "claude": (".local/share/claude", ".local/bin/claude"),
    "uv": (".local/share/uv", ".cache/uv", ai.UV_RECEIPT, ".local/bin/uvx", ".local/bin/uv"),
}
OLLAMA_PATHS = (ollama.UNIT, f"{ollama.UNIT}.d", ollama.LIBRARY, ollama.NEW, ollama.OLD, ollama.KEEPS, ollama.PROGRAM)


def ordered(items: Iterable[Item]) -> list[Item]:
    """The order to undo things in: the last one first (the first file of a folder Kinobu made is the one that
    knows it), and the lists shared with the user after what they name."""
    return sorted(reversed(list(items)), key=lambda i: i.kind == "setting" and i.name in SHARED)


# --- why one stays ---
def stays(ctx: Ctx, item: Item) -> str:
    """Why this thing must be left as it is, "" when it can go (or there is nothing left to do)."""
    files, name, data = ctx.sys.files, item.name, item.data
    if item.kind in PATHS and not in_place(ctx, item):
        return ELSEWHERE
    match item.kind:
        case "file":
            raw = files.read_bytes(name)
            if raw is not None and older(item):
                return OLDER
            in_home = ctx.sys.ledger.part(item) == USER
            return CHANGED if raw is not None and in_home and hashlib.sha256(raw).hexdigest() != data.get("sha256") else ""
        case "tree":
            return OLDER if older(item) and files.exists(name) else THEIRS if shell.theirs_in(ctx, name) else ""
        case "link":
            return CHANGED if files.exists(name) and files.read_link(name) != data.get("target") else ""
        case "block" | "json" if files.exists(name) and files.read_bytes(name) is None:
            return "it cannot be read"
        case "block":
            return f"the end of {NAME}'s part is not marked in it: take it out by hand" \
                if files.open_block(name, data["begin"], data["end"]) else ""
        case "json":
            by_hand = ", ".join(data.get("keys", {}))
            return f"it has comments: take out {by_hand} by hand" if ctx.sys.files.read_object(name) is None else ""
        case "setting":
            return setting_stays(ctx, item)
        case "unit":
            scope, _, unit = name.partition(":")
            if unit.startswith(f"{APP_ID}-"):
                return ""
            return CHANGED if ctx.sys.unit_state(unit, scope) not in (data.get("now"), data.get("was"), "") else ""
        case "arch":
            return MAY_BE_OLDER if not item.sure else IN_USE if ctx.sys.apt.there_for(name) - ctx.sys.apt.of_nobody(name) else ""
        case "choice":
            return CHANGED if ctx.sys.choice(name) not in (data.get("now"), data.get("was")) else ""
    return ""


def older(item: Item) -> bool:
    """True when a file or a folder was there before Kinobu. One of a list that was rebuilt (it has no date) is Kinobu's: what
    its first update found there was Kinobu's too."""
    return bool(item.data.get("there") and item.date)


def setting_stays(ctx: Ctx, item: Item) -> str:
    """A setting the person changed after Kinobu stays; Kinobu's own folders, the shared lists and the look
    have their own rules."""
    name, data = item.name, item.data
    if CUSTOM_KEYS in name or in_settings_folder(ctx, name) or name in SHARED or data.get("look"):
        return ""
    value = ctx.sys.dconf.read(name)
    return CHANGED if value not in (data.get("now") or "", data.get("was") or "") else ""


def in_settings_folder(ctx: Ctx, key: str) -> bool:
    """True inside the app grid's Settings folder when Kinobu added it."""
    children = ctx.sys.ledger.find("setting", desktop.CHILDREN)
    return key.startswith(SETTINGS_FOLDER) and children is not None and "Settings" in children.data.get("added", [])


# --- putting it back ---
def undo(ctx: Ctx, item: Item) -> None:
    """Put one thing back as it was before Kinobu. Nothing of this is written down as a new change. APT's
    packages, snaps and drivers have steps of their own."""
    with ctx.sys.ledger.quiet():
        if item.kind in PUT_BACK:
            PUT_BACK[item.kind](ctx, item)


def in_place(ctx: Ctx, item: Item) -> bool:
    """True when a path is in a place Kinobu writes to: a damaged list must never delete anything else."""
    name = item.before().name if item.kind == OUT else item.name
    path, home = Path(name), ctx.paths.home
    roots = [home] if ctx.sys.ledger.part(item) == USER else [
        ctx.paths.prefix, Path("/etc"), Path("/opt/java"), Path("/usr/share/keyrings")]
    depth = max((len(path.relative_to(root).parts) for root in roots if path.is_relative_to(root)), default=0)
    return name == os.path.normpath(name) and len(path.parts) >= 4 and depth >= 1 \
        and not (path.is_relative_to(ctx.paths.prefix) and depth < 2) \
        and not (item.kind != "tree" and ctx.sys.files.is_dir(path) and not ctx.sys.files.is_link(path))


def checked(ctx: Ctx, item: Item) -> str:
    """The path of an item, looked at once more where it goes; stays() has left the wrong ones out already."""
    if not in_place(ctx, item):
        raise KinobuError(E_FILE, f"The list of what Kinobu installed names {item.name}, which is not Kinobu's",
                          "nothing there was touched")
    return item.name


def remove_path(ctx: Ctx, item: Item) -> None:
    """A file, a folder or a link goes, with the folders that were made for it and are empty now."""
    path, files, theirs = checked(ctx, item), ctx.sys.files, ctx.sys.ledger.part(item) == USER
    (files.remove_user if theirs else files.remove)(path)
    files.prune_made(path, item.data.get("made", ""), user=theirs)


def undo_block(ctx: Ctx, item: Item) -> None:
    """Kinobu's block leaves the file; the file goes too when Kinobu made it and nothing else is in it. In
    ~/.bashrc, Java keeps the lines that make it work when it stays."""
    path, files, data = checked(ctx, item), ctx.sys.files, item.data
    java = java_lines(ctx) if path == str(ctx.paths.home / ".bashrc") else ""
    text = files.without_block(path, data["begin"], data["end"], java)
    finish_file(ctx, item, text, gone=not text.strip())


def java_lines(ctx: Ctx) -> str:
    """The lines ~/.bashrc needs for a Java of Kinobu's that stays, "" without one."""
    folders = shell.javas(ctx)
    if not folders or ("java" in ctx.chosen and ctx.mode != REMOVE_USER):
        return ""
    return f'# Java (GraalVM)\nexport JAVA_HOME={folders[-1]}\nexport PATH="$JAVA_HOME/bin:$PATH"'


def finish_file(ctx: Ctx, item: Item, text: str, gone: bool) -> None:
    """Write a shared file without Kinobu's part, or delete it when it was Kinobu's and nothing is left;
    Kinobu's copy of it goes."""
    files = ctx.sys.files
    files.remove_user(f"{item.name}.{APP_ID}.bak")          # first: after the file, a cut run would not come back for it
    if gone and item.data.get("created"):
        remove_path(ctx, item)
    elif files.exists(item.name):
        files.change_theirs(item.name, text)


def undo_json(ctx: Ctx, item: Item) -> None:
    """Kinobu's keys leave a JSON file, or go back to what they were; what the person changed stays. Its hooks are known by
    what they run, wherever the person has them now: one left behind would call a command that is gone."""
    data = ctx.sys.files.read_object(checked(ctx, item))
    if data is None:
        return
    keys = item.data.get("keys", {})
    for name, entry in keys.items():
        if not name.startswith(HOOKS):
            restore_key(data, name, entry)
    if any(name.startswith(HOOKS) for name in keys):
        data = context.with_hooks(data, {})
    finish_file(ctx, item, json_text(data, ctx.sys.files.read_text(item.name)), gone=not data)


def locate(data: dict, name: str) -> list[tuple[dict, str]]:
    """The objects on the way to a key and its name in each ("a.b" may be one key or two): the last pair
    holds the value, or is where it would go."""
    if name in data or "." not in name:
        return [(data, name)]
    parts = name.split(".")
    for i in range(1, len(parts)):
        head, rest = ".".join(parts[:i]), ".".join(parts[i:])
        if isinstance(data.get(head), dict):
            return [(data, head), *locate(data[head], rest)]
    return [(data, name)]


def restore_key(data: dict, name: str, entry: dict) -> None:
    """One key back to what it was; the objects it leaves empty go."""
    way = locate(data, name)
    holder, key = way[-1]
    value = holder.get(key)
    if "added" in entry:
        if value is None and "." in key:
            return                  # the person took the whole object out
        items = value if isinstance(value, list) else []
        was: object = [i for i in items if i not in entry["added"]]
        was += [i for i in entry.get("taken", []) if i not in was]        # type: ignore[operator]
        was = was or None
    elif value != entry.get("now"):
        return
    else:
        was = entry.get("was")
    if was is not None:
        holder[key] = was
        return
    holder.pop(key, None)
    for parent, child in reversed(way[:-1]):
        if not parent[child]:
            del parent[child]


def undo_setting(ctx: Ctx, item: Item) -> None:
    """A GNOME setting back to its value from before Kinobu, or unset."""
    dconf, name, data = ctx.sys.dconf, item.name, item.data
    if CUSTOM_KEYS in name:
        dconf.reset(name.rpartition("/")[0] + "/")
    elif in_settings_folder(ctx, name):
        dconf.reset(SETTINGS_FOLDER)
    elif name in SHARED:
        undo_shared(ctx, item)
    elif name in desktop.EXTENSION_KEYS and "extensions" not in ctx.chosen:
        return                      # the switch of all the extensions, which stay
    elif not (data.get("look") and own_picture(ctx, name)):
        restore(ctx, name, data.get("was"))


def restore(ctx: Ctx, key: str, was: str | None) -> None:
    """Write a value, or reset the key when it had none."""
    if was is None:
        ctx.sys.dconf.reset(key)
    else:
        ctx.sys.dconf.write(key, was)


def undo_shared(ctx: Ctx, item: Item) -> None:
    """A list shared with the person: Kinobu's items leave it and the ones it took out come back, in their
    place at the end. With the extensions that stay, only Kinobu's own goes, and Ubuntu's are as Ubuntu has them."""
    added, taken = item.data.get("added", []), item.data.get("taken", [])
    if item.name in desktop.EXTENSION_KEYS and "extensions" not in ctx.chosen:
        ubuntus = (*desktop.OFF_EXTENSIONS, own.USER_THEMES)
        added = [i for i in added if i == own.OWN_EXTENSION or (i in ubuntus and item.name == own.DISABLED)]
        taken = [i for i in taken if i in ubuntus]
    now = from_gvariant(ctx.sys.dconf.read(item.name))
    left = [i for i in now if i not in added]
    left += [i for i in taken if i not in left]
    if left != now:
        restore(ctx, item.name, None if not left and item.data.get("unset") else to_gvariant(left))


def own_picture(ctx: Ctx, key: str) -> bool:
    """True for a wallpaper of the person's own: outside Kinobu's folders, or one that stays."""
    if PICTURES not in key:
        return False
    path = unquote(gv_text(ctx.sys.dconf.read(key)).removeprefix("file://"))
    if not path:
        return False
    kinobus = any(Path(path).is_relative_to(f) for f in (ctx.paths.user_data, ctx.paths.system_dir))
    return not kinobus or any(Path(path).is_relative_to(kept) for kept in ctx.kept)


def undo_extension(ctx: Ctx, item: Item) -> None:
    """An extension's folder (a name that is not one, in a damaged list, is left alone), and GNOME does
    not look for it any more. What it kept goes too: the clipboard's writes down all that is copied, passwords too."""
    if "/" not in item.name and item.name not in ("", ".", ".."):
        enabled = from_gvariant(ctx.sys.dconf.read(desktop.EXTENSION_KEYS[0]))
        if item.name in enabled:
            ctx.sys.dconf.write(desktop.EXTENSION_KEYS[0], to_gvariant([u for u in enabled if u != item.name]))
        for path in desktop.extension_places(ctx, item.name):
            ctx.sys.files.remove_user(path)


def undo_unit(ctx: Ctx, item: Item) -> None:
    """A service back to how it was."""
    scope, _, unit = item.name.partition(":")
    was, now = item.data.get("was"), item.data.get("now")
    if ctx.sys.unit_state(unit, scope) != now:
        return
    if now == "enabled":
        ctx.sys.unit("disable", unit, scope, now=scope == "user")
    elif now == "masked":
        ctx.sys.unit("unmask", unit, scope)
        if was == "enabled":
            ctx.sys.unit("start", unit, scope)
    elif now == "disabled" and was == "enabled":
        ctx.sys.unit("enable", unit, scope)


def undo_group(ctx: Ctx, item: Item) -> None:
    """The user out of a group Kinobu put them in."""
    user, _, group = item.name.partition(":")
    ctx.sys.leave_group(user, group)


def undo_arch(ctx: Ctx, item: Item) -> None:
    """Ubuntu has only packages of this computer's architecture again."""
    if item.name in ctx.sys.apt.architectures():
        ctx.sys.apt.disallow(item.name)


def undo_choice(ctx: Ctx, item: Item) -> None:
    """The default browser, or npm's folder."""
    was = item.data.get("was", "")
    if ctx.sys.choice(item.name) == item.data.get("now") and (was or item.name != "browser"):
        ctx.sys.choose(item.name, was)


def undo_tool(ctx: Ctx, item: Item) -> None:
    """A vendor's tool, with what its installer left; what it keeps of the person's stays (but Ollama's models)."""
    files = ctx.sys.files
    if item.name == "ollama":
        for argv in (["systemctl", "disable", "--now", "ollama"], ["userdel", "ollama"], ["groupdel", "ollama"]):
            ctx.sys.proc.run(argv, root=True, check=False, live=False)
        for path in OLLAMA_PATHS:
            files.remove(path)
        return
    for path in (ctx.paths.home / path for path in TOOL_PATHS.get(item.name, ())):
        files.remove_user(path)
        files.prune_made(path, str(path.parent) if path.parent.name == item.name else "", user=True)      # ~/.config/uv


def undo_out(ctx: Ctx, item: Item) -> None:
    """What the person took out themselves: the folders that were made for it, if they are empty."""
    old = item.before()
    if old.kind in PATHS and in_place(ctx, item) and not ctx.sys.files.exists(old.name):
        ctx.sys.files.prune_made(old.name, old.data.get("made", ""), user=ctx.sys.ledger.part(item) == USER)


PUT_BACK = {"out": undo_out, "file": remove_path, "tree": remove_path, "link": remove_path, "block": undo_block, "json": undo_json,
            "setting": undo_setting, "extension": undo_extension, "unit": undo_unit, "group": undo_group, "arch": undo_arch,
            "choice": undo_choice, "tool": undo_tool}
