"""What keeps Willow easy to change (specs/willow/plan.md, "Kept easy to change"): its borders, watched."""

import ast
import re
import unittest
from pathlib import Path

from kinobu.apps.willow_talk import TOOLS

ROOT = Path(__file__).resolve().parents[2]
WILLOW, APPS = ROOT / "src/kinobu/willow", ROOT / "src/kinobu/apps"
WINDOWS = {"Gtk", "Gdk", "Adw"}
OF_APPS = {"i18n", "theme", "ripple_settings"}             # what willow/ may use of kinobu.apps
# Words of Claude Code's: its flags, its messages, its tools. "initialize" is MCP's too, and is of the server
CLAUDE = re.compile(r"--(mcp-config|strict-mcp-config|output-format|input-format|system-prompt-file|setting-sources|tools|model|effort"
                    r"|permission-prompt-tool|disable-slash-commands|no-session-persistence|include-partial-messages|continue|resume)"
                    r"|stream-json|stream_event|control_(request|response)|set_model|apply_flag_settings|can_use_tool"
                    r"|content_block_\w+|tool_use\w*|rate_limit\w*|total_cost_usd|five_hour|seven_day"
                    r"|WebSearch|WebFetch|(CLAUDE|ANTHROPIC)_[A-Z_]+")
ROW = re.compile(r"^\| `(\w+)` \|[^|]*\| ([1-4])\b", re.M)


def imports(code: str) -> set[str]:
    """All that a module brings, whole: "kinobu.apps.theme"."""
    brought = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Import):
            brought |= {name.name for name in node.names}
        elif isinstance(node, ast.ImportFrom):
            brought |= {f"{node.module}.{name.name}" for name in node.names}
    return brought


def strings(code: str) -> list[str]:
    """Its texts, but those that explain it."""
    tree = ast.parse(code)
    said = {id(node.body[0].value) for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body and isinstance(node.body[0], ast.Expr)}
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in said]


def windows(code: str) -> set[str]:
    """What it has of the windows, and must not."""
    found = {name for name in imports(code) if name.startswith("gi.repository.") and name.split(".")[2] in WINDOWS}
    found |= {name for name in imports(code) if name.startswith("kinobu.apps.") and name.split(".")[2] not in OF_APPS}
    return found | {name for name in imports(code) if name == "kinobu.apps"}


def claudes(code: str) -> set[str]:
    """The words of Claude Code's that it has."""
    return {m.group() for text in strings(code) for m in CLAUDE.finditer(text)}


def strangers(tools: tuple, page: str) -> list[str]:
    """The tools with no row in the table, or with another level there."""
    rows = {name: int(level) for name, level in ROW.findall(page)}
    return [tool.name for tool in tools if rows.get(tool.name) != tool.level]


class TestBorders(unittest.TestCase):
    """Each thing in its place, and the test itself sees one that is not."""

    def test_no_windows(self):
        """willow/ has no window in it, nor the apps'."""
        for file in WILLOW.glob("*.py"):
            self.assertEqual(windows(file.read_text()), set(), file.name)
        self.assertEqual(windows("from gi.repository import GLib, Gtk\nfrom kinobu.apps import theme, gate\nimport kinobu.apps.i18n"),
                         {"gi.repository.Gtk", "kinobu.apps.gate"})

    def test_claude_code(self):
        """What is Claude Code's own is in claude.py."""
        for file in (*WILLOW.glob("*.py"), *APPS.glob("willow*.py")):
            if file != WILLOW / "claude.py":
                self.assertEqual(claudes(file.read_text()), set(), file.name)
        self.assertEqual(claudes('"""A control_request."""\nsend({"type": "control_request"}, ["--tools", ""])'), {"control_request", "--tools"})
        self.assertGreater(len(claudes((WILLOW / "claude.py").read_text())), 20)

    def test_the_door(self):
        """Only shell.py knows the extension's name on the bus."""
        for file in (*WILLOW.glob("*.py"), *APPS.glob("willow*.py")):
            if file != WILLOW / "shell.py":
                self.assertNotIn("os.kinobu.Shell", file.read_text(), file.name)

    def test_tools(self):
        """Each tool has its row in plan.md, with its level."""
        page = (ROOT / "specs/willow/plan.md").read_text()
        self.assertEqual(strangers(TOOLS, page), [])
        self.assertEqual(strangers(TOOLS, page.replace("| `sound` |", "| `noise` |")), ["sound"])
        self.assertEqual(strangers(TOOLS, re.sub(r"(\| `undo` \|[^|]*\|) 2", r"\1 1", page)), ["undo"])
