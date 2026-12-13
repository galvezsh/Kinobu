"""Claude Code at work, seen from Willow. Today, a new session in a terminal, in the home folder (T22: projects)."""

import re
import shlex
import shutil
from typing import TYPE_CHECKING

from kinobu.tools import do
from kinobu.willow.settings import agent_name, agent_path, t
from kinobu.willow.tools import ASK, DO, Done, Plan, Refused, Tool, plain, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk


def piece(sentence: str, words: str) -> str:
    """The piece of what the person said that has these words, one after the other, as they said it; "" if they
    did not. Signs and capitals do not count."""
    said = [(plain(found.group()), found) for found in re.finditer(r"\w+", sentence)]
    wanted = [plain(word) for word in re.findall(r"\w+", words)]
    for start in range(len(said) - len(wanted) + 1 if wanted else 0):
        if [word for word, _found in said[start:start + len(wanted)]] == wanted:
            return sentence[said[start][1].start():said[start + len(wanted) - 1][1].end()]
    return ""


def agent_open(desk: "Desk", words: str = "") -> Plan:
    """The agent in a terminal. Its first words are only the person's, seen and sent with a click."""
    path, first = agent_path(), piece(desk.sentence, words)
    if not path:
        raise Refused("There is no AI agent on this computer. Nothing was done.")

    def run(_choice: str) -> Done:
        """In the home folder, wherever Willow was started."""
        command = shlex.join([path, first] if first else [path])
        shell = f"cd && exec {command}"
        if shutil.which("ptyxis"):
            do.background("ptyxis", "--new-window", "-x", shlex.join(["bash", "-lc", shell]))
        else:
            do.background("gnome-terminal", "--", "bash", "-lc", shell)
        return Done(f"{agent_name()} is open in a terminal" + (", at work on it." if first else ", with nothing said to it: "
                    "the person tells it there." if words else "."))
    named = f"{t('did_open')}: {agent_name()}"
    if first:
        return Plan(run, t("ask_agent").format(agent=agent_name()), (first,), level=ASK, voice_yes=False, what=named)
    return Plan(run, named)


TOOLS = (
    Tool("agent_open", "Open the AI agent (Claude Code) in a terminal, for real work: projects, code, changing the system. "
         "words: what it has to do, a piece of what the person has just said, word for word.",
         takes(words={"type": "string"}), DO, agent_open),
)
