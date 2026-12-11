"""Unit tests: src/ goes on sys.path before any test imports kinobu."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
