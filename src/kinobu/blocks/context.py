"""Block "context": the agents' skills (the system's, developing programs, the council), the read-only
subagent, the note in their global instructions, the answer style and the notifications (hooks)."""

import json
import os
import re

from kinobu import APP_ID, NAME
from kinobu.blocks.common import render, unless_out, user_file
from kinobu.blocks.shortcuts import SHORTCUTS, pretty_all
from kinobu.catalogue import AGENT_TOOLS
from kinobu.engine.step import Block, Change, Ctx, Heading, Note, Step
from kinobu.paths import files_dir
from kinobu.tools.notify import WAIT

SKILLS = {   # skill → its files (files/skills/<skill>/)
    f"{APP_ID}-system": ("SKILL.md", "shortcuts.md", "software.md", "desktop.md", "look.md", "hardware.md", "agents.md"),
    f"{APP_ID}-dev": ("SKILL.md", "specs.md"),
    f"{APP_ID}-council": ("SKILL.md",),
}
AGENTS = {   # agent → (skills folder, global instructions, subagent file, settings with hooks)
    "claude": (".claude/skills", ".claude/CLAUDE.md", ".claude/agents/kinobu-inspector.md", ".claude/settings.json"),
}
BEGIN, END = f"<!-- {APP_ID}:begin -->", f"<!-- {APP_ID}:end -->"
LANGUAGES = {"en": "English", "es": "Spanish", "de": "German", "fr": "French", "it": "Italian", "pt": "Portuguese",
             "ca": "Catalan", "nl": "Dutch"}


def locale() -> str:
    """The user's locale ("es_ES"); en_US for C/POSIX."""
    raw = next((os.environ[v] for v in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(v)), "")
    raw = raw.split(":")[0].split(".")[0].split("@")[0]
    return "en_US" if raw in ("", "C", "POSIX") else raw


def user_language() -> str:
    """The user's language for the note: "Spanish (es_ES)"."""
    raw = locale()
    return f"{LANGUAGES.get(raw.split('_')[0], raw)} ({raw})"


def notify_text(key: str) -> str:
    """A text of the notices (files/i18n, "notify") in the user's language, English when missing."""
    for code in (locale().split("_")[0], "en"):
        try:
            text = json.loads((files_dir() / "i18n" / f"{code}.json").read_text())["notify"].get(key)
        except (OSError, KeyError, json.JSONDecodeError):
            text = None
        if text:
            return text
    return key


def values(ctx: Ctx) -> dict[str, object]:
    """Every mark the agents' texts use."""
    table = "\n".join(f"| {g} | {pretty_all(a)} | {act} |" for g, a, act, _ in SHORTCUTS)
    return {"APP_ID": APP_ID, "APP_NAME": NAME, "SYSTEM_DIR": ctx.paths.system_dir, "BIN_DIR": ctx.paths.bin,
            "LAUNCHER": ctx.paths.command("kinobu-launch"), "NOTIFIER": ctx.paths.command("kinobu-notify"),
            "TABLE": table, "USER_LANGUAGE": user_language()}


# --- the system part: the skills ---
def skill_steps(ctx: Ctx):
    """The skills, rendered for this computer into SYSTEM_DIR/skills (once, for every user)."""
    yield Heading(f"Skills for the agents ({ctx.paths.skills})")
    for skill, names in SKILLS.items():
        def differs(c: Ctx, skill=skill, names=names) -> list[str]:
            """The skill's files that are missing or old."""
            return [n for n in names if c.sys.files.read_text(c.paths.skills / skill / n)
                    != render(f"skills/{skill}/{n}", **values(c))]

        yield Step(f"context.skill.{skill}", f"{skill} ({len(names)} files)",
                   lambda c, d=differs, s=skill: Change(f"{s}: {', '.join(d(c))}") if d(c) else None,
                   lambda c, d=differs, s=skill: [c.sys.files.put(c.paths.skills / s / n,
                                                                  render(f"skills/{s}/{n}", **values(c)))
                                                  for n in d(c)], root=True)


# --- the user part ---
def link_steps(ctx: Ctx, folder: str):
    """The skills linked into an agent's folder (a link, so every update reaches every agent; a
    folder of the user's own with that name is kept)."""
    for skill in SKILLS:
        link = ctx.paths.home / folder / skill
        target = str(ctx.paths.skills / skill)

        def check(c: Ctx, link=link, target=target) -> Change | None:
            """Missing or pointing elsewhere → a change; the user's own folder → kept."""
            if c.sys.files.exists(link) and not c.sys.files.is_link(link):
                c.ui.warn(f"Kept your own ~/{folder}/{link.name} (not a {NAME} link)")
                return None
            return None if c.sys.files.read_link(link) == target else Change(f"~/{folder}/{link.name}")

        yield unless_out(ctx, "link", link, f"~/{folder}/{skill}", Step(
            f"context.link.{folder}.{skill}", f"~/{folder}/{skill}", check,
            lambda c, link=link, target=target: c.sys.files.link_user(target, link)))


def adm_step(ctx: Ctx) -> Step | Note:
    """The user in the adm group (Ubuntu's log readers, not root-equivalent), so the read-only subagent
    reads the system logs without sudo. The first user is in it already."""
    import getpass
    user = getpass.getuser()

    def check(c: Ctx) -> Change | None:
        """Not in adm, when there is one → a change."""
        there = any(line.startswith("adm:") for line in c.sys.files.read_text("/etc/group").splitlines())
        return Change("Added you to the adm group, so it can read the system logs") \
            if there and f"{user}:adm" not in c.sys.members() else None

    def apply(c: Ctx) -> None:
        """Join it; it counts from the next login."""
        c.sys.join_group(user, "adm")
        c.ui.report.need_reboot("added to the adm group (logging out is enough)")

    return unless_out(ctx, "group", f"{user}:adm", "The adm group, which reads the system logs",
                      Step("context.adm", "You can read the system logs (adm group)", check, apply, root=True))


def subagent_text(c: Ctx, tool: str, dest: str) -> str:
    """The read-only subagent in an agent's own format."""
    description = render("subagents/description.txt").strip()
    instructions = render("subagents/instructions.md", **values(c)).rstrip("\n")
    return render(f"subagents/{tool}.{dest.rsplit('.', 1)[-1]}", DESCRIPTION=description, INSTRUCTIONS=instructions)


def hooks(c: Ctx) -> dict:
    """Kinobu's Claude Code hooks: notices in the background (async), Gate in the foreground (it answers),
    and a reminder to read CONTEXT.md again after a compaction."""
    n = str(c.paths.command("kinobu-notify"))
    return {
        "UserPromptSubmit": {"hooks": [{"type": "command", "command": f"{n} claude start", "timeout": 5}]},
        "Stop": {"hooks": [{"type": "command", "command": f"{n} claude done", "timeout": 10, "async": True}]},
        "StopFailure": {"hooks": [{"type": "command", "command": f"{n} claude failed", "timeout": 10, "async": True}]},
        "Notification": {"matcher": "idle_prompt|elicitation_dialog|elicitation_url_dialog|agent_needs_input",
                         "hooks": [{"type": "command", "command": f"{n} claude waiting", "timeout": 10, "async": True}]},
        "PermissionRequest": {"hooks": [{"type": "command", "command": f"{n} claude permission", "timeout": WAIT + 15,
                                         "statusMessage": notify_text("gate_wait")}]},
        "SessionStart": {"matcher": "compact",
                         "hooks": [{"type": "command", "command": f"{n} claude compacted", "timeout": 5}]},
    }


def is_ours(hook: object) -> bool:
    """A hook that runs kinobu-notify and nothing else, as every version wrote it: one of the person's may name it, or run it too."""
    return isinstance(hook, dict) and re.fullmatch(r"(\S*/)?kinobu-notify [a-z]+ [a-z]+", str(hook.get("command", ""))) is not None


def without_ours(group: object) -> object:
    """A group of hooks without Kinobu's; None when there was nothing else in it."""
    hooks = group.get("hooks") if isinstance(group, dict) else None
    left = [h for h in hooks if not is_ours(h)] if isinstance(hooks, list) else hooks
    return group if left == hooks else {**group, "hooks": left} if left else None


def with_hooks(data: dict, ours: dict) -> dict:
    """Claude Code's settings with Kinobu's hooks replaced and every other one kept; without "hooks" when none is left."""
    merged, theirs = {}, data.get("hooks")
    for event, groups in theirs.items() if isinstance(theirs, dict) else ():
        kept = [left for group in (groups if isinstance(groups, list) else []) if (left := without_ours(group)) is not None]
        if kept:
            merged[event] = kept
    for event, group in ours.items():
        merged[event] = merged.get(event, []) + [group]
    return {**data, "hooks": merged} if merged else {key: value for key, value in data.items() if key != "hooks"}


def style_chosen(c: Ctx) -> bool:
    """True when the user chose an output style in either of Claude Code's settings files."""
    return any((c.sys.files.read_object(c.paths.home / ".claude" / name) or {}).get("outputStyle") for name in ("settings.json", "settings.local.json"))


def settings_change(c: Ctx, path: str, data: dict) -> dict:
    """Kinobu's part of Claude Code's settings: verbose off, Concise unless a style was chosen, the hooks. Not what the person has
    in another way since Kinobu put it, nor, in an update, what they took out."""
    item = c.sys.ledger.find("json", path)
    put = item.data.get("keys", {}) if item else {}
    theirs = data.get("hooks") if isinstance(data.get("hooks"), dict) else {}

    def may(key: str) -> bool:
        """True when a key is Kinobu's to set."""
        return key not in put or (key not in data and not c.updating)

    def out(event: str) -> bool:
        """True when they took out the hook of an event."""
        groups = theirs.get(event)
        return c.updating and bool(put.get(f"hooks.{event}", {}).get("added")) \
            and not (isinstance(groups, list) and any(without_ours(group) != group for group in groups))

    data = dict(data)
    if may("verbose"):
        data["verbose"] = False
    if may("outputStyle") and not style_chosen(c) and not data.get("outputStyle"):
        data["outputStyle"] = "Concise"
    return with_hooks(data, {event: group for event, group in hooks(c).items() if not out(event)})


def settings_step(path: str) -> Step:
    """Claude Code's settings.json (a file with comments is left alone, with a warning)."""

    def check(c: Ctx) -> Change | None:
        """Anything of Kinobu's missing → a change."""
        data = c.sys.files.read_object(path)
        if data is None:
            c.ui.warn(f"{path.replace(str(c.paths.home), '~')} is not plain JSON: Kinobu's hooks were not added")
            return None
        return None if settings_change(c, path, data) == data else Change(
            "Claude Code answers concisely (unless you chose a style), verbose off, notifications on")

    return Step("context.claude-settings", "Claude Code's settings already up to date", check,
                lambda c: c.sys.files.edit_json(path, lambda d: settings_change(c, path, d)))


def agent_steps(ctx: Ctx):
    """Each supported agent (installed or not, so one installed later is ready): skills, note, subagent,
    settings and hooks."""
    for tool in AGENT_TOOLS:
        skills, note, subagent, settings = (str(ctx.paths.home / p) for p in AGENTS[tool])
        yield Heading(f"{tool}: skills, note, subagent and notifications")
        yield from link_steps(ctx, AGENTS[tool][0])
        note_text = render("agents/note.md", **values(ctx)).rstrip("\n")
        yield unless_out(ctx, "block", note, f"{NAME}'s part of ~/{AGENTS[tool][1]}", Step(
            f"context.note.{tool}", f"{AGENTS[tool][1]} already up to date",
            lambda c, note=note, t=note_text, shown=AGENTS[tool][1]: None
            if c.sys.files.with_block(note, BEGIN, END, t) == c.sys.files.read_text(note)
            else Change(f"~/{shown} updated"),
            lambda c, note=note, t=note_text: c.sys.files.block(note, BEGIN, END, t)))
        yield unless_out(ctx, "file", subagent, "The read-only subagent", user_file(
            f"context.subagent.{tool}", subagent, lambda c, t=tool, d=subagent: subagent_text(c, t, d),
            "Read-only system subagent (kinobu-inspector)"))
        yield unless_out(ctx, "json", settings, f"~/{AGENTS[tool][3]}", settings_step(settings))


def steps(ctx: Ctx):
    """The block's steps."""
    if ctx.sys.system_writes:
        yield from skill_steps(ctx)
        yield adm_step(ctx)
    if not AGENT_TOOLS:
        yield Note("No agents supported")
    yield from agent_steps(ctx)


BLOCK = Block("context", "Agents' context", "Skills, the note, the read-only subagent and notifications for the "
              "AI agents", steps, update_desc="The agents' skills, note, subagent and notifications", extra=True)
