"""Entry point of Kinobu's commands and apps: run.py TOOL [ARGS] (the wrappers in $PREFIX/bin)."""

import sys
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TOOLS = {
    "launch": "kinobu.tools.launch",
    "notify": "kinobu.tools.notify",
    "do": "kinobu.tools.do",
    "login-screen": "kinobu.tools.login_screen",
    "boot-splash": "kinobu.tools.boot_splash",
    "theme": "kinobu.apps.theme",
    "seasons": "kinobu.apps.seasons",
    "echo": "kinobu.apps.echo",
    "repair": "kinobu.apps.repair",
    "iris": "kinobu.apps.iris",
    "face": "kinobu.tools.face",
    "ripple": "kinobu.apps.ripple",
    "willow": "kinobu.apps.willow",
    "willow-server": "kinobu.willow.server",
    "picture": "kinobu.willow.pictures",
    "tts-worker": "kinobu.apps.tts_worker",
    "welcome": "kinobu.apps.welcome",
    "keys": "kinobu.apps.keys",
    "gate": "kinobu.apps.gate",
    "notice": "kinobu.apps.notice",
    "screenshot": "kinobu.apps.screenshot",
    "text": "kinobu.apps.screen_text",
}


def main() -> int:
    """Run the tool named by the first argument with the rest."""
    if len(sys.argv) < 2 or sys.argv[1] not in TOOLS:
        print("Usage: run.py " + "|".join(TOOLS) + " [arguments]", file=sys.stderr)
        return 2
    module = import_module(TOOLS[sys.argv[1]])
    return module.main(sys.argv[2:]) or 0


if __name__ == "__main__":
    sys.exit(main())
