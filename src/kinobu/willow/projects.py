"""Claude Code at work, seen from Willow: a session in a terminal, in the home folder or in one of the person's projects."""

import os
import re
import shlex
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from kinobu.tools import do
from kinobu.willow import claude
from kinobu.willow.files import HEAVY, secret
from kinobu.willow.settings import agent_name, agent_path, t
from kinobu.willow.tools import ASK, DO, Done, Plan, Refused, Tool, from_outside, plain, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

INSPECTOR = "kinobu-inspector"                  # Claude Code's: it looks for the cause of a fault, and changes nothing
DEEP = 3                                       # folders down from the home one where a project is looked for
AT_ONCE = 30                                   # seconds in which it says that there was no talk, the question of trust too
MOST = 40                                      # names of projects that are told


def alike(one: str, other: str) -> bool:
    """The same word, or another form of it: the model tends to change "arregle" into "arregla"."""
    return one == other or len(os.path.commonprefix([one, other])) >= max(4, len(one) - 2, len(other) - 2)


def piece(sentence: str, words: str) -> str:
    """The piece of what the person said that has these words, one after the other, as they said it and not as the model
    writes it; "" if they did not. Signs and capitals do not count."""
    said = [(plain(found.group()), found) for found in re.finditer(r"\w+", sentence)]
    wanted = [plain(word) for word in re.findall(r"\w+", words)]
    for start in range(len(said) - len(wanted) + 1 if wanted else 0):
        if all(alike(word, other) for (word, _found), other in zip(said[start:start + len(wanted)], wanted, strict=True)):
            return sentence[said[start][1].start():said[start + len(wanted) - 1][1].end()]
    return ""


def marked(path: Path) -> bool:
    """Whether a folder says by itself that it is a project."""
    return (path / ".git").exists() or (path / "CLAUDE.md").exists()


def projects(open_now: list[Path]) -> list[Path]:
    """The folders with `.git` or a `CLAUDE.md`, a few levels down from the home one, and those where Claude Code is open,
    unless they are only a part of one of them."""
    home, found = Path.home().resolve(), set()
    level = [home]
    for _deep in range(DEEP):
        below: list[Path] = []
        for folder in level:
            try:
                below += [Path(entry.path) for entry in os.scandir(folder)
                          if entry.is_dir(follow_symlinks=False) and not secret(entry.name) and entry.name not in HEAVY]
            except OSError:
                continue
        found |= set(filter(marked, below))
        level = below
    found |= {path for path in open_now if path.is_dir() and (marked(path) or not any(path.is_relative_to(one) for one in found))}
    return sorted(found - {home})


def called(path: Path) -> str:
    """A project, as the person knows it: from the home folder."""
    home = Path.home().resolve()
    return str(path.relative_to(home)) if path.is_relative_to(home) else str(path)


def fitting(every: list[Path], name: str) -> list[Path]:
    """Those that a name may be: the ones called so, whole (with the folder that it is in, if it was said); if there are
    none, those that have all its words."""
    said = name.strip().removeprefix("~/").strip("/")
    whole = [path for path in every if plain(called(path)) == plain(said)] or [path for path in every if plain(path.name) == plain(said)]
    words = [plain(word) for word in re.findall(r"[^\W_]+", said)]
    return whole or [path for path in every if words and all(word in plain(called(path)) for word in words)]


def told(paths: list[Path]) -> str:
    """Their names, for the model."""
    return from_outside("projects", "\n".join([called(path) for path in paths[:MOST]] + [f"(and {len(paths) - MOST} more)"] * (len(paths) > MOST)))


def project_of(every: list[Path], folder: Path) -> Path | None:
    """The project where a session is: the nearest one above its folder."""
    return max((path for path in every if folder.is_relative_to(path)), key=lambda path: len(path.parts), default=None)


def chosen(name: str) -> Path:
    """The one that the person means. `Refused` if there is none, or more than one, or it is open already."""
    open_now = claude.sessions()
    every = projects(open_now)
    found = fitting(every, name)
    if not found:
        raise Refused(f"There is no project with that name. {f'These are the ones there are:\n{told(every)}' if every else 'None was found at all.'}"
                      "\nNothing was opened: say so, or ask if it is one of these that sounds like it.", outside=bool(every))
    if len(found) > 1:
        raise Refused(f"More than one is that:\n{told(found)}\nNothing was opened: ask which, and use its whole name.", outside=True)
    if found[0] in (project_of(every, folder) for folder in open_now):
        raise Refused(f"{agent_name()} is already open there, so nothing was opened: say so. windows may have its terminal, to bring it to "
                      "the front if the person wants.")
    return found[0]


def command(path: str, folder: Path | None, go_on: bool, first: str) -> str:
    """What the terminal runs, for bash. With no talk to go on with, Claude Code ends at once with a 1: then, a new one. Never
    after a real talk that ended badly: it would do it all again."""
    new = shlex.join([path, first] if first else [path])
    go = "cd" if folder is None else f"cd -- {shlex.quote(str(folder))}"
    if not go_on:
        return f"{go} && exec {new}"
    return f"{go} && {{ {shlex.join(claude.again(path, first))}; [ $? = 1 ] && [ $SECONDS -lt {AT_ONCE} ] && exec {new}; }}"


def inspector() -> str:
    """What sends Claude Code to it, if it is there; "" with another agent."""
    path = agent_path()
    there = path and Path(path).name == "claude" and (Path.home() / f".claude/agents/{INSPECTOR}.md").is_file()
    return f"Use the {INSPECTOR} subagent." if there else ""


def agent_open(desk: "Desk", project: str = "", go_on: bool = False, words: str = "", inspect: bool = False) -> Plan:
    """The agent in a terminal, in a project or in the home folder. Its first words are only the person's, seen and sent
    with a click; after them, with `inspect`, who has to look."""
    path = agent_path()
    first = next(filter(None, (piece(sentence, words) for sentence in reversed(desk.heard))), "")
    if not path:
        raise Refused("There is no AI agent on this computer. Nothing was done.")
    if project.strip() and first and any(plain(first) == plain(sentence) for sentence in desk.heard) and plain(project) in plain(first):
        raise Refused("words is all that the person said, also the part that asks to open the project. Nothing was opened yet: the same "
                      "again with only the task that is in it, or with no words if there is none.")
    if go_on and not project.strip():
        raise Refused("To go on with something, its project is needed. Nothing was opened: ask which one.")
    if go_on and not claude.program():
        raise Refused(f"Only Claude Code goes on with its last talk from here, and the agent is {agent_name()}. Nothing was opened.")
    folder = chosen(project) if project.strip() else None
    if inspect and (who := inspector()):       # with words that are not theirs, the last thing they said that is more than a yes
        first = first or next((sentence for sentence in reversed(desk.heard) if len(sentence.split()) > 3), desk.sentence)
        first = f"{first.rstrip(' .')}. {who}"

    def run(_choice: str) -> Done:
        """In its folder, wherever Willow was started."""
        shell = command(path, folder, go_on, first)
        if shutil.which("ptyxis"):
            do.background("ptyxis", "--new-window", "-x", shlex.join(["bash", "-lc", shell]), again=True)
        else:
            do.background("gnome-terminal", "--", "bash", "-lc", shell, again=True)
        where = "" if folder is None else f" in the project {folder.name[:80]!a}"
        talk = ", with its last talk there (a new one if there was none)" if go_on else ""
        return Done(f"{agent_name()} is open in a terminal{where}{talk}" + (", at work on it." if first else ", with nothing said to it: "
                    "the person tells it there." if words else "."))
    named = f"{t('did_open')}: {agent_name()}{f' · {folder.name}' if folder else ''}"
    if first:
        return Plan(run, t("ask_agent").format(agent=agent_name()), (first, *([called(folder)] if folder else [])), level=ASK,
                    voice_yes=False, what=named)
    return Plan(run, named)


TOOLS = (
    Tool("agent_open", "Open the AI agent (Claude Code) in a terminal, for real work: code, changing the system, or one of the person's "
         "projects. project: the name they said, as they said it; do not look for it with files_find. go_on: take up its last talk there (go on "
         "with, continue). words: the task, if they said one, with their very words (open the shop and fix the footer → fix the "
         "footer). To open or to go on is no task: open the shop, or go on with the shop, has no words. inspect: true when they ask for the subagent (the inspector of this computer, which is Claude Code's and not yours), or for "
         "the cause of a fault that your looks at the computer do not show; their words go with it.",
         takes(project={"type": "string"}, go_on={"type": "boolean"}, words={"type": "string"}, inspect={"type": "boolean"}), DO, agent_open),
)
