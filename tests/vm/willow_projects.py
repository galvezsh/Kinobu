"""Willow opens projects in Claude Code (willow/projects.py) in the test VM: a real terminal, and a made-up `claude`
that writes down where it was started and with what. Usage: willow.sh projects (see it)"""

import os
import shutil
import sys
import threading
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, os.path.expanduser("~/kinobu/src"))
import willow_door  # noqa: E402
from willow_door import ok, soon  # noqa: E402

from kinobu.willow import claude, projects, tools  # noqa: E402
from kinobu.willow.desk import Desk  # noqa: E402

PLACE = Path.home() / "prueba de Willow"
NAME = "tienda d'Ana $(x)"
MADE_UP = """#!/bin/bash
[ "$1" = agents ] && { cat "$(dirname "$0")/open"; exit; }
printf '%s|' "$PWD" "$@" >> "$(dirname "$0")/log"; echo >> "$(dirname "$0")/log"
[ "$1" != --continue ] || [ -e talked ]
"""


def main() -> int:
    """All of it, and its folder taken away."""
    shutil.rmtree(PLACE, ignore_errors=True)
    shop = PLACE / NAME
    (shop / ".git").mkdir(parents=True)
    (PLACE / "tienda vieja" / ".git").mkdir(parents=True)
    made, log, open_now = PLACE / "claude", PLACE / "log", PLACE / "open"
    made.write_text(MADE_UP)
    made.chmod(0o755)
    open_now.write_text("[]")
    desk = Desk(lambda _plan, _cancelled: "yes", (*projects.TOOLS, *tools.TOOLS))

    def call(**inputs: object) -> list[str]:
        """What the model would be told, and what `claude` was started with."""
        log.write_text("")
        said = desk.answer("agent_open", inputs, threading.Event()).text
        if "is open" in said:
            soon(lambda: log.read_text().count("\n") >= (2 if inputs.get("go_on") and not (shop / "talked").exists() else 1), 10)
        return [said, *log.read_text().splitlines()]

    with mock.patch.object(projects, "agent_path", lambda: str(made)), mock.patch.object(claude, "agent_path", lambda: str(made)):
        said = call(project="tienda d'Ana")
        ok("in its folder, whatever its name has", said[1:] == [f"{shop}|"], said)
        desk.sentence = 'Arregla el pie; y di "hola $USER"'
        said = call(project="tienda Ana", go_on=True, words='arregla el pie; y di "hola $USER"')
        ok("with no talk before, a new one", said[1:] == [f'{shop}|--continue|Arregla el pie; y di "hola $USER|', f'{shop}|Arregla el pie; y di "hola $USER|'], said)
        (shop / "talked").touch()
        said = call(project="tienda Ana", go_on=True)
        ok("its last talk", said[1:] == [f"{shop}|--continue|"], said)
        said = call(project="tienda")
        ok("two that fit", "ask which" in said[0] and len(said) == 1, said)
        open_now.write_text(f'[{{"pid": 1, "cwd": "{shop}"}}]')
        said = call(project="tienda Ana")
        ok("open already", "already open" in said[0] and len(said) == 1, said)
        open_now.write_text("what?")
        ok("its list fails: opened all the same", len(call(project="tienda Ana")) == 2)
        ok("the home folder", call()[1:] == [f"{Path.home()}|"])
    shutil.rmtree(PLACE)
    print("All of it passed" if not willow_door.failed else f"{willow_door.failed} failed")
    return bool(willow_door.failed)


if __name__ == "__main__":
    raise SystemExit(main())
