"""Unit tests: src/ goes on sys.path before any test imports kinobu, and what Willow keeps of a person is out of their reach."""

import atexit
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from kinobu.willow import server  # noqa: E402

NOBODY = Path(tempfile.mkdtemp(prefix="kinobu-tests-"))     # a test that forgets to say where writes here, and not in the home of whoever runs it
atexit.register(shutil.rmtree, NOBODY, ignore_errors=True)
server.folder = lambda: NOBODY                 # before the rest take it by its name

from kinobu.willow import claude, memory, settings  # noqa: E402

settings.CONFIG = str(NOBODY / "voice.json")
memory.PLACE = NOBODY / "willow-memory.md"
claude.Spent.path = staticmethod(lambda: NOBODY / "willow-spent.json")
