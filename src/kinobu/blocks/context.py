"""Block "context": the agents' skills (the system's, developing programs, the council), the read-only
subagent, the note in their global instructions, the answer style and the notifications (hooks)."""

import json
import os

from kinobu import APP_ID, NAME
from kinobu.blocks.common import render, user_file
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
# The names 0.3.3 used: agent → (the system skill's link, the subagent's file)
OLD_NAMES = {"claude": (".claude/skills/kinobu", ".claude/agents/kinobu-agent.md")}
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

        yield Step(f"context.link.{folder}.{skill}", f"~/{folder}/{skill}", check,
                   lambda c, link=link, target=target: c.sys.files.link_user(target, link))


def old_names(c: Ctx, tool: str) -> list[str]:
    """What 0.3.3 left under its old names: only Kinobu's own link and file, never the user's."""
    skill, subagent = (str(c.paths.home / p) for p in OLD_NAMES[tool])
    found = [skill] if c.sys.files.read_link(skill) == str(c.paths.skills / APP_ID) else []
    return found + ([subagent] if f"Managed by {NAME}" in c.sys.files.read_text(subagent) else [])


def old_names_step(tool: str) -> Step:
    """The skill and the subagent of 0.3.3, installed under new names: the old ones go."""
    return Step(f"context.old-names.{tool}", "No skill or subagent under an old name",
                lambda c: Change("Removed the old names: " + ", ".join(
                    p.replace(str(c.paths.home), "~") for p in old_names(c, tool))) if old_names(c, tool) else None,
                lambda c: [c.sys.files.remove_user(p) for p in old_names(c, tool)])


def adm_step() -> Step:
    """The user in the adm group (Ubuntu's log readers, not root-equivalent), so the read-only subagent
    reads the system logs without sudo. The first user is in it already."""
    import getpass
    user = getpass.getuser()

    def check(c: Ctx) -> Change | None:
        """Not in adm → a change."""
        for line in c.sys.files.read_text("/etc/group").splitlines():
            field = line.split(":")
            if field[0] == "adm":
                return None if len(field) > 3 and user in field[3].split(",") else \
                    Change("Added you to the adm group, so it can read the system logs")
        return None

    def apply(c: Ctx) -> None:
        """usermod -aG adm; it counts from the next login."""
        c.sys.proc.run(["usermod", "-aG", "adm", user], root=True, live=False)
        c.ui.report.need_reboot("added to the adm group (logging out is enough)")

    return Step("context.adm", "You can read the system logs (adm group)", check, apply, root=True)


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


def is_ours(hook: dict) -> bool:
    """A hook that runs kinobu-notify."""
    return "kinobu-notify" in str(hook.get("command", ""))


def with_hooks(data: dict, ours: dict) -> dict:
    """Claude Code's settings with Kinobu's hooks replaced and every other tool's kept."""
    merged: dict[str, list] = {}
    for event, groups in (data.get("hooks") or {}).items():
        kept = []
        for group in groups if isinstance(groups, list) else []:
            inner = [h for h in group.get("hooks", []) if not is_ours(h)]
            if inner:
                kept.append({**group, "hooks": inner})
        if kept:
            merged[event] = kept
    for event, group in ours.items():
        merged[event] = merged.get(event, []) + [group]
    return {**data, "hooks": merged}


def style_chosen(c: Ctx) -> bool:
    """True when the user chose an output style in either of Claude Code's settings files."""
    for name in ("settings.json", "settings.local.json"):
        try:
            if json.loads(c.sys.files.read_text(c.paths.home / ".claude" / name) or "{}").get("outputStyle"):
                return True
        except (json.JSONDecodeError, AttributeError):
            continue
    return False


def settings_change(c: Ctx, data: dict) -> dict:
    """Kinobu's part of Claude Code's settings: verbose off, Concise unless a style was chosen, the hooks."""
    data = {**data, "verbose": False}
    if not style_chosen(c) and not data.get("outputStyle"):
        data["outputStyle"] = "Concise"
    return with_hooks(data, hooks(c))


def settings_step(path: str) -> Step:
    """Claude Code's settings.json (a file with comments is left alone, with a warning)."""

    def check(c: Ctx) -> Change | None:
        """Anything of Kinobu's missing → a change."""
        text = c.sys.files.read_text(path)
        try:
            data = json.loads(text) if text.strip() else {}
        except json.JSONDecodeError:
            c.ui.warn(f"{path.replace(str(c.paths.home), '~')} is not plain JSON: Kinobu's hooks were not added")
            return None
        return None if settings_change(c, data) == data else Change(
            "Claude Code answers concisely (unless you chose a style), verbose off, notifications on")

    return Step("context.claude-settings", "Claude Code's settings already up to date", check,
                lambda c: c.sys.files.edit_json(path, lambda d: settings_change(c, d)))


def agent_steps(ctx: Ctx):
    """Each supported agent (installed or not, so one installed later is ready): skills, note, subagent,
    settings and hooks."""
    for tool in AGENT_TOOLS:
        skills, note, subagent, settings = (str(ctx.paths.home / p) for p in AGENTS[tool])
        yield Heading(f"{tool}: skills, note, subagent and notifications")
        yield from link_steps(ctx, AGENTS[tool][0])
        note_text = render("agents/note.md", **values(ctx)).rstrip("\n")
        yield Step(f"context.note.{tool}", f"{AGENTS[tool][1]} already up to date",
                   lambda c, note=note, t=note_text, shown=AGENTS[tool][1]: None
                   if c.sys.files.with_block(note, BEGIN, END, t) == c.sys.files.read_text(note)
                   else Change(f"~/{shown} updated"),
                   lambda c, note=note, t=note_text: c.sys.files.block(note, BEGIN, END, t))
        yield user_file(f"context.subagent.{tool}", subagent, lambda c, t=tool, d=subagent: subagent_text(c, t, d),
                        "Read-only system subagent (kinobu-inspector)")
        yield old_names_step(tool)
        yield settings_step(settings)


def steps(ctx: Ctx):
    """The block's steps."""
    if ctx.sys.system_writes:
        yield from skill_steps(ctx)
        yield adm_step()
    if not AGENT_TOOLS:
        yield Note("No agents supported")
    yield from agent_steps(ctx)


BLOCK = Block("context", "Agents' context", "Skills, the note, the read-only subagent and notifications for the "
              "AI agents", steps, update_desc="The agents' skills, note, subagent and notifications")
