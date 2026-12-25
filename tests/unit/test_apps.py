"""Kinobu's apps and commands: the theme engine, Willow's helpers, kinobu-do, kinobu-launch, the texts.
Nothing here touches the desktop: themes are applied in test_desktop.py, on a private session."""

import ast
import contextlib
import http.server
import io
import itertools
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import types
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import ClassVar
from unittest import mock

from kinobu import run as launcher
from kinobu import sheet
from kinobu.apps import shellext, wallhaven
from kinobu.apps.i18n import texts
from kinobu.blocks import own, shortcuts
from kinobu.paths import ROOT, files_dir
from kinobu.tools import do, launch
from tests.unit.engine import PARTS, fresh, loaded

theme = loaded()
RUN = [sys.executable, "-I", "-X", "utf8", str(ROOT / "src" / "kinobu" / "run.py")]
I18N = files_dir() / "i18n"


def run_tool(*argv: str, home: str | None = None) -> subprocess.CompletedProcess:
    """A tool through run.py, as the wrappers start it (a home of its own when given)."""
    env = {**os.environ, "DCONF_PROFILE": "/nonexistent", "KINOBU_NO_DOWNLOAD": "1"}
    if home:
        env["HOME"] = home
    return subprocess.run([*RUN, *argv], capture_output=True, text=True, check=False, env=env, timeout=60)


class TestThemes(unittest.TestCase):
    """The factory themes and the user's own (in a temp home, never applied here)."""

    def test_factory_themes_valid(self):
        """Every factory theme is valid and reads well (contrast)."""
        self.assertEqual(run_tool("theme", "validate", "--strict").returncode, 0)

    def test_its_parts(self):
        """No window in the engine, and none of its parts asks for one that is below it."""
        above = {"left", "shellcss"}
        for part in PARTS:
            tree = ast.parse((ROOT / f"src/kinobu/look/{part}.py").read_text())
            brought = [(node.module, {one.name for one in node.names}) for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
            for module, names in brought:
                if module.startswith("kinobu.look"):
                    self.assertLessEqual({module.removeprefix("kinobu.look.")} if module != "kinobu.look" else names, above, part)
                self.assertFalse(names & {"Gtk", "Gdk", "Adw"}, part)
            above.add(part)

    def test_terminal_colours_read(self):
        """Every palette's terminal colours read on its background (4.5)."""
        bad = []
        for tid in theme.theme_ids():
            loaded = theme.load(tid)
            for pid in loaded["palettes"]:
                colours = theme.terminal_colours(loaded, pid)
                bad += [f"{tid}/{pid} {c}" for c, v in colours.items()
                        if c in theme.ANSI_TEXT and theme.contrast(v, colours["Background"]) < 4.5]
        self.assertEqual(bad, [])

    def test_stylesheets(self):
        """GTK 3 gets only colours it reads; a palette and its pair share one stylesheet."""
        gtk3 = run_tool("theme", "css", "kinobu", "--gtk3").stdout
        self.assertNotRegex(gtk3, r"rgba?\([0-9.]+ [0-9.]+ [0-9.]+")
        self.assertGreaterEqual(run_tool("theme", "css", "kinobu").stdout.count("prefers-color-scheme"), 3)

    def test_wallpapers_and_descriptions(self):
        """Every factory theme has four Wallhaven wallpapers and a description in every language."""
        texts = [json.loads(f.read_text())["seasons"] for f in I18N.glob("*.json")]
        for tid in theme.theme_ids():
            if not (files_dir() / "themes" / tid).is_dir():
                continue
            self.assertEqual(len(theme.theme_wallhaven(theme.load(tid), "dark")), 4, tid)
            self.assertTrue(all(f"theme.{tid}" in s for s in texts), tid)

    def test_own_themes(self):
        """A copy is the user's own, its colours change, factory themes and unreadable text are refused."""
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        own = Path(home, ".config/kinobu/themes")
        run_tool("theme", "new", "Mí Otoño", "--from", "kinobu", home=home)
        run_tool("theme", "new", "Mí Otoño", "--from", "nord", home=home)
        run_tool("theme", "colour", "mi-otono", "forest", "accent=#5e81ac", "background=#2A2421", home=home)
        text = (own / "mi-otono/theme.toml").read_text()
        self.assertIn('name = "Mí Otoño"', text)
        self.assertTrue((own / "mi-otono-2/theme.toml").is_file())
        forest = text.split("[palettes.forest]")[1].split("[palettes.night]")[0]
        self.assertIn('accent = "#5E81AC"', forest)
        self.assertIn('gnome_accent = "slate"', text)
        self.assertEqual(run_tool("theme", "validate", "mi-otono", home=home).returncode, 0)
        refused = run_tool("theme", "colour", "kinobu", "forest", "accent=#000000", home=home)
        self.assertIn("make your own copy first", refused.stdout + refused.stderr)
        unreadable = run_tool("theme", "colour", "mi-otono", "forest", "foreground=#2A2421", home=home)
        self.assertIn("hard to read", unreadable.stdout + unreadable.stderr)
        run_tool("theme", "buttons", "mi-otono", "left", home=home)
        self.assertIn('button_layout = "close,minimize,maximize:appmenu"', (own / "mi-otono/theme.toml").read_text())
        run_tool("theme", "delete", "mi-otono-2", home=home)
        self.assertTrue(Path(home, ".local/share/Trash/files/mi-otono-2").is_dir())

    def test_wallhaven_search(self):
        """Every category, safe and wide pictures are asked for and kept."""
        asked = []

        def fake(url):
            asked.append(url)
            items = [{"id": "aaa111", "purity": "sfw", "path": "https://w.wallhaven.cc/full/aa/wallhaven-aaa111.jpg",
                      "thumbs": {"large": "https://th.wallhaven.cc/lg/aa/aaa111.jpg"}, "resolution": "3840x2160"},
                     {"id": "bbb222", "purity": "sketchy", "path": "https://w.wallhaven.cc/full/bb/wallhaven-bbb222.jpg"},
                     {"id": "ccc333", "purity": "sfw", "path": "http://example.com/x.jpg"}]
            meta = {"current_page": 1, "last_page": 3, "seed": "AbC123"}
            return json.dumps({"data": items, "meta": meta}).encode(), "application/json"

        with mock.patch.object(wallhaven, "_get", fake):
            found, nxt = wallhaven.search("forest", "relevance", colour="#336600", atleast="2560x1440")
            for part in ("purity=100", "categories=111", "ratios=landscape", "q=forest", "colors=336600",
                         "atleast=2560x1440"):
                self.assertIn(part, asked[0])
            self.assertEqual(([p["id"] for p in found], nxt), (["aaa111"], (2, "AbC123")))
            wallhaven.search(colour="notacolour", seed="x; rm")
            self.assertNotIn("colors", asked[1])
            self.assertNotIn("seed", asked[1])


class Wall(http.server.BaseHTTPRequestHandler):
    """Wallhaven as the test wants it: what each address gives (`gives`, by the beginning of its path)."""

    gives: ClassVar[dict] = {}

    def do_GET(self):  # noqa: N802 - the server's own name
        """A status, a body, how long it says that it is, and where it sends."""
        found = next((value for path, value in self.gives.items() if self.path.startswith(path)), (404, b""))
        status, body, *rest = found
        self.send_response(status)
        self.send_header("Content-Length", str(rest[0] if rest else len(body)))
        self.send_header("Content-Type", "image/png" if body.startswith(b"PNG") else "application/json")
        if len(rest) > 1:
            self.send_header("Location", rest[1])
        self.end_headers()
        with contextlib.suppress(OSError):
            self.wfile.write(body)

    def log_message(self, *_args):
        """Quiet."""


class TestWallhaven(unittest.TestCase):
    """What Wallhaven may answer, and what the connection may do: one kind of error, with its words, and nothing left halfway."""

    def setUp(self):
        """A site of the test's own, and folders of its own."""
        server = http.server.ThreadingHTTPServer(("localhost", 0), Wall)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.site, folder = f"http://localhost:{server.server_port}/", tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = f"{self.site}full/aaa111.png"
        self.item = {"id": "aaa111", "purity": "sfw", "path": self.path, "thumbs": {"large": f"{self.site}small.png"}}
        Wall.gives = {"/api/w/": (200, json.dumps({"data": self.item}).encode()), "/full": (200, b"PNG" * 1000)}
        for name, value in (("SAFE", self.site), ("API", f"{self.site}api"), ("CACHE", str(self.folder / "cache")), ("MOST", 100_000)):
            patch = mock.patch.object(wallhaven, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def fails(self, key, what, *args):
        """It says so with those words."""
        with self.assertRaises(wallhaven.WallhavenError) as error:
            what(*args)
        self.assertEqual(error.exception.key, key)
        for language in ("en", "es"):
            self.assertIn(key, texts("seasons", language))

    def test_the_answers(self):
        """Whatever they are: an error, or only the pictures that can be shown."""
        whole = json.dumps({"data": [self.item], "meta": {"current_page": 1, "last_page": 2, "seed": None}}).encode()
        for key, *given in (("wh_offline", 200, whole, len(whole) + 5), ("wh_busy", 429, b""), ("wh_odd", 500, b""), ("wh_odd", 200, b"<html>"),
                            ("wh_odd", 200, b"[]"), ("wh_odd", 200, b'{"data": ["x"]}'), ("wh_odd", 200, b'{"data": 3}'), ("wh_odd", 200, b"x" * 200_000),
                            ("wh_odd", 200, b'{"data": [], "meta": {"last_page": "x"}}'), ("wh_odd", 302, b"", 0, "http://127.0.0.1:9/"),
                            ("wh_odd", 200, json.dumps({"data": [self.item | {"thumbs": "x"}]}).encode())):
            with self.subTest(given=given[1][:40]):
                Wall.gives = {"/api/search": tuple(given)}
                self.fails(key, wallhaven.search)
        Wall.gives = {"/api/search": (200, whole)}
        found, after = wallhaven.search()
        self.assertEqual((found[0]["thumb"], after), (f"{self.site}small.png", (2, "")))
        for change in ({"path": "http://example.org/x.jpg"}, {"purity": "sketchy"}, {"id": "../../x"}, {"path": None}):
            Wall.gives = {"/api/search": (200, json.dumps({"data": [self.item | change]}).encode())}
            self.assertEqual(wallhaven.search()[0], [], change)

    def test_a_theme_with_no_connection(self):
        """A picture that is cut in the middle leaves the theme without it, and nothing in its folder; the next time it comes."""
        with mock.patch.object(theme, "WALLPAPERS_DIR", str(self.folder)), mock.patch.object(theme, "theme_wallhaven", lambda *_: ["aaa111"]), \
                mock.patch.dict(os.environ, KINOBU_NO_DOWNLOAD=""):
            (self.folder / "wallhaven-aaa111.png").touch()                 # a power cut
            Wall.gives["/full"] = (200, b"PNG", 3000)
            self.assertEqual(len(theme.fetch_wallpapers(["aaa111"])), 1)
            self.assertEqual([one.stat().st_size for one in self.folder.iterdir()], [0])
            Wall.gives["/full"] = (200, b"PNG" * 1000)
            self.assertEqual((theme.fetch_wallpapers(["aaa111"]), theme.wallhaven_file("aaa111")), ([], str(self.folder / "wallhaven-aaa111.png")))

    def test_through_a_proxy(self):
        """The one that GNOME's Settings say, as in a school; without one, or with one that is not understood, as it is."""
        from gi.repository import Gio
        for said, wanted in ((["http://proxy.example:3128", "direct://"], [{"https": "http://proxy.example:3128"}]), (["direct://"], []), (["socks5://x:1"], [])):
            with mock.patch.object(Gio.ProxyResolver, "get_default", lambda said=said: mock.Mock(lookup=lambda _url, _stop: said)):
                self.assertEqual([one.proxies for one in wallhaven.through("https://wallhaven.cc/x")], wanted)

    def test_the_pictures(self):
        """What was looked at is not asked for again; what is no picture is not kept; a disk that is full is told."""
        found = wallhaven.picture("aaa111")
        seen = Path(wallhaven.full(found))
        Wall.gives = {}
        self.assertEqual(Path(wallhaven.download(found, str(self.folder / "mine"))).read_bytes(), seen.read_bytes())
        self.fails("wh_odd", wallhaven.thumbnail, found)
        self.fails("wh_odd", wallhaven.picture, "../x")
        Wall.gives = {"/small": (200, b"PNG")}
        with mock.patch.object(os, "fsync", side_effect=OSError(28, "No space left on device")):
            self.fails("wh_unsaved", wallhaven.thumbnail, found)
        self.assertEqual(list(self.folder.rglob("*.new")), [])
        os.utime(seen, (0, 0))
        wallhaven.thumbnail(found)
        wallhaven.tidy()
        self.assertEqual([one.name for one in (self.folder / "cache").rglob("*.*")], ["aaa111.jpg"])


SHEET = """
/* GNOME's, cut down */
.popup-menu-content, .osd-window { background-color: #36363a; border-radius: 20px; padding: 6px; }
.message { color: white; background-color: #54545a; box-shadow: 0 1px 2px rgba(0, 0, 0, 0.2); }
.button.default { color: white; background-color: -st-accent-color; }
.popup-menu-item { background-color: transparent; }
.message .warning { color: #c7162b; }
#panel .panel-button, .login-dialog .button { color: rgba(255, 255, 255, 0.5); }
.calendar .calendar-day, .icon-button.flat { background-color: #36363a; color: white; }
"""


class TestShellCss(unittest.TestCase):
    """GNOME's panels in the theme's colours: only colours, only its panels."""

    COLOURS = {"background": "#101820", "foreground": "#E0E8F0", "accent": "#A7C080", "accent_fg": "#000000"}

    def test_recoloured(self):
        """Greys become steps between the theme's background and text; the rest stays."""
        from kinobu.look import shellcss
        done = dict(shellcss.rules(shellcss.recolour(SHEET, self.COLOURS)))
        self.assertEqual(done[".popup-menu-content"], [("background-color", "#101820")])     # and no size
        message = dict(done[".message"])
        self.assertEqual(message["color"], "#e0e8f0")
        self.assertGreater(int(message["background-color"][1:3], 16), 0x10)                  # a lighter surface
        self.assertIn("rgba(0, 0, 0, 0.2)", message["box-shadow"])                           # a shadow is a shadow
        self.assertEqual(dict(done[".button.default"]), {"color": "#000000", "background-color": "#A7C080"})
        self.assertEqual(done[".popup-menu-item"], [("background-color", "transparent")])
        self.assertEqual(dict(done[".calendar .calendar-day, .icon-button.flat"])["background-color"], "transparent")
        self.assertEqual(done[".message .warning"], [("color", "#c7162b")])
        self.assertEqual(done["#panel .panel-button"], [("color", "rgba(224, 232, 240, 0.5)")])   # not the login's

    def test_blur_keeps_the_theme(self):
        """Blur my Shell is told to keep the theme's buttons while the panels take the theme's colours."""
        popup = mock.Mock()
        with mock.patch.object(theme, "extension_settings", return_value=popup):
            theme.blur_keeps_theme(True)
            popup.set_boolean.assert_called_once_with("preserve-shell-theme", True)
            theme.blur_keeps_theme(False)
            popup.reset.assert_called_once_with("preserve-shell-theme")
        with mock.patch.object(theme, "extension_settings", return_value=None):
            theme.blur_keeps_theme(True)                                        # not installed: nothing to do

    def test_folders_can_be_read(self):
        """The folders that Blur my Shell leaves in its light style follow the theme, once: any other choice, and a later one, stays."""
        base = "org.gnome.shell.extensions.blur-my-shell"
        name = "/org/gnome/shell/extensions/blur-my-shell/appfolder/style-dialogs"
        reset, old = [mock.call.reset("style-dialogs")], [mock.call.set_int("style-dialogs", 1)]
        for version, style, before, done in ((15, 0, {}, reset), (12, 0, {}, reset), (15, 1, {}, []), (15, None, {}, []),
                                             (4, None, {}, old), (4, 3, {}, []), (15, 0, {name: "by itself"}, [])):
            with self.subTest(version=version, style=style, before=before):
                blur, folders, left = mock.Mock(), mock.Mock(), mock.Mock(before=before, now=dict(before))
                blur.get_int.return_value = version
                folders.get_int.return_value, folders.get_user_value.return_value = 2 if style is None else style, style
                folders.props.path = name.rpartition("/")[0] + "/"
                with mock.patch.object(theme, "extension_settings", side_effect=lambda _, one, b=blur, f=folders: {
                        base: b, f"{base}.appfolder": f}[one]):
                    theme.folders_can_be_read(left)
                self.assertEqual([one for one in folders.mock_calls if one[0] in ("reset", "set_int")], done)
                self.assertEqual(left.now, {name: "by itself"})
        with mock.patch.object(theme, "extension_settings", return_value=None):
            theme.folders_can_be_read(mock.Mock(before={}))                     # not installed: nothing to do

    def test_unknown_sheet(self):
        """A style sheet it does not know gives nothing: GNOME's look stays whole."""
        from kinobu.look import shellcss
        self.assertEqual(shellcss.recolour(".other { color: white; }", self.COLOURS), "")
        self.assertEqual(shellcss.recolour("", self.COLOURS), "")

    def test_text_reads(self):
        """Every factory palette keeps its text readable on GNOME's lightest surfaces."""
        from kinobu.look import shellcss
        for dark in (True, False):
            sheet = shellcss.installed(dark)
            if not sheet:
                self.skipTest("not Ubuntu's GNOME Shell")
            for tid in theme.theme_ids():
                loaded = theme.load(tid)
                for pid in loaded["palettes"]:
                    colours = theme.colours_for(loaded, pid)
                    for selector, pairs in shellcss.rules(shellcss.recolour(sheet, colours)):
                        value = dict(pairs).get("background-color", "")
                        if selector.split(", ")[0] in (".popup-menu-content", ".message", ".quick-toggle") and value[:1] == "#":
                            self.assertGreaterEqual(theme.contrast(colours["foreground"], value), 4.0, f"{tid}/{pid} {selector}")


class TestLook(unittest.TestCase):
    """look.toml, the person's choices."""

    def test_keys_of_a_newer_kinobu(self):
        """After `kinobu rollback` what this version does not know is kept, also when the look is written again."""
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "look.toml"
            file.write_text('theme = "nord"\nfuture = "a \\"b\\""\nmany = ["x", "y"]\nnumber = 3\non = true\n')
            with mock.patch.object(theme, "LOOK_FILE", str(file)):
                for _ in range(2):
                    theme.write_look({**theme.read_look(), "icons": "Papirus"})
                look = theme.read_look()
            data = tomllib.loads(file.read_text())
        self.assertEqual((look["theme"], look["icons"]), ("nord", "Papirus"))
        self.assertEqual([data[k] for k in ("future", "many", "number", "on")], ['a "b"', ["x", "y"], 3, True])

    def test_any_sign(self):
        """A picture may be called anything: what is written can always be read again."""
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(theme, "LOOK_FILE", f"{folder}/look.toml"):
            for sign in (*map(chr, range(1, 256)), "\u2028", "\u202e", "\ufeff", "\U0010ffff"):
                path = f"/home/ana/a{sign}b.jpg"
                theme.write_look({**theme.read_look(), "theme": "nord", "wallpapers": [path]})
                self.assertEqual((theme.read_look()["wallpapers"], theme.read_look()["theme"]), ([path], "nord"), ascii(sign))
        self.assertEqual(tomllib.loads(theme.set_top_key('name = "x"\n[palettes.a]\n', "name", 'a\x7f"\\\n'))["name"], 'a\x7f"\\\n')


def png(shade=0):
    """A picture of a few dots, as GNOME can draw it."""
    piece = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))  # noqa: E731
    return (b"\x89PNG\r\n\x1a\n" + piece(b"IHDR", struct.pack(">2I5B", 8, 8, 8, 0, 0, 0, 0)) +
            piece(b"IDAT", zlib.compress(bytes([0, *[shade] * 8]) * 8)) + piece(b"IEND", b""))


class InAnotherHome(unittest.TestCase):
    """The theme engine in a home of nobody's, with no GNOME behind it."""

    def setUp(self):
        """The home, its pictures, and a disk that comes and goes."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home, self.disk = Path(folder.name, "home"), Path(folder.name, "disk")
        for one in (self.home / "Pictures", self.disk):
            one.mkdir(parents=True)
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home), "KINOBU_NO_DOWNLOAD": "1"})
        patch.start()
        self.addCleanup(patch.stop)
        self.engine = fresh()
        self.engine.settings = lambda _schema: None
        self.engine.extension_settings = lambda *_place: None
        self.engine.PASSING = (f"{self.disk}/",)


class TestTheirThemes(InAnotherHome):
    """A theme of the person's that is not right, or is made half way, stops nothing."""

    GOOD = (files_dir() / "themes/nord/theme.toml").read_text()

    def own(self, text, name="mine"):
        """A theme of theirs, written by hand."""
        file = Path(self.engine.USER_THEMES, os.fsdecode(name)) / "theme.toml"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text if isinstance(text, bytes) else text.encode())
        return file

    def said(self, *args):
        """What the command says, and how it ends."""
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
            code = self.engine.main(list(args))
        return code, out.getvalue()

    def test_not_right(self):
        """It is left out of the list, with the reason said, and the rest are there; it cannot be put on, and nothing changes."""
        self.engine.apply("kinobu")
        ways = {'accent = "#88C0D0"\n': "", 'name = "Nord"': "name = 3", 'gnome_accent = "blue"': 'gnome_accent = "violet"',
                'intensity = 0.7': 'intensity = "a lot"', 'icons = "Papirus"': "icons = { dark = 3 }",
                "[palettes.polar-night]": "[palettes]\nodd = 1\n[palettes.polar-night]", 'terminal = "nord" ': "terminal = 5 ",
                'mode = "dark"': 'mode = "night"', 'button_layout = "': 'headerbar = "red"\nbutton_layout = 4 # "',
                'muted = "#ABB4C4"': 'muted = "#ABB4C4"\nterminal_background = "dark"', "wallpapers = [": "wallpapers = [1, ",
                'author = "': 'interface_font = "Inter 500"\nauthor = "', 'name = "Polar Night"': 'name = "Polar Night"\nmonospace_font = "Mono 1"',
                'description = "': 'description = "\\u001b[2J', 'terminal = "nord"': 'terminal = "nord\\u0000"', "\nintensity = 0": "\nintensity = 40",
                "[palettes.snow-storm]": '[palettes."snow\\nstorm"]'}
        for good, wrong in ways.items():
            self.assertIn(good, self.GOOD)
            self.own(self.GOOD.replace(good, wrong, 1))
            with self.subTest(wrong or good):
                shown = [one for one in self.engine.load_all() if one["id"] == "mine"]
                self.assertEqual(bool(shown), "violet" in wrong)         # it can be drawn, and says why it cannot be put on
                code, listed = self.said("list")
                self.assertEqual((code, listed.count("mine"), "● kinobu" in listed, "nord" in listed), (0, 1, True, True))
                with self.assertRaisesRegex(self.engine.ThemeError, "mine"):
                    self.engine.apply("mine")
                self.assertEqual((self.said("validate", "mine")[0], self.engine.current()[0]), (1, "kinobu"))
        for odd in (b'name = "ni\xf1o"\n', b"", b"\xff\xfe"):
            self.own(odd)
            self.assertEqual((self.said("list")[0], self.said("set", "mine")[0]), (0, 1))
        self.own(self.GOOD, "cl\x1b[2Jear")
        self.assertNotIn("\x1b", self.said("list")[1])
        self.own(self.GOOD)
        self.own(self.GOOD, "My Theme")
        self.assertEqual((self.said("set", "My Theme")[0], self.said("current")[1]), (0, "My Theme\tpolar-night\tdark\n"))
        shutil.rmtree(Path(self.engine.USER_THEMES, "My Theme"))
        self.own(self.GOOD, b"ni\xf1o")             # a folder whose name cannot be written
        self.assertEqual([one["id"] for one in self.engine.load_all() if one["own"]], ["mine"])
        self.assertEqual(self.said("set", "mine")[0], 0)

    def test_a_name_for_a_comment(self):
        """What a theme is called stays in the comments of the style sheets."""
        self.own(self.GOOD.replace('name = "Nord"', 'name = "a */ window { color: red; } /*"').replace('name = "Polar Night"', 'name = "*/ b {}"'))
        loaded = self.engine.load("mine")
        for css in (self.engine.gtk4_css(loaded, "polar-night"), self.engine.gtk3_css(loaded, "polar-night")):
            rules = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
            self.assertNotIn("color: red", rules)
            self.assertNotIn("b {}", rules)

    def test_a_copy_cut_half_way(self):
        """A copy that could not be written leaves nothing, and what another one left does not take its name for ever."""
        with mock.patch.object(self.engine.whole, "write", side_effect=OSError(28, "No space left on device")), \
                self.assertRaises((OSError, self.engine.ThemeError)):
            self.engine.new_theme("nord", "Mine")
        self.assertEqual(self.engine.files_in(self.engine.USER_THEMES), [])
        Path(self.engine.USER_THEMES, "mine/backgrounds").mkdir(parents=True)
        made = self.engine.new_theme("nord", "Mine")
        self.assertEqual((self.engine.load(made)["name"], made), ("Mine", "mine-2"))

    def test_a_copy_of_any(self):
        """With its comments, also when nothing is over its first table; and of its folder of pictures, only the pictures."""
        letter, photo = self.home / "letter.txt", self.home / "photo.png"
        letter.write_text("private")
        photo.write_bytes(png())
        source = self.own(self.GOOD.replace('button_layout = "appmenu:minimize,maximize,close"', "button_layout = 'close:'   # mine")
                          .replace('description = "', 'description = """\nOne\nand "two"."""   # of two lines\n# "'), "from")
        for name, to in (("a.png", photo), ("b.png", letter), ("more", self.home), ("c.txt", letter)):
            (source.parent / "backgrounds").mkdir(exist_ok=True)
            (source.parent / "backgrounds" / name).symlink_to(to)
        copy = Path(self.engine.USER_THEMES, self.engine.new_theme("from", "Copy", "Mine"))
        self.assertEqual([(one.name, one.is_symlink()) for one in (copy / "backgrounds").iterdir()], [("a.png", False)])
        text = (copy / "theme.toml").read_text()
        self.assertIn('description = "Mine"   # of two lines\n', text)
        self.engine.set_buttons("copy", "left")
        self.assertIn('button_layout = "close,minimize,maximize:appmenu"   # mine\n', (copy / "theme.toml").read_text())
        palettes = self.GOOD[self.GOOD.index("[palettes.polar-night]"):]
        for bare in (palettes, f"# a comment\n\n{palettes}"):
            self.own(bare, "bare")
            made = self.engine.load(self.engine.new_theme("bare", "One more"))
            self.assertEqual((made["name"], len(made["palettes"])), ("One more", 4))
            shutil.rmtree(made["path"])

    def test_all_or_nothing(self):
        """Several palettes and the side of the buttons, saved at once; when one cannot be, none is. What is deleted leaves the terminal's list."""
        file = self.own(self.GOOD)
        before = file.read_text()
        with self.assertRaisesRegex(self.engine.ThemeError, "hard to read"):
            self.engine.change_theme("mine", {"polar-night": {"accent": "#88AAFF"}, "snow-storm": {"foreground": "#FFFFFF"}}, "left")
        self.assertEqual(file.read_text(), before)
        self.engine.change_theme("mine", {"polar-night": {"accent": "#88AAFF"}, "snow-storm": {"accent": "#3B5B8A"}}, "left")
        made = self.engine.load("mine")
        self.assertEqual((made["palettes"]["polar-night"]["accent"], made["palettes"]["snow-storm"]["accent"], self.engine.button_side(made)),
                         ("#88AAFF", "#3B5B8A", "left"))

    def test_said_in_their_language(self):
        """Each sentence of the engine is in every language, with the same holes; and the engine has each one that it says."""
        source = "".join(file.read_text() for file in (ROOT / "src/kinobu/look").glob("*.py"))
        self.assertEqual(set(re.findall(r'say\("(\w+)"', source)), set(self.engine.SENTENCES))
        for file in I18N.glob("*.json"):
            said = json.loads(file.read_text())["look"]
            self.assertEqual({key: set(re.findall(r"{(\w+)}", text)) for key, text in said.items()},
                             {key: set(re.findall(r"{(\w+)}", text)) for key, text in self.engine.SENTENCES.items()}, file.name)

    def test_written_by_hand(self):
        """A palette is found whatever way it is written; what cannot be changed is said, and the file is as it was."""
        for header in ("[palettes.polar-night]  # mine", '[palettes."polar-night"]', " [ palettes . polar-night ]"):
            file = self.own(self.GOOD.replace("[palettes.polar-night]", header))
            self.engine.set_colours("mine", "polar-night", {"accent": "#5e81ac", "warning": "#EBCB8B"})
            table = tomllib.loads(file.read_text())["palettes"]["polar-night"]
            self.assertEqual((table["accent"], table["gnome_accent"], table["name"]), ("#5E81AC", "slate", "Polar Night"), header)
        text = re.sub(r"\[palettes\.polar-night\]\n(.*?)\n\n", lambda m: "", self.GOOD, flags=re.S)
        table = tomllib.loads(self.GOOD)["palettes"]["polar-night"]
        inline = "palettes.polar-night = { " + ", ".join(f"{k} = {json.dumps(v)}" for k, v in table.items()) + " }\n"
        file = self.own(text.replace("# The palettes", inline + "# The palettes"))
        before = file.read_text()
        with self.assertRaisesRegex(self.engine.ThemeError, "theme.toml"):
            self.engine.set_colours("mine", "polar-night", {"accent": "#5E81AC"})
        self.assertEqual(file.read_text(), before)
        self.own(self.GOOD)
        self.assertEqual(self.said("colour", "mine", "polar-night", "accent", "#5E81AC")[0], 1)

    def test_odd_names(self):
        """A pack or a font whose name cannot be written is left out, and the rest are there."""
        icons = self.home / ".local/share/icons"
        for name in (b"Good", b"ni\xf1o"):
            folder = icons / os.fsdecode(name)
            (folder / "cursors").mkdir(parents=True)
            (folder / "index.theme").write_text("[Icon Theme]\nName=Good\nDirectories=16\n")
        self.assertIn(("Good", "Good"), self.engine.icon_families())
        self.assertEqual([name for name, _ in (*self.engine.icon_families(), *self.engine.cursor_themes()) if "\udcf1" in name], [])
        fonts = subprocess.CompletedProcess([], 0, "Inter\nni\udcf1o\n".encode(errors="surrogateescape"))
        with mock.patch.object(self.engine.subprocess, "run", lambda *_a, **k: subprocess.CompletedProcess(
                [], 0, fonts.stdout.decode(errors=k.get("errors", "strict")) if k.get("text") else fonts.stdout)):
            self.assertIn("Inter", self.engine.font_families())


class TestCutWhileItIsPutOn(InAnotherHome):
    """A theme that is put on half way: nothing is left off, nor behind, and who comes next finishes it."""

    def test_the_next_one_knows(self):
        """There is a mark while it is put on: it goes at the end. What is finished is what was chosen, not the theme of before."""
        told, mark = [], Path(self.engine.APPLYING)
        with mock.patch.object(self.engine, "hang_wallpapers", lambda *_: told.append(mark.exists()) or []):
            with mock.patch.object(self.engine.Left, "save", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                self.engine.apply("nord")
            self.assertEqual((mark.exists(), self.engine.current()[0]), (True, "nord"))
            for _again in range(2):
                self.engine.apply("nord")
        self.assertEqual((told, mark.exists()), ([True] * 3, False))

    def test_which_mode_is_dressed(self):
        """It is written down at the end, for Kinobu's extension: that of the palette that was asked for, and of what is put on again, the one
        that GNOME is in."""
        with mock.patch.object(self.engine, "hang_wallpapers", lambda *_: []):
            for asked, now, written in ((("nord", None, "light"), "dark", "light"), ((), "dark", "dark"), ((), "light", "light"), (("nord", None, "dark"), "light", "dark")):
                with mock.patch.object(self.engine, "mode_now", lambda now=now: now):
                    self.engine.apply(*asked)
                self.assertEqual(Path(self.engine.MODE).read_text(), f"{written}\n")
            with mock.patch.object(self.engine, "dress_terminal", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                self.engine.apply("nord", mode="light")
        self.assertEqual(Path(self.engine.MODE).read_text(), "dark\n")

    def test_switched_while_it_is_dressed(self):
        """GNOME's switch pressed in the middle: all of it is of the mode that there was at the beginning, and that one is written down. The
        extension sees that it is not GNOME's any more."""
        dressed = []
        with mock.patch.object(self.engine, "hang_wallpapers", lambda *_: []), mock.patch.object(self.engine, "bring_wallpapers", list), \
                mock.patch.object(self.engine, "dress_gnome", lambda theme, seen, _use, now, _left: dressed.append((self.engine.mode_of(theme, seen), now)) or []):
            self.engine.apply("nord", mode="dark")
            dressed.clear()
            with mock.patch.object(self.engine, "mode_now", side_effect=["light", *["dark"] * 9]):
                self.engine.apply()
        self.assertEqual((dressed, Path(self.engine.MODE).read_text()), ([("light", "light")], "light\n"))

    def test_folders_in_colour(self):
        """A copy of Papirus' folders that was cut goes with the next one, whatever its colour is."""
        base, icons = self.home / "Papirus", self.home / ".local/share/icons"
        base.mkdir()
        links = {f"16x16/places/{one}.svg": f"/x/{one}.svg" for one in ("a", "b", "c")}
        real, made = os.symlink, []

        def cut(target, path):
            """The power goes at the second one."""
            if made:
                raise KeyboardInterrupt
            made.append(path)
            real(target, path)

        with mock.patch.object(self.engine, "find_dir", lambda *_: str(base)), \
                mock.patch.object(self.engine, "folder_links", lambda _base, colour: (links, {"16x16/places": {"Size": "16"}})):
            with mock.patch.object(os, "symlink", cut), self.assertRaises(KeyboardInterrupt):
                self.engine.coloured_folders("Papirus", "green")
            self.assertEqual([one.name for one in icons.iterdir()], ["Papirus-kinobu-green.new"])
            self.assertEqual(self.engine.coloured_folders("Papirus", "red"), "Papirus-kinobu-red")
            self.assertEqual([one.name for one in icons.iterdir()], ["Papirus-kinobu-red"])
            self.assertEqual(len(list((icons / "Papirus-kinobu-red/16x16/places").iterdir())), 3)


class Place:
    """Some settings of GNOME, in the way of Gio.Settings. A key that is not in them ends the program there."""

    def __init__(self, path, usual, **now):
        """`usual`: GNOME's own values."""
        self.usual, self.has, self.written = usual, dict(now), []
        self.props = types.SimpleNamespace(path=path, settings_schema=types.SimpleNamespace(has_key=usual.__contains__))

    def get_string(self, key):
        """What there is."""
        return self.has.get(key, self.usual[key])

    get_strv = get_string

    def get_user_value(self, key):
        """Only what somebody wrote."""
        return self.has.get(key)

    def get_default_value(self, key):
        """GNOME's own."""
        return types.SimpleNamespace(get_string=lambda: self.usual[key])

    def set_string(self, key, value):
        """It is written, and noted."""
        assert key in self.usual
        self.written.append(key)
        self.has[key] = value

    set_strv = set_string

    def reset(self, key):
        """Nobody's again."""
        self.has.pop(key, None)


class TestLeft(InAnotherHome):
    """What Kinobu left in GNOME's settings, and what the person has put in them since."""

    def put(self, place, value, again=True, picked=(), key="font"):
        """A look put on: what the setting has then."""
        left = self.engine.Left(self.engine.LEFT, again, picked)
        left.put(place, key, value)
        left.save()
        return place.get_string(key)

    def test_a_setting(self):
        """Another value is theirs, until another theme comes or that very thing is picked."""
        place = Place("/x/", {"font": "Sans", "theme": ""}, font="Mine")
        self.assertEqual(self.put(place, "A"), "A")                      # a Kinobu that did not write it down: as it was
        self.assertEqual(self.put(place, "B"), "B")
        place.set_string("font", "Mine")
        self.assertEqual([self.put(place, one) for one in ("C", None, "D")], ["Mine"] * 3)
        self.assertEqual(self.put(place, "E", picked={"font"}), "E")
        place.reset("font")                                              # GNOME's own is a choice too
        self.assertEqual(self.put(place, "E"), "Sans")
        self.assertEqual((self.put(place, "F", again=False), self.put(place, "G")), ("F", "G"))
        self.assertEqual((self.put(place, None), place.has), ("Sans", {}))
        place.set_string("theme", "Mine")                                # one that is new for Kinobu
        self.assertEqual(self.put(place, "T", key="theme"), "Mine")

    def test_a_list(self):
        """The wallpapers, place by place: also one that had nothing to be put in it when the theme came."""
        def each(there, values, again=True, picked=()):
            """The list, as it is written."""
            left = self.engine.Left(self.engine.LEFT, again, picked)
            now = left.each("list", there, values)
            left.save()
            return now
        self.assertEqual(each(["old"], ["a", "", ""], again=False), ["a", "", ""])
        self.assertEqual(each(["a", "", "mine"], ["a", "b", ""]), ["a", "b", "mine"])
        self.assertEqual(each(["a", "b", "mine"], ["c", "d", "e"]), ["c", "d", "mine"])
        self.assertEqual(each(["mine", "d", "mine"], ["f", "g", "h"], picked={2}), ["mine", "g", "h"])
        self.assertEqual(each(["mine", "g", "h"], ["i", "j", "k"], again=False), ["i", "j", "k"])
        self.assertEqual(each([["i", "x"], "j", "k"], ["l", "m", "n"]), [["i", "x"], "m", "n"])         # one by day and another by night
        for broken in ("", "[]", '{"list": 3}'):
            Path(self.engine.LEFT).write_text(broken)
            self.assertEqual(each(["x"], ["y"]), ["y"])

    def hanging(self, on):
        """The desktop and the lock screen of a GNOME, with Kinobu's extension running in it (`on`) or not; and what puts the four on."""
        pictures = [str(self.home / f"Pictures/{one}.png") for one in "abcd"]
        for one in pictures:
            Path(one).touch()
        back, lock = (Place(f"/{one}/", {**dict.fromkeys(("picture-uri", "picture-uri-dark"), "ubuntu"), "picture-options": way})
                      for one, way in (("back", "none"), ("lock", "scaled")))
        self.engine.settings = lambda schema: {"background": back, "screensaver": lock}.get(schema.split(".")[-1])
        self.engine.each_is_on = lambda: on

        def hang(again=True, picked=(), four=pictures):
            """Put on."""
            left = self.engine.Left(self.engine.LEFT, again, picked)
            self.engine.hang_wallpapers(four, left, True)
            left.save()
        return pictures, back, lock, hang

    def listed(self):
        """The list, as it is written."""
        return json.loads(Path(self.engine.LIST).read_text())

    def test_the_wallpapers(self):
        """Without the extension the first is everywhere, and what others put there of the list is not the person's; the fifth workspace's is."""
        pictures, back, lock, hang = self.hanging(False)
        hang()
        self.assertEqual(back.get_string("picture-options"), "none")            # the first update that writes notes: the colour is theirs
        for how in ({"picked": {"picture-uri", "picture-uri-dark", 0}}, {"again": False}):                      # until they put on one, or a theme
            back.set_string("picture-options", "none")
            hang(**how)
            self.assertEqual([one.get_string("picture-options") for one in (back, lock)], ["zoom", "scaled"])
        back.set_string("picture-options", "none")
        hang()
        self.assertEqual(back.get_string("picture-options"), "none")                                            # they want it so
        there = self.listed()["each"]
        self.assertEqual((len(there), there[0], there[4], back.get_string("picture-uri-dark"), lock.get_string("picture-uri")), (12, *[f"file://{pictures[0]}"] * 4))
        back.set_string("picture-uri", there[2])                         # the extension's, on the third one
        hang()
        self.assertEqual(back.get_string("picture-uri"), there[0])
        self.engine.write_list({"each": [*there[:4], "file:///mine.png", *there[5:]], "later": 1})
        pictures.reverse()
        hang()
        self.assertEqual((self.listed()["each"][3:6], self.listed()["later"]), ([f"file://{pictures[3]}", "file:///mine.png", f"file://{pictures[1]}"], 1))
        back.set_string("picture-uri", "file:///mine-too.png")           # chosen in GNOME, with the extension off
        hang()
        self.assertEqual(back.get_string("picture-uri"), "file:///mine-too.png")
        hang(again=False)
        self.assertEqual((back.get_string("picture-uri"), self.listed()["each"][4]), (f"file://{pictures[0]}", f"file://{pictures[0]}"))

    def test_with_the_extension(self):
        """It writes GNOME's own setting: from here it is not touched, and what it has there is not taken for the person's afterwards."""
        pictures, back, lock, hang = self.hanging(True)
        back.set_string("picture-uri", "file:///before.png")
        back.written.clear()
        hang(again=False)
        there = [f"file://{one}" for one in pictures]
        self.assertEqual((self.listed()["each"], back.written, back.get_string("picture-uri"), lock.get_string("picture-uri")),
                         (there * 3, ["picture-options"], "file:///before.png", there[0]))
        back.set_string("picture-uri", there[2])                         # it does
        self.engine.each_is_on = lambda: False
        pictures.reverse()
        hang()
        self.assertEqual(back.get_string("picture-uri"), there[3])
        self.assertEqual(self.engine.hang_wallpapers([""] * 4, self.engine.Left(self.engine.LEFT, True), False), [self.engine.say("no_wallpapers")])
        self.assertEqual(self.listed()["each"], there[::-1] * 3)         # a theme without any keeps them

    def test_a_pair_of_theirs(self):
        """One by day and another by night, chosen in GNOME: it stays whole until another theme, and it is the one of the mode in use."""
        pictures, back, _lock, hang = self.hanging(False)
        hang(again=False)
        pair, there = ["file:///day%20one.png", "file:///night.png"], self.listed()["each"]
        self.engine.write_list({"each": [pair, *there[1:]]})
        hang()
        self.assertEqual((self.listed()["each"][0], back.get_string("picture-uri"), back.get_string("picture-uri-dark")), (pair, *pair))
        settings, interface = self.engine.settings, Place("/interface/", {"color-scheme": "default"})
        self.engine.settings = lambda schema: interface if schema.endswith("interface") else settings(schema)
        self.engine.workspaces = lambda: 2
        self.assertEqual(self.engine.current_wallpapers(), ["/day one.png", pictures[1]])
        interface.set_string("color-scheme", "prefer-dark")
        self.assertEqual(self.engine.current_wallpapers(), ["/night.png", pictures[1]])
        hang(again=False)
        self.assertEqual(self.listed()["each"], there)

    def test_who_does_not_want_it(self):
        """One wallpaper everywhere, also after another theme; until they choose the one of a workspace."""
        for on in (True, False):
            pictures, back, _lock, hang = self.hanging(on)
            self.engine.write_list({"each": ["file:///old.png"], "off": True})
            Path(self.engine.LEFT).unlink(missing_ok=True)
            self.engine.workspaces = lambda: 2
            for how in ({}, {"again": False}, {"picked": {"icon-theme"}}):
                hang(**how)
                self.assertEqual((self.listed()["off"], back.get_string("picture-uri"), self.engine.each_wallpaper()), (True, f"file://{pictures[0]}", []))
                self.assertEqual(self.engine.current_wallpapers(), [pictures[0]] * 2)
            hang(picked={2})
            self.assertEqual((self.listed().get("off"), len(self.engine.each_wallpaper())), (None, 12))

    def test_a_list_that_is_not(self):
        """Missing, broken or of another kind: GNOME's own is the one that there is, and the next theme writes it well."""
        pictures, _back, _lock, hang = self.hanging(True)
        self.engine.workspaces = lambda: 2
        file = Path(self.engine.LIST)
        self.assertEqual(self.engine.current_wallpapers(), ["ubuntu", "ubuntu"])
        hang(four=[""] * 4)
        self.assertFalse(file.exists())                                  # nothing to be written
        for broken in ("", "{", "7", "[]", '{"each": 7}', '{"each": [7, null, ["a"], ["a", 1], {"a": 1}, []]}'):
            file.write_text(broken)
            self.assertEqual((self.engine.current_wallpapers(), set(self.engine.each_wallpaper()) - {""}), (["ubuntu", "ubuntu"], set()))
            hang()
            self.assertEqual(self.listed()["each"], [f"file://{one}" for one in pictures] * 3, broken)

    def test_whether_it_is_on(self):
        """The extension that is running has to have that part, and the one that it took after must not be running."""
        from gi.repository import Gio, GLib
        known = {}

        class Shell:
            """What GNOME Shell answers."""

            def call_sync(self, _name, _path, _interface, method, asked, *_more):
                """About an extension."""
                assert method == "GetExtensionInfo"
                if "fails" in known:
                    raise GLib.Error("nobody answers")
                return types.SimpleNamespace(unpack=lambda: (known.get(asked.unpack()[0], {}),))
        os.environ.pop("DCONF_PROFILE", None)
        ours, original = "shell@kinobu.os", "workspace-wallpapers@jonathan.aljl.eu"
        with mock.patch.object(Gio, "bus_get_sync", lambda *_: Shell()):
            for there, on in (({}, False), ({ours: {"state": 1.0}}, False), ({ours: {"state": 1.0, "wallpapers": True}}, True), ({"fails": 1}, False),
                              ({ours: {"state": 2.0, "wallpapers": True}}, False), ({ours: {"state": 1.0, "wallpapers": True}, original: {"state": 1.0}}, False),
                              ({ours: {"state": 1.0, "wallpapers": True}, original: {"state": 2.0}}, True)):
                known.clear()
                known.update(there)
                self.assertEqual(self.engine.each_is_on(), on, there)
            with mock.patch.dict(os.environ, {"DCONF_PROFILE": "/a/test"}):
                self.assertFalse(self.engine.each_is_on())

    def test_they_come_later(self):
        """The colours do not wait for the pictures, nor does anybody else; a pick of something else asks for none; a theme put on meanwhile
        is not given those of another one."""
        os.environ["KINOBU_NO_DOWNLOAD"] = ""                             # nothing is asked for: the download is ours
        asked, hung = [], []

        def slow(missing):
            """Wallhaven: while it answers, the look is in its place and free."""
            asked.append((self.engine.current()[0], len(missing), self.engine.pick(icons="Yaru")))
            if len(asked) == 2:
                self.engine.apply("gruvbox")
            for one in missing:
                Path(self.engine.WALLPAPERS_DIR).mkdir(parents=True, exist_ok=True)
                Path(self.engine.WALLPAPERS_DIR, f"wallhaven-{one}.jpg").write_text("x")
            return ["said"]
        self.engine.fetch_wallpapers = lambda missing: slow(missing) if missing else []
        self.engine.hang_wallpapers = lambda four, *_more: hung.append(sum(map(bool, four))) or []
        self.assertEqual(self.engine.apply("nord"), ["said"])
        self.assertEqual((asked, hung), ([("nord", 4, [])], [0, 0, 4]))
        self.engine.apply("macos", "dark")
        self.assertEqual((asked[1][0], self.engine.current()[0], hung[3:]), ("macos", "gruvbox", [0, 0, 0, 0, 4]))
        with self.engine.alone():
            self.engine.apply("catppuccin")
        self.assertEqual(len(asked), 3)                                   # who holds the look asks for them later


class TestPicked(InAnotherHome):
    """What the person picked is never lost."""

    def setUp(self):
        """With a theme in use."""
        super().setUp()
        self.look, self.copies = Path(self.engine.LOOK_FILE), Path(self.engine.WALLPAPERS_DIR)
        self.engine.apply("nord")

    def picture(self, name, folder=None, what=None):
        """A picture of theirs."""
        path = (folder or self.home / "Pictures") / os.fsdecode(name)
        path.write_bytes(png() if what is None else what)
        return str(path)

    def walls(self):
        """The four wallpapers of the look, as the file has them."""
        return tomllib.loads(self.look.read_text())["wallpapers"]

    def test_where_it_is(self):
        """A picture of the home folder is used where it is, whatever its name."""
        mine = self.picture("a #1 100%.png")
        self.engine.pick(wallpaper_everywhere=mine)
        self.assertEqual((self.walls(), self.copies.exists()), ([mine] * 4, False))

    def test_a_disk_that_goes(self):
        """One on a USB stick, or whose name cannot be written, is copied: once, and never over another one."""
        for name, folder in ((b"sea.jpg", self.disk), (b"ni\xf1o.jpg", None)):
            theirs = self.picture(name, folder)
            for _ in range(2):
                self.engine.pick(wallpaper=(1, theirs))
            copy = Path(self.walls()[1])
            self.assertEqual((copy.parent, copy.read_bytes(), copy.suffix), (self.copies, png(), ".jpg"), name)
        self.picture("sea.jpg", self.disk, png(9))
        self.engine.pick(wallpaper=(2, str(self.disk / "sea.jpg")))
        self.assertEqual([Path(one).read_bytes() for one in self.walls()[1:3]], [png(), png(9)])
        self.assertEqual(sorted(one.name for one in self.copies.iterdir()), ["ni_o.jpg", "sea-2.jpg", "sea.jpg"])

    def test_not_to_be_had(self):
        """A picture that is not there, or in a phone that is gone: it is said, and the look stays as it was."""
        self.engine.pick(icons="Papirus")
        before = self.look.read_text()
        for gone in ("mtp://a_phone/DCIM/1.jpg", str(self.home / "Pictures/no.jpg"), str(self.disk / "no.jpg"), str(self.home)):
            with self.assertRaises(self.engine.ThemeError, msg=gone):
                self.engine.pick(wallpaper=(0, gone))
            with self.assertRaises(self.engine.ThemeError, msg=gone):
                self.engine.pick_sound("login", gone)
            self.assertEqual(self.look.read_text(), before)

    def test_not_a_picture(self):
        """What GNOME cannot draw would leave the desktop of one plain colour: it is said, in the home folder or out of it."""
        before = self.look.read_text()
        for wrong in (b"PK\x03\x04 a letter", png()[:50], b""):
            for folder in (None, self.disk):
                with self.assertRaisesRegex(self.engine.ThemeError, "not a picture"):
                    self.engine.pick(wallpaper=(0, self.picture("letter.jpg", folder, wrong)))
        self.assertEqual((self.look.read_text(), self.copies.exists()), (before, False))

    def test_not_installed(self):
        """What there is not is refused, with the names that there are; a size that nobody can read, too."""
        self.engine.font_families = lambda: {"Sans", "Monospace"}
        before = self.look.read_text()
        for what, value, said in (("icons", "Nada", "called Nada: .*Yaru"), ("cursor", "Nada", "called Nada: .*Yaru"), ("interface_font", "Nada 11", "Nada is not"),
                                  *(("monospace_font", f"Monospace {size}", "from 6 to 32") for size in ("0", "500", "1.2.3"))):
            with self.assertRaisesRegex(self.engine.ThemeError, said):
                self.engine.pick(**{what: value})
        self.assertEqual(self.look.read_text(), before)
        self.engine.pick(interface_font="sans 11", monospace_font="Monospace", icons="", cursor="Yaru")
        self.look.write_text(self.look.read_text().replace('"sans 11"', '"Sans 500"'))
        place = Place("/x/", {"font-name": "Ubuntu", "document-font-name": "Ubuntu", "monospace-font-name": "Ubuntu"})
        left = self.engine.Left(self.engine.LEFT, False)
        notes = self.engine.set_fonts(place, {**self.engine.read_look()}, left)
        self.assertEqual((place.has, len(notes)), ({"monospace-font-name": "Monospace"}, 1))

    def test_fonts_by_their_names(self):
        """A dash in a name is a dash, and fontconfig's own names are always there."""
        run = lambda *_args, **_more: types.SimpleNamespace(stdout="Ubuntu-Mono\nNoto Sans,Noto Sans Black\n\n")  # noqa: E731
        with mock.patch.object(self.engine.subprocess, "run", run):
            self.assertEqual(self.engine.font_families(), {"Ubuntu-Mono", "Noto Sans", "Noto Sans Black", "Sans", "Serif", "Monospace", "System-ui"})

    def test_a_pack_of_others(self):
        """What it says of itself is read without waiting for a pipe, and only its head; its pictures too."""
        pack = self.home / ".icons/odd"
        (pack / "cursors").mkdir(parents=True)
        for one in ("index.theme", "cursors/left_ptr"):
            os.mkfifo(pack / one)
        self.assertEqual((self.engine.index_theme(str(pack)), self.engine.cursor_file("odd", ["left_ptr"])), ({}, None))
        (pack / "index.theme").unlink()
        (pack / "index.theme").write_bytes(b"\xef\xbb# one\n[Icon Theme]\nName = Odd\x1b[31m one\nName[es]=Raro\n;x=1\nDirectories=a,b\n\n[a]\nName=no\n")
        self.assertEqual(self.engine.index_theme(str(pack)), {"Name": "Odd\x1b[31m one", "Name[es]": "Raro", "Directories": "a,b"})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.engine.main(["packs"])
        self.assertIn("  odd  (Odd[31m one)", out.getvalue())

    def test_two_at_once(self):
        """Two changes at the same time: both are there at the end."""
        first, css = threading.Event(), self.engine.gtk4_css

        def slow(*args):
            """The first one takes longer than the second."""
            if not first.is_set():
                first.set()
                time.sleep(0.3)
            return css(*args)

        with mock.patch.object(self.engine, "gtk4_css", slow):
            icons = threading.Thread(target=self.engine.pick, kwargs={"icons": "Papirus"})
            icons.start()
            first.wait(5)
            self.engine.pick(cursor="Bibata-Modern-Ice")
            icons.join()
        look = self.engine.read_look()
        self.assertEqual((look["icons"], look["cursor"], look["theme"]), ("Papirus", "Bibata-Modern-Ice", "nord"))

    def test_a_look_that_cannot_be_read(self):
        """Written by hand and not right: it is kept apart, and said."""
        for wrong, name in ((b'theme = "nord\nicons = "Papirus"\n', "look.toml.broken"), (b'icons = "ni\xf1o"\n', "look.toml-2.broken")):
            self.look.write_bytes(wrong)
            with self.assertRaisesRegex(self.engine.ThemeError, "look.toml"):
                self.engine.pick_sound("login", self.picture("bell.ogg"))
            with self.assertRaisesRegex(self.engine.ThemeError, "look.toml"):
                self.engine.apply()
            notes = self.engine.apply("kinobu")
            self.assertIn(name, " ".join(notes))
            self.assertEqual((self.look.with_name(name).read_bytes(), self.engine.current()[0]), (wrong, "kinobu"))
        self.assertFalse(Path(self.engine.OWN_SOUNDS).exists())         # what could not be chosen left nothing

    def test_their_own_style_sheet(self):
        """A gtk.css that is a link, or not in UTF-8, is still what it was with Kinobu's block in it, and without it."""
        real, css = self.home / "dotfiles.css", self.home / ".config/gtk-4.0/gtk.css"
        theirs = b"/* a\xf1o */\nwindow { color: red; }\n"
        for shared in (False, True):
            css.unlink(missing_ok=True)
            (real if shared else css).write_bytes(theirs)
            (real if shared else css).chmod(0o600)
            if shared:
                css.symlink_to(real)
            self.engine.apply("kinobu")
            self.assertEqual((css.is_symlink(), theirs in css.read_bytes(), b"kinobu.css" in css.read_bytes()), (shared, True, True))
            self.assertEqual(css.stat().st_mode & 0o777, 0o600)
            self.engine.import_block(css)
            css.write_bytes(theirs)                # they take it out: an update leaves it so, until they apply a theme
            self.engine.apply(quiet=True)
            self.assertEqual(css.read_bytes(), theirs)
            self.engine.apply("kinobu")
            self.assertIn(b"kinobu.css", css.read_bytes())
            self.engine.remove_files()
            self.assertEqual((css.is_symlink(), css.read_bytes()), (shared, theirs))
        real.write_bytes(b"")                      # nothing but the block in it
        self.engine.apply("kinobu")
        self.assertTrue(os.path.exists(self.engine.MODE))
        with ThreadPoolExecutor() as pool:
            with self.engine.alone():              # a theme is being put on: it ends first
                going = pool.submit(self.engine.remove_files)
                self.assertRaises(TimeoutError, going.result, 0.2)
            going.result(5)
        self.assertFalse(os.path.exists(self.engine.MODE))
        self.assertTrue(css.is_symlink() and real.exists())

    def test_own_sound(self):
        """The one of before stays until the new one is whole."""
        bell = self.picture("bell.ogg")
        self.engine.pick_sound("login", bell)
        locked = self.picture("locked.ogg")
        os.chmod(locked, 0)
        with self.assertRaises(self.engine.ThemeError):
            self.engine.pick_sound("login", locked)
        self.assertEqual(Path(self.engine.sound_file("login")).name, "bell.ogg")
        self.engine.pick_sound("login", self.picture(b"ni\xf1o.ogg", what=b"another"))
        now = Path(self.engine.sound_file("login"))
        self.assertEqual((now.read_bytes(), [one.name for one in now.parent.iterdir()]), (b"another", [now.name]))


class TestPackLinks(unittest.TestCase):
    """The icon and cursor packs linked into the home folder."""

    def test_ubuntus_packs_are_not_linked(self):
        """A link to Ubuntu's Yaru hid Kinobu's Show Apps icon: none is made, and an old one goes though it is in use."""
        with tempfile.TemporaryDirectory() as root:
            folder, record, local = Path(root) / "icons", Path(root) / "icon-links", Path(root) / "local/kora"
            folder.mkdir()
            local.mkdir(parents=True)
            (folder / "Yaru").symlink_to("/usr/share/icons/Yaru")
            record.write_text("Yaru\n")
            places = {"Yaru": "/usr/share/icons/Yaru", "kora": str(local)}
            with mock.patch.object(theme, "find_dir", lambda name, kind: places[name]):
                theme.link_packs(["Yaru", "kora"], str(folder), str(record), ("Yaru",))
            self.assertEqual([p.name for p in folder.iterdir()], ["kora"])
            self.assertEqual(record.read_text(), "kora\n")

    def test_a_link_is_never_nobodys(self):
        """Cut just after it was made, it is in the record: it goes when it is not needed."""
        with tempfile.TemporaryDirectory() as root:
            folder, record, local = Path(root) / "icons", Path(root) / "icon-links", Path(root) / "local/kora"
            local.mkdir(parents=True)
            real = os.symlink

            def made(target, link):
                """The link, and the power goes."""
                real(target, link)
                raise KeyboardInterrupt
            with mock.patch.object(theme, "find_dir", lambda *_place: str(local)):
                with mock.patch.object(theme.os, "symlink", made), self.assertRaises(KeyboardInterrupt):
                    theme.link_packs(["kora"], str(folder), str(record), ())
                self.assertEqual((os.path.lexists(folder / "kora"), record.read_text()), (True, "kora\n"))
                theme.link_packs([], str(folder), str(record), ())
            self.assertEqual((list(folder.iterdir()), record.read_text()), ([], ""))


class TestRipple(unittest.TestCase):
    """What the touchpad's page saves and what the extension understands."""

    def setUp(self):
        """Its file in a temp folder."""
        from kinobu.apps import ripple_settings as ripple
        self.ripple = ripple
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "kinobu" / "ripple.json"
        patch = mock.patch.object(ripple, "CONFIG", str(self.file))
        patch.start()
        self.addCleanup(patch.stop)

    def test_saved_and_read(self):
        """GNOME's own gestures are left out; what else the file holds stays, also a gesture of a newer Kinobu."""
        self.assertEqual(self.ripple.gestures(), {})
        self.file.parent.mkdir()
        self.file.write_text('{"later": 1, "gestures": {"3-up": "explode", "5-up": "apps"}}')
        for slot, action in (("3-sides", "windows"), ("4-sides", "tracks"), ("4-sides", "gnome")):
            self.ripple.choose(slot, action)
        self.assertEqual(json.loads(self.file.read_text()), {"later": 1, "gestures": {"3-up": "explode", "5-up": "apps", "3-sides": "windows"}})
        self.assertEqual(self.ripple.gestures(), {"3-sides": "windows"})
        self.ripple.clear()
        self.assertEqual(json.loads(self.file.read_text()), {"later": 1, "gestures": {}})

    def test_the_hand(self):
        """Closing and opening the thumb and three fingers are two more: what 0.7.0 leaves in the file when it changes another is there on
        coming back."""
        self.file.parent.mkdir()
        self.file.write_text('{"gestures": {"4-pinch": "apps", "4-spread": "nothing", "3-pinch": "apps"}}')
        self.assertEqual(self.ripple.gestures(), {"4-pinch": "apps"})           # it already does nothing: "gnome"
        self.ripple.choose("4-spread", "desktop")
        self.ripple.choose("4-pinch", "gnome")
        self.assertEqual(self.ripple.gestures(), {"4-spread": "desktop"})
        self.assertEqual({slot: self.ripple.names(slot) for slot in ("3-up", "4-down", "4-pinch", "4-spread")},
                         {"3-up": ("fingers_3", "up"), "4-down": ("fingers_4", "down"), "4-pinch": ("hand", "pinch"), "4-spread": ("hand", "spread")})

    def test_wrong_file(self):
        """A broken file or an unknown action is GNOME's gesture, never a crash."""
        self.file.parent.mkdir()
        for text in ("{", "[]", '{"gestures": 3}', '{"gestures": {"3-up": "explode", "9-up": "apps", "3-sides": ["x"]}}'):
            self.file.write_text(text)
            self.assertEqual(self.ripple.gestures(), {}, text)

    def test_scroll_speed(self):
        """A speed writes its file and loads the library; GNOME's own leaves nothing behind."""
        speed, drop_in = self.file.parent / "scroll-speed", self.file.parent / "units" / "kinobu-scroll.conf"
        with mock.patch.object(self.ripple, "SPEED", speed), mock.patch.object(self.ripple, "DROP_IN", drop_in), \
                mock.patch.object(self.ripple.subprocess, "run") as run:
            self.assertEqual(self.ripple.scroll_speed(), 100)
            self.ripple.set_scroll_speed(100)
            self.assertFalse(run.called)
            self.ripple.set_scroll_speed(50)
            self.ripple.set_scroll_speed(45)
            self.assertEqual((self.ripple.scroll_speed(), run.call_count), (45, 1))
            self.assertIn(f"LD_PRELOAD={self.ripple.LIBRARY}\n", drop_in.read_text())
            self.ripple.set_scroll_speed(100)
            self.assertEqual((speed.exists(), drop_in.exists(), run.call_count), (False, False, 2))
            run.side_effect = subprocess.TimeoutExpired("systemctl", 10)            # it works at the next login all the same
            self.ripple.set_scroll_speed(50)
            self.assertEqual((self.ripple.scroll_speed(), drop_in.is_file()), (50, True))
            speed.write_text("900")
            self.assertEqual(self.ripple.scroll_speed(), 100)

    def test_what_kinobu_starts_with(self):
        """The install writes what its page would: its gestures are all valid, and the same speed chosen again changes nothing."""
        self.file.parent.mkdir()
        self.file.write_text(json.dumps({"gestures": own.GESTURES}))
        self.assertEqual(self.ripple.gestures(), own.GESTURES)
        speed, drop_in = self.file.parent / "scroll-speed", self.file.parent / "kinobu-scroll.conf"
        speed.write_text(f"{own.SCROLL_SPEED}\n")
        drop_in.write_text(own.scroll_unit(self.ripple.LIBRARY))
        with mock.patch.object(self.ripple, "SPEED", speed), mock.patch.object(self.ripple, "DROP_IN", drop_in), \
                mock.patch.object(self.ripple.subprocess, "run") as run:
            self.assertEqual(self.ripple.scroll_speed(), own.SCROLL_SPEED)
            self.ripple.set_scroll_speed(own.SCROLL_SPEED)
            self.assertFalse(run.called)

    def test_same_actions_as_the_extension(self):
        """The app's list, the extension's and the texts are one."""
        js = (files_dir() / "extension" / self.ripple.shellext.UUID / "actions.js").read_text()
        for name, ours in (("ACTIONS", self.ripple.ACTIONS), ("PAIRS", self.ripple.PAIRS)):
            body = js.split(f"export const {name} = {{")[1].split("\n};")[0]
            self.assertEqual(sorted(re.findall(r"^    '([a-z-]+)':", body, re.M)), sorted(ours))
        for language in I18N.glob("*.json"):
            texts = json.loads(language.read_text())["ripple"]
            for action in (*self.ripple.ACTIONS, *self.ripple.PAIRS):
                self.assertIn(f"do_{action}", texts, language.name)
            for slot in self.ripple.SLOTS:
                group, way = self.ripple.names(slot)
                self.assertLessEqual({group, way, f"{way}_gnome"}, set(texts), language.name)


class TestEcho(unittest.TestCase):
    """The switches of the notices and the extension's notices."""

    def test_switches_and_notices(self):
        """What it saves is what it reads, and the extension has each notice with its texts."""
        from kinobu.apps import echo
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(echo, "CONFIG", str(Path(folder) / "kinobu" / "echo.json")):
            self.assertEqual(echo.off(), [])
            echo.shellext.write(echo.CONFIG, off=["usb"])
            self.assertEqual(echo.off(), ["usb"])
            for text in ("[]", '{"off": 3}', '{"off": ["other"]}', "{"):
                Path(echo.CONFIG).write_text(text)
                self.assertEqual(echo.off(), [], text)
            echo.shellext.write(echo.CONFIG, off=["usb", "of a newer Kinobu"], later=1)
            for name, on in (("disk", False), ("usb", True), ("usb", True)):
                echo.turn(name, on)
            self.assertEqual(echo.shellext.read(echo.CONFIG), {"off": ["of a newer Kinobu", "disk"], "later": 1})
            echo.shellext.write(echo.CONFIG, off=["usb"], agent_sounds=False)
            self.assertFalse(echo.agent_sounds())
            echo.shellext.write(echo.CONFIG, off=[])            # a switch of the computer's leaves the sounds as they are
            self.assertFalse(echo.agent_sounds())
            os.unlink(echo.CONFIG)
            self.assertTrue(echo.agent_sounds())
        js = (files_dir() / "extension" / echo.shellext.UUID / "notices.js").read_text()
        self.assertEqual(set(re.findall(r"_tell\('([a-z]+)'", js)), set(echo.NOTICES))
        for language in I18N.glob("*.json"):
            texts = json.loads(language.read_text())["echo"]
            for sound in echo.SOUNDS:
                self.assertTrue((files_dir() / "branding" / "sounds" / f"agent-{sound}.oga").is_file(), sound)
                self.assertIn(f"sound_{sound}", texts, language.name)
                self.assertIn(f"sound_{sound}_desc", texts, language.name)
            for notice in echo.NOTICES:
                self.assertIn(f"switch_{notice}", texts, language.name)
                self.assertIn(f"switch_{notice}_desc", texts, language.name)
            for title in ("charger_drains", "disk", "usb_slow", "unplugged", "windows"):
                self.assertIn(title, texts, language.name)
                self.assertIn(f"{title}_body", texts, language.name)


class FakeUDisks:
    """UDisks with one drive, sdb1: `answers` is what Repair and Mount give, None being an error."""
    BLOCK = "/org/freedesktop/UDisks2/block_devices/sdb1"

    def __init__(self, **answers):
        """A dirty Windows drive on USB, closed."""
        self.answers, self.asked = answers, []
        self.block = {"Drive": "/drive", "IdType": "ntfs", "IdUUID": "A1", "IdLabel": "PHOTOS"}
        self.drive = {"Removable": True, "ConnectionBus": "usb", "Model": "Stick"}
        self.folders = []
        self.there = True

    def call_sync(self, *_args):
        """GetManagedObjects."""
        from gi.repository import GLib
        if not self.there:
            return GLib.Variant("(a{oa{sa{sv}}})", ({},))

        def values(data):
            """A dictionary of D-Bus values."""
            return {key: GLib.Variant("b" if isinstance(v, bool) else "s", v) for key, v in data.items()}

        return GLib.Variant("(a{oa{sa{sv}}})", ({
            self.BLOCK: {"org.freedesktop.UDisks2.Block": values(self.block), "org.freedesktop.UDisks2.Filesystem": {
                "MountPoints": GLib.Variant("aay", [f"{folder}\0".encode() for folder in self.folders])}},
            "/drive": {"org.freedesktop.UDisks2.Drive": values(self.drive)}},))

    def call(self, _name, path, _interface, method, *_args):
        """Repair or Mount, answered at once."""
        self.asked.append((path, method))
        _args[-1](self, method)

    def call_finish(self, method):
        """The answer of that method."""
        from gi.repository import GLib
        answer = self.answers.get(method)
        if answer is None:
            raise GLib.Error("wrong fs type")
        return GLib.Variant("(b)" if method == "Repair" else "(s)", (answer,))


class TestRepair(unittest.TestCase):
    """The window that repairs a Windows drive: what it asks UDisks and how it ends."""

    def start(self, disks, **changes):
        """What the window is told after pressing Repair; `changes` happen to the drive before it."""
        from kinobu.apps import repair
        told = []
        repairer = repair.Repairer(disks, "sdb1", lambda *state: told.append(state))
        self.assertEqual((repairer.drive.name, disks.asked), ("PHOTOS", []))        # nothing before the person's yes
        for name, value in changes.items():
            setattr(disks, name, value)
        with mock.patch("sys.stderr", io.StringIO()):
            repairer.start()
        return told

    def test_endings(self):
        """It opens, it does not, and it was unplugged while it was being repaired."""
        disks = FakeUDisks(Repair=True, Mount="/media/me/PHOTOS")
        self.assertEqual(self.start(disks), [("busy", ""), ("done", "/media/me/PHOTOS")])
        self.assertEqual(disks.asked, [(disks.BLOCK, "Repair"), (disks.BLOCK, "Mount")])
        for repaired in (None, False, True):
            self.assertEqual(self.start(FakeUDisks(Repair=repaired)), [("busy", ""), ("failed", "")])
        disks = FakeUDisks()
        disks.call_finish = lambda _method: setattr(disks, "there", False) or FakeUDisks().call_finish("Mount")
        self.assertEqual(self.start(disks), [("busy", ""), ("gone", "")])

    def test_changed_before_pressing(self):
        """Unplugged, another drive in its place, or opened meanwhile: nothing is repaired."""
        other = {"Drive": "/drive", "IdType": "ntfs", "IdUUID": "B2", "IdLabel": "OTHER"}
        for changes, ending in (({"there": False}, ("gone", "")), ({"block": other}, ("gone", "")),
                                ({"folders": ["/media/me/PHOTOS"]}, ("done", "/media/me/PHOTOS"))):
            disks = FakeUDisks(Repair=True, Mount="/x")
            self.assertEqual(self.start(disks, **changes), [ending])
            self.assertEqual(disks.asked, [])

    def test_only_windows_drives(self):
        """Never a disk inside the computer, nor another format."""
        from kinobu.apps import repair
        for part, change in (("drive", {"Removable": False, "ConnectionBus": ""}), ("block", {"IdType": "ext4"})):
            disks = FakeUDisks()
            getattr(disks, part).update(change)
            self.assertIsNone(repair.Repairer(disks, "sdb1", print).drive, change)

    def test_battery_can_rest(self):
        """Sprout's row of the battery: only when UPower says that one can stop before it is full."""
        from gi.repository import GLib

        from kinobu.apps import welcome

        def bus(*devices, fails=False):
            """UPower with these devices."""
            def call(_name, path, _interface, method, *_more):
                """What it answers."""
                if fails:
                    raise GLib.Error("no UPower")
                answer = [str(i) for i in range(len(devices))] if method == "EnumerateDevices" else devices[int(path)]
                return mock.Mock(unpack=lambda: (answer,))
            return mock.Mock(call_sync=call)
        can, cannot = {"ChargeThresholdSupported": True}, {"ChargeThresholdSupported": False}
        self.assertEqual([welcome.battery_can_rest(b) for b in (bus({}, can), bus({}, cannot), bus({}), bus(), bus(can, fails=True))],
                         [True, False, False, False, False])

    def test_launch_default(self):
        """The person's own app, and a notice when there is none or it is gone."""
        found, gone = {"text/calendar": "cal.desktop", "audio/mpeg": "play.desktop", "text/plain": "old.desktop", "x-scheme-handler/http": "web.desktop"}, {"old.desktop"}
        started = []

        def ran(argv, **_more):
            """xdg-mime and gtk-launch."""
            if argv[0] == "xdg-mime":
                return mock.Mock(stdout=found.get(argv[-1], "") + "\n")
            started.append(argv[1])
            return mock.Mock(returncode=int(argv[1] in gone))
        with mock.patch.object(launch.subprocess, "run", ran), mock.patch.object(launch, "notice", return_value=1) as notice:
            self.assertEqual([launch.main([what]) for what in ("calendar", "music", "mail", "editor", "browser")], [0, 0, 1, 1, 0])
            found.clear()
            self.assertEqual(launch.main(["browser"]), 1)
        self.assertEqual((started, [call.args for call in notice.call_args_list]),
                         (["cal.desktop", "play.desktop", "old.desktop", "web.desktop"], [("no_mail",), ("no_editor",), ("no_browser",)]))
        with mock.patch.object(launch.os, "execvp") as went, mock.patch.object(launch.shutil, "which", lambda name: name), \
                mock.patch("sys.stderr", io.StringIO()):
            launch.main(["settings", "sound"])
            went.assert_called_once_with("gnome-control-center", ["gnome-control-center", "sound"])
            self.assertEqual((launch.main(["settings", "--x y"]), launch.main(["settings"])), (1, 1))
            went.assert_called_once()

    def test_launch_without_a_terminal(self):
        """Super+Enter does say it, and so does the agent's key."""
        with tempfile.TemporaryDirectory() as home, mock.patch.object(launch.shutil, "which", return_value=None), \
                mock.patch.object(launch, "notice", return_value=1) as notice, mock.patch.object(launch.subprocess, "Popen") as opened, \
                mock.patch.object(launch.Path, "home", return_value=Path(home)), mock.patch.object(launch.os, "chdir"):
            (Path(home) / ".config/kinobu").mkdir(parents=True)
            (Path(home) / ".config/kinobu/agent").write_text(sys.executable)
            self.assertEqual((launch.main(["terminal"]), launch.main(["agent"])), (1, 1))
        self.assertEqual([call.args for call in notice.call_args_list], [("no_terminal",)] * 2)
        opened.assert_not_called()

    def test_launch_says(self):
        """Why it does not open, in the person's language; each reason has its text."""
        with mock.patch.dict(launch.os.environ, {"LANGUAGE": "es_ES"}), mock.patch.object(launch.subprocess, "run") as run, \
                mock.patch.object(launch.shutil, "which", lambda name: name):
            self.assertEqual(launch.notice("no_agent"), 1)
        self.assertIn("No hay ningún agente", run.call_args.args[0][-1])
        said = json.loads((I18N / "en.json").read_text())["launch"]
        named = set(re.findall(r'notice\("(\w+)"\)', Path(launch.__file__).read_text())) | {f"no_{what}" for what in launch.DEFAULTS}
        self.assertEqual(named, set(said) - {"reminder"})

    def test_launch(self):
        """Only a device's name gets to the window."""
        with mock.patch.object(launch, "run_app", return_value=0) as window, mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(launch.main(["repair", "sdb1"]), 0)
            window.assert_called_once_with("repair", "sdb1")
            for wrong in ([], ["../sda"], ["sd b"], [""]):
                self.assertEqual(launch.main(["repair", *wrong]), 1)
            window.assert_called_once()

    def test_launch_grove(self):
        """On the section, and the page, that it is asked for; the key of the themes opens it there. The words of the apps of before open nothing."""
        with mock.patch.object(launch, "run_app", return_value=0) as window, mock.patch("sys.stderr", io.StringIO()):
            for words, wanted in ((["grove"], ()), (["grove", "face"], ("face",)), (["themes"], ("look",)), (["themes", "icons"], ("look", "icons"))):
                self.assertEqual((launch.main(words), window.call_args.args), (0, ("grove", *wanted)))
            window.reset_mock()
            self.assertEqual([launch.main([what]) for what in ("gestures", "notices", "face")], [1] * 3)
            window.assert_not_called()


class TestTheExtension(unittest.TestCase):
    """Why Kinobu's part in GNOME does not work, for Grove to say it."""

    def test_why(self):
        """By the state that GNOME gives; a new one is not known yet, and each reason has its text."""
        for state, why in ((1.0, ""), (2.0, "part_off"), (3.0, "log_out"), (4.0, "part_old"), (6.0, "part_off"), (8.0, ""), (None, "log_out"), (99.0, "log_out")):
            with mock.patch.object(shellext, "ask", return_value=({"state": state} if state else {},)):
                self.assertEqual(shellext.problem(), why, state)
        with mock.patch.object(shellext, "ask", side_effect=shellext.GLib.Error("nobody there")):
            self.assertEqual(shellext.problem(), "log_out")
        self.assertLess({"part_off", "part_old", "part_on"}, set(texts("notify")))

    def test_on(self):
        """Its own and GNOME's switch of them all: that one is off after GNOME went down."""
        with mock.patch.object(shellext, "ask") as ask:
            shellext.turn_on()
        self.assertEqual([call.args[1] for call in ask.call_args_list], ["Set", "EnableExtension"])
        self.assertEqual([one.unpack() for one in ask.call_args_list[0].args[2:]], ["org.gnome.Shell.Extensions", "UserExtensionsEnabled", True])


class TestTheSheet(unittest.TestCase):
    """The keys that Trail shows and Willow says: those of the person."""

    def rows(self, **now):
        """The sheet with GNOME's settings as Kinobu writes them, and these over them."""
        values, number = {}, 0
        for _group, accels, _action, target in shortcuts.SHORTCUTS:
            if target.startswith("launch:"):
                values.update({shortcuts.custom_path(number, which): [key] for which, key in enumerate(accels.split())})
                number += 1
            elif target:
                values[target.rpartition("/")[2]] = accels.split()
        values.update({shortcuts.custom_path(int(name[1:])) if name[0] == "n" else name.replace("_", "-"): keys for name, keys in now.items()})
        listed = now.get("listed", [path for path in values if path.startswith("/")])

        def get(_schema, key, path=None):
            """GNOME's answer."""
            return listed if key == "custom-keybindings" else values.get(path or key)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(sheet.shutil, "which", return_value=now.get("handy", "/usr/bin/handy")):
            file = Path(folder, "sheet.tsv")
            file.write_text(shortcuts.cheat_sheet())
            return file.read_text().splitlines(), ["\t".join(row) for row in sheet.rows(file, get)]

    def test_as_kinobu_left_them(self):
        """The very sheet; and the same when GNOME has none of those settings."""
        whole, now = self.rows()
        self.assertEqual(now, whole)
        with mock.patch.object(sheet, "setting", return_value=None) as nothing, tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(sheet.shutil, "which", return_value="/usr/bin/handy"):
            Path(folder, "sheet.tsv").write_text("\n".join(whole))
            self.assertEqual(["\t".join(row) for row in sheet.rows(Path(folder, "sheet.tsv"), nothing)], whole)

    def test_theirs(self):
        """Another key, one that is taken out, one that is GNOME's own again, and an app that is not there."""
        whole, now = self.rows(n0=["<Super>t"], n3=[""], mic_mute=["XF86AudioMicMute", "<Super>u"], toggle_quick_settings=[], handy=None)
        self.assertEqual([row for row in now if row not in whole], ["Apps\tSuper + T\tTerminal (maximised)",
                                                                     "Apps\tSuper + Shift + A\tAI agent in a terminal", "System\tSuper + U\tMute the microphone (on/off)"])
        self.assertEqual([row.split("\t")[2] for row in whole if row.split("\t")[2] not in {one.split("\t")[2] for one in now}],
                         ["Voice dictation (Handy)", "Quick settings menu"])


class TestThatCannotOpen(unittest.TestCase):
    """What somebody opens with a key or its icon says it when it cannot: nobody reads what it writes."""

    def opened(self, name, begins, visible=False, seconds=0.0):
        """What it told, and how it ended (a fault, or its number). `begins`: what it does once it is found. `visible`: its window was there."""
        gtk = types.SimpleNamespace(Window=types.SimpleNamespace(get_toplevels=lambda: [mock.Mock(**{"get_visible.return_value": visible})]))
        told, clock = [], itertools.chain((0.0,), itertools.repeat(seconds))
        with mock.patch.object(launcher, "import_module", lambda _name: types.SimpleNamespace(main=lambda _args: begins())), \
                mock.patch.object(sys, "argv", ["run.py", name]), mock.patch.object(sys, "excepthook", sys.excepthook), \
                mock.patch("sys.stderr", io.StringIO()), mock.patch.dict(sys.modules, {"gi.repository.Gtk": gtk}), \
                mock.patch.object(shellext.GLib, "timeout_add"), \
                mock.patch.object(launcher, "monotonic", lambda: next(clock)), \
                mock.patch.object(subprocess, "run", lambda argv, **_: told.append(argv)):
            try:
                ended = launcher.main()
            except ValueError as fault:
                ended = fault
        return told, ended

    @staticmethod
    def breaks():
        """Before its window, or without what it needs."""
        raise ValueError("no such namespace")

    @staticmethod
    def signal():
        """What GTK does with a fault of what it calls: it is written, and it goes on."""
        try:
            raise ValueError("in a signal")
        except ValueError:
            sys.excepthook(*sys.exc_info())
        return 0

    def test_told(self):
        """Once, with its name and in the person's language."""
        for begins, number in ((self.breaks, 1), (self.signal, 0)):
            told, ended = self.opened("willow", begins)
            self.assertEqual((len(told), ended), (1, number))
            self.assertEqual(told[0], ["notify-send", "Willow", texts("notify")["no_window"]])

    def test_not_told(self):
        """One that opened, one that failed long after, and what is not a window: whoever started it hears it."""
        self.assertEqual(self.opened("grove", lambda: 0), ([], 0))
        self.assertEqual(self.opened("grove", self.signal, visible=True), ([], 0))
        self.assertEqual(self.opened("willow", self.signal, seconds=300.0), ([], 0))
        told, ended = self.opened("theme", self.breaks)
        self.assertEqual((told, str(ended)), ([], "no such namespace"))

    def test_all_of_them(self):
        """Each window that a key or an icon opens is one of these."""
        self.assertLessEqual({*launch.APPS.values(), "repair"}, launcher.WINDOWS.keys())
        self.assertLessEqual(launcher.WINDOWS.keys(), launcher.TOOLS.keys())


class TestWillow(unittest.TestCase):
    """Willow's links: shown in the window, never read aloud."""

    def test_links(self):
        """A web address is left out of the voice, the sentence kept."""
        from kinobu.apps import willow_capsule
        from kinobu.willow import speak
        self.assertEqual(speak.unspoken("Te he dejado el enlace en la ventana: https://ubuntu.com/download/desktop."),
                         "Te he dejado el enlace en la ventana.")
        self.assertEqual(speak.unspoken("https://example.com"), "")
        self.assertEqual(willow_capsule.linked("Ver https://a.b/c?x=1&y=2. <b>"),
                         'Ver <a href="https://a.b/c?x=1&amp;y=2">https://a.b/c?x=1&amp;y=2</a>. &lt;b&gt;')

    def test_links_that_lie(self):
        """What would go to another place than the one that is read, or into the person's own network, is only text."""
        from kinobu.apps import willow_capsule
        for text in ("https://bank.example@evil.example/a", "http://example.org/a", "https://192.168.1.1/reboot", "https://router.lan/", "https://example.org:8443/a",
                     "https://example.org/\u202egpj.exe", "https://weiße.example/", "https://example.org%2eevil.example/"):
            self.assertEqual(willow_capsule.linked(f"Ver {text} y ya"), f"Ver {text} y ya")
        self.assertEqual(willow_capsule.linked("www.example.org & http://x.org/"), '<a href="https://www.example.org">www.example.org</a> &amp; http://x.org/')
        there = "https://xn--exmple-4nf.org/a"
        self.assertEqual(willow_capsule.linked("https://ex\u0430mple.org/a"), f'<a href="{there}">{there}</a>')


class TestWillowPage(unittest.TestCase):
    """What its page of Settings works out by itself (the page is looked at with tests/desktop/scenes/willow.sh)."""

    def test_nearest(self):
        """An effort that the other model does not have becomes the one under it."""
        from kinobu.apps.willow_settings import nearest
        for effort, efforts, then in (("xhigh", ("low", "medium", "high", "max"), "high"), ("high", ("low", "high"), "high"), ("max", (), "max")):
            self.assertEqual(nearest(effort, efforts), then)

    def test_money(self):
        """With the comma or the point of each language."""
        from kinobu.apps import willow_settings
        for language, told in (("en", "3.20"), ("es", "3,20")):
            with mock.patch.object(willow_settings.settings, "LANG", language), \
                    mock.patch.object(willow_settings, "t", lambda _key: "{amount}"):
                self.assertEqual(willow_settings.money(3.2), told)


class TestWillowSettings(unittest.TestCase):
    """voice.json: the one of Kinobu 0.5 is read, and 0.5 can read the one of 0.6 (kinobu rollback)."""

    def setUp(self):
        """A voice.json of its own."""
        from kinobu.willow import settings
        self.settings = settings
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "kinobu" / "voice.json"
        self.file.parent.mkdir()
        for patch in (mock.patch.object(settings, "CONFIG", str(self.file)), mock.patch.object(settings, "LANG", "es")):
            patch.start()
            self.addCleanup(patch.stop)

    def load(self, text):
        """The settings with this file."""
        self.file.write_text(text if isinstance(text, str) else json.dumps(text))
        return self.settings.load()

    def test_from_0_5(self):
        """Its power is a mode that answers as before; its voice and manner are kept."""
        for power, mode, model in (("quick", "automatic", ("haiku", "low")), ("smart", "custom", ("haiku", "high")),
                                   ("strong", "balanced", ("sonnet", "medium")),
                                   ("no such", "automatic", ("haiku", "low")), (["quick"], "automatic", ("haiku", "low"))):
            config = self.load({"engine": "piper", "voice": "davefx", "power": power, "persona": "Como un pirata"})
            self.assertEqual((config["mode"], self.settings.model(config)), (mode, model))
            self.assertEqual((config["engine"], config["voice"], config["persona"]), ("piper", "davefx", "Como un pirata"))
            self.settings.save(config)
            self.assertEqual(self.settings.load(), config)

    def test_what_is_not_known(self):
        """A mode is kept over an old power, which goes when the file is written; and nothing that this version does not know is lost."""
        for mode in (*self.settings.MODES, "custom"):
            config = self.load({"mode": mode, "power": "smart", "later": 1, "keep_talks": False})
            self.settings.save(config)
            saved = json.loads(self.file.read_text())
            self.assertEqual((config["mode"], saved["mode"], saved["later"], saved["keep_talks"], "power" in saved), (mode, mode, 1, False, False))

    def test_broken(self):
        """No file, one that is not settings, or values that do not exist: the defaults."""
        self.assertEqual(self.settings.load()["mode"], "automatic")
        for text in ("", "{", "[1]", "null", {"mode": "fast", "custom": {"model": "opus", "effort": "huge"}}):
            config = self.load(text)
            self.assertEqual((config["mode"], config["custom"], config["voice"]),
                             ("automatic", self.settings.CUSTOM, "em_santa"))

    def test_another_kind(self):
        """Values of another kind, as a hand may write them, are not taken; those that are right, and what is not known, stay."""
        config = self.load({"engine": ["kokoro"], "voice": 5, "continuous": "yes", "mode": {}, "custom": [], "pay": None, "calendar": 1,
                            "aloud": 0, "persona": None, "idle_close": "60", "later": [1]})
        self.assertEqual(config, {**self.settings.DEFAULTS, "later": [1]})
        self.assertEqual(self.load({"idle_close": 7.5, "persona": "Breve", "aloud": False}),
                         {**self.settings.DEFAULTS, "idle_close": 7.5, "persona": "Breve", "aloud": False})
        self.assertEqual(self.load({"idle_close": True})["idle_close"], 60)

    def test_written_whole(self):
        """If it cannot be written to its end, the one of before is still there, whole, and nothing else."""
        before = self.load({"persona": "Breve"})
        self.settings.save(before)
        for name in ("fsync", "replace"):
            with mock.patch.object(self.settings.os, name, side_effect=OSError(28, "full")), self.assertRaises(OSError):
                self.settings.save({**before, "persona": "Otra"})
            self.assertEqual(self.settings.load(), before)
        self.assertEqual([one.name for one in self.file.parent.iterdir()], ["voice.json"])
        real = self.file.with_name("mine.json")        # somebody keeps it elsewhere, with a link
        self.file.rename(real)
        self.file.symlink_to(real)
        self.settings.save({**before, "persona": "Otra"})
        self.assertTrue(self.file.is_symlink())
        self.assertEqual(json.loads(real.read_text())["persona"], "Otra")

    def test_no_room(self):
        """With a full disk, what was chosen counts all the same, and it is told that it was not kept."""
        told, before = [], self.load({"persona": "Breve"})
        self.settings.keep({**before, "persona": "Otra"}, lambda *what: told.append(what))
        self.assertEqual((told, self.settings.load()["persona"]), ([], "Otra"))
        with mock.patch.object(self.settings.os, "fsync", side_effect=OSError(28, "full")):
            self.settings.keep(before, lambda *what: told.append(what))
        self.assertEqual((told, self.settings.load()["persona"]), ([("failed", self.settings.t("not_kept"))], "Otra"))

    def test_no_gtk(self):
        """Nothing in kinobu.willow loads GTK."""
        code = ("import sys, pkgutil, importlib, kinobu.willow as w\n"
                "[importlib.import_module('kinobu.willow.' + m.name) for m in pkgutil.iter_modules(w.__path__)]\n"
                "from gi.repository import GLib\nprint('gi.repository.Gtk' in sys.modules)")
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False,
                              env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
        self.assertEqual(done.stdout.strip(), "False", done.stderr)


class TestDo(unittest.TestCase):
    """kinobu-do refuses what it should, before running anything."""

    def answer(self, *argv):
        """(exit code, printed text), no command really run."""
        out = io.StringIO()
        with mock.patch.object(do, "ok", return_value=True) as ok, mock.patch.object(do, "out", return_value=""), \
                mock.patch.object(do, "background"), mock.patch("sys.stdout", out):
            code = do.main(list(argv))
        self.calls = ok.call_args_list
        return code, out.getvalue()

    def test_refused(self):
        """Values out of range, unknown pages and actions."""
        for argv in (("volume", "300"), ("remind", "0", "x"), ("brightness", "abc"), ("settings", "nothing"),
                     ("mic", "loud"), ("dnd", "maybe")):
            code, text = self.answer(*argv)
            self.assertEqual(code, 1, argv)
        self.assertIn("unknown page", self.answer("settings", "nothing")[1])
        code, text = self.answer("fly")
        self.assertEqual(code, 1)
        self.assertIn("kinobu-do remind MINUTES TEXT", text)

    def test_keeps_nothing(self):
        """There is no action that stores something about the user."""
        code, text = self.answer("remember", "x")
        self.assertEqual(code, 1)
        self.assertNotIn("Remembered", text)

    def test_remind(self):
        """A reminder is a transient user timer."""
        code, text = self.answer("remind", "5", "tea")
        self.assertEqual(code, 0)
        argv = self.calls[0].args
        self.assertEqual(argv[:2], ("systemd-run", "--user"))
        moment = next(int(one.removeprefix("--on-calendar=@")) for one in argv if one.startswith("--on-calendar"))
        self.assertLess(abs(moment - time.time() - 300), 30)       # at an hour: the minutes that the computer sleeps count too
        self.assertIn("--timer-property=AccuracySec=1s", argv)


class TestLaunch(unittest.TestCase):
    """kinobu-launch: the terminal, and `user-setup`, which opens one only when the user is behind."""

    def test_terminal(self):
        """One that ends well or goes on is enough; one that fails at once is asked for again, once (AC21)."""
        slow = launch.subprocess.TimeoutExpired("ptyxis", launch.AT_ONCE)
        with tempfile.TemporaryDirectory() as home, mock.patch.object(launch.Path, "home", return_value=Path(home)), \
                mock.patch.object(launch.shutil, "which", lambda name: name):
            (Path(home) / ".config/kinobu").mkdir(parents=True)
            (Path(home) / ".config/kinobu/agent").write_text("/bin/true\n")
            for what, more in (("terminal", []), ("agent", ["-x", "bash -lc 'exec /bin/true'"])):
                for end, again in ((0, 0), (slow, 0), (1, 1)):
                    with self.subTest(what=what, end=end), mock.patch.object(launch.os, "chdir"), \
                            mock.patch.object(launch.time, "sleep") as pause, \
                            mock.patch.object(launch.os, "execvp") as second, \
                            mock.patch.object(launch.subprocess, "Popen") as first:
                        first.return_value.wait.side_effect = [end]
                        self.assertEqual(launch.main([what]), 0)
                        argv = ["ptyxis", "--new-window", "--maximize", *more]
                        first.assert_called_once_with(argv)
                        self.assertEqual(second.call_args_list, [mock.call("ptyxis", argv)] * again)
                        self.assertEqual(pause.call_count, again)

    def test_user_setup(self):
        """Same versions: nothing; different: kinobu user in a terminal."""
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        paths = mock.Mock(system_version=root / "sys", user_version=root / "user", removed=root / "removed",
                          command=lambda n: Path("/nowhere/bin") / n)
        (root / "sys").write_text("0.5.0\n")
        (root / "user").write_text("0.5.0\n")
        paths.state = root
        with mock.patch.object(launch.Paths, "installed", return_value=paths), \
                mock.patch.object(launch, "terminal", return_value=0) as terminal:
            with mock.patch.object(launch.subprocess, "run") as ran:
                launch.main(["user-setup"])
                ran.assert_not_called()
                (root / "look.applying").touch()                      # the session ended while a theme was put on
                launch.main(["user-setup"])
            (root / "look.applying").unlink()
            self.assertEqual(ran.call_args.args[0], ["/nowhere/bin/kinobu-theme", "refresh"])
            terminal.assert_not_called()
            (root / "user").write_text("0.4.0\n")
            launch.main(["user-setup"])
            terminal.assert_called_once_with("/nowhere/bin/kinobu", "user")
            # `kinobu remove user`: this user's login is left alone (specs/remove/ AC16)
            (root / "removed").write_text("0.5.0\n")
            with mock.patch.object(launch.subprocess, "run") as ran, mock.patch.object(launch.os, "execvp") as played:
                self.assertEqual((launch.main(["user-setup"]), launch.main(["sound", "login"])), (0, 0))
            terminal.assert_called_once()
            ran.assert_not_called()
            played.assert_not_called()

    def test_unknown(self):
        """An unknown name prints the usage."""
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(launch.main(["fly"]), 1)


class TestIcons(unittest.TestCase):
    """The small icons of the windows."""

    def test_in_every_pack(self):
        """Each one is in all the packs of this computer that Kinobu's themes or a person would put: one that is not there is a broken picture."""
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk
        named = {name for file in (ROOT / "src/kinobu/apps").glob("*.py") for name in re.findall(r"[\"']([a-z][a-z0-9-]+-symbolic)[\"']", file.read_text())}
        self.assertGreater(len(named), 30)
        named.remove("distributor-logo-symbolic")               # Sprout takes it from Yaru when the pack has none
        for name in ("Adwaita", "HighContrast", "Yaru", "Papirus", "Numix", "elementary"):
            if Path("/usr/share/icons", name).is_dir():
                pack = Gtk.IconTheme(theme_name=name)
                self.assertEqual([icon for icon in sorted(named) if not pack.has_icon(icon)], [], name)


class TestTexts(unittest.TestCase):
    """The translations."""

    def test_same_keys_everywhere(self):
        """Every language has every text of the look, and no file repeats a key."""
        def pairs(items):
            keys = [k for k, _ in items]
            self.assertEqual(len(keys), len(set(keys)))
            return dict(items)

        english = set(json.loads((I18N / "en.json").read_text())["seasons"])
        for file in I18N.glob("*.json"):
            data = json.loads(file.read_text(), object_pairs_hook=pairs)
            self.assertEqual(set(data.get("seasons", {})), english, file.name)


if __name__ == "__main__":
    unittest.main()
