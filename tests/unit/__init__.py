"""Unit tests: src/ goes on sys.path before any test imports kinobu, and what Willow keeps of a person, their look and their Claude Code are out of
their reach."""

import atexit
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from kinobu.willow import server, settings  # noqa: E402

NOBODY = Path(tempfile.mkdtemp(prefix="kinobu-tests-"))     # a test that forgets to say where writes here, and not in the home of whoever runs it
atexit.register(shutil.rmtree, NOBODY, ignore_errors=True)
server.folder = lambda: NOBODY                 # before the rest take them by their names
settings.agent_path = lambda: None             # and no real Claude Code, which would spend the person's plan

from kinobu.apps import theme  # noqa: E402
from kinobu.willow import claude, memory  # noqa: E402

settings.CONFIG = str(NOBODY / "voice.json")
theme.LOOK_FILE, theme.LOCK = str(NOBODY / "look.toml"), str(NOBODY / "look.lock")
memory.PLACE = NOBODY / "willow-memory.md"
claude.Spent.path = staticmethod(lambda: NOBODY / "willow-spent.json")
