"""What keeps Willow easy to change (specs/willow/plan.md, "Kept easy to change"): its borders, watched."""

import ast
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from kinobu.apps import theme
from kinobu.paths import Paths
from kinobu.willow import claude, memory, projects, server, settings, talk
from kinobu.willow.mind import TOOLS

from . import NOBODY, Reached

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
GUIDE = 250, 20, 15                                        # lines, methods and attributes of a class
OVER = re.compile(r"^\| `(\w+)` \| (\d+) lines, (\d+) methods, (\d+) attributes \|", re.M)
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


def called(node: ast.Call) -> str:
    """The last name of what is called: "Popen" of subprocess.Popen(…)."""
    return node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")


def programs(code: str) -> list[str]:
    """What it starts by itself and not by process.py, and what it waits for with no limit."""
    calls = [node for node in ast.walk(ast.parse(code)) if isinstance(node, ast.Call)]
    return [called(node) for node in calls if called(node) in ("Popen", "popen", "system", "spawn_async", "check_output", "call")
            and ast.unparse(node.func).startswith(("subprocess", "Popen", "os.", "GLib"))
            or ast.unparse(node.func) == "subprocess.run" and "timeout" not in {word.arg for word in node.keywords}]


def moments(code: str) -> list[str]:
    """The functions that write the moment of the talk, `self.state` or anybody's `talk.state`."""
    return [function.name for function in ast.walk(ast.parse(code)) if isinstance(function, ast.FunctionDef) for node in ast.walk(function)
            if isinstance(node, ast.Attribute) and node.attr == "state" and isinstance(node.ctx, ast.Store)
            and ast.unparse(node.value) in ("self", "talk", "self.talk")]


def sizes(code: str) -> dict[str, tuple[int, int, int]]:
    """Its classes: lines, methods and attributes of each one."""
    found = {}
    for one in ast.walk(ast.parse(code)):
        if isinstance(one, ast.ClassDef):
            own = {node.attr for node in ast.walk(one) if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)
                   and ast.unparse(node.value) == "self"}
            found[one.name] = one.end_lineno - one.lineno + 1, sum(isinstance(node, ast.FunctionDef) for node in one.body), len(own)
    return found


def too_big(classes: dict[str, tuple[int, int, int]], page: str) -> list[str]:
    """Those over the guide that the page does not explain, or that have grown over what it says of them."""
    allowed = {name: tuple(map(int, most)) for name, *most in OVER.findall(page)}
    return [name for name, size in classes.items() if any(is_ > most for is_, most in zip(size, allowed.get(name, GUIDE), strict=True))]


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

    def test_nothing_of_the_person(self):
        """No test reaches the settings, the memory nor the money of whoever runs it (tests/unit/__init__.py): one of them once left
        the author's Willow without its voice."""
        for place in (settings.CONFIG, memory.PLACE, claude.Spent.path(), server.folder(), claude.folder(), talk.folder(), theme.LOOK_FILE, Path.home()):
            self.assertTrue(Path(place).is_relative_to(NOBODY), place)
        self.assertEqual((claude.program(), projects.agent_path()), (None, None))
        self.assertEqual([os.environ.get(name) for name in ("DISPLAY", "WAYLAND_DISPLAY")], [None, None])

    def test_nothing_of_the_computer(self):
        """Nor its programs: one started Kinobu's own, and put the author's theme again."""
        for argv in (["sudo", "-n", "true"], [str(Paths.installed().command("kinobu")), "check"], ["/usr/bin/gsettings", "list-schemas"],
                     ["mkdir", "/nowhere/at-all"]):
            if shutil.which(argv[0]):
                with self.assertRaises(Reached, msg=argv):
                    subprocess.run(argv, check=False)

    def test_who_writes_the_moment(self):
        """The moment is worked out in one place, and nobody else says which one it is."""
        for file in (*WILLOW.glob("*.py"), *APPS.glob("willow*.py")):
            self.assertEqual(moments(file.read_text()), {"talk.py": ["__init__", "see"], "willow_orb.py": ["__init__"]}.get(file.name, []), file.name)
        self.assertEqual(moments("def happens(self):\n    self.talk.state, x = 'paused', 1\ndef told(self):\n    return self.state"), ["happens"])

    def test_programs(self):
        """What stays for a while is started in one place, that knows how to end it; what is waited for has a limit."""
        for file in (*WILLOW.glob("*.py"), *APPS.glob("willow*.py")):
            self.assertEqual(programs(file.read_text()), ["Popen"] if file.name == "process.py" else [], file.name)
        self.assertEqual(programs("subprocess.run(x)\nsubprocess.run(x, timeout=3)\nsubprocess.Popen(x)\nprocess.start(x)"), ["run", "Popen"])

    def test_sizes(self):
        """A class has one subject. One over the guide has its reason in plan.md, and does not go on growing."""
        page = (ROOT / "specs/willow-inside/plan.md").read_text()
        classes = {}
        for file in (*WILLOW.glob("*.py"), *APPS.glob("willow*.py")):
            classes |= sizes(file.read_text())
        self.assertEqual(too_big(classes, page), [])
        self.assertEqual(sizes("class A:\n    def a(self):\n        self.b = self.c = 1\n        x.d = 1"), {"A": (4, 1, 2)})
        self.assertEqual(too_big({"A": (251, 1, 1), "B": (251, 1, 1), "C": (252, 1, 1), "D": (250, 20, 15)},
                                 "| `B` | 251 lines, 1 methods, 1 attributes | x |\n| `C` | 251 lines, 1 methods, 1 attributes | x |"), ["A", "C"])

    def test_tools(self):
        """Each tool has its row in plan.md, with its level."""
        page = (ROOT / "specs/willow/plan.md").read_text()
        self.assertEqual(strangers(TOOLS, page), [])
        self.assertEqual(strangers(TOOLS, page.replace("| `sound` |", "| `noise` |")), ["sound"])
        self.assertEqual(strangers(TOOLS, re.sub(r"(\| `undo` \|[^|]*\|) 2", r"\1 1", page)), ["undo"])
