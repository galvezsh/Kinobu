"""Kinobu's apps and commands: the theme engine, Willow's helpers, kinobu-do, kinobu-launch, the texts.
Nothing here touches the desktop: themes are applied in test_desktop.py, on a private session."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kinobu.apps import theme, wallhaven
from kinobu.paths import ROOT, files_dir
from kinobu.tools import do, launch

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


class TestWillow(unittest.TestCase):
    """Willow's links: shown in the window, never read aloud."""

    def test_links(self):
        """A web address is left out of the voice, the sentence kept."""
        from kinobu.apps import willow
        self.assertEqual(willow.unspoken("Te he dejado el enlace en la ventana: https://ubuntu.com/download/desktop."),
                         "Te he dejado el enlace en la ventana.")
        self.assertEqual(willow.unspoken("https://example.com"), "")
        self.assertEqual(willow.linked("Ver https://a.b/c?x=1&y=2. <b>"),
                         'Ver <a href="https://a.b/c?x=1&amp;y=2">https://a.b/c?x=1&amp;y=2</a>. &lt;b&gt;')

    def test_no_qwen(self):
        """Qwen3-TTS is gone: Kokoro and Piper only."""
        from kinobu.apps import willow
        self.assertEqual(set(willow.ENGINES), {"kokoro", "piper"})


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
        self.assertIn("--on-active=5m", argv)


class TestLaunch(unittest.TestCase):
    """kinobu-launch user-setup opens a terminal only when the user is behind."""

    def test_user_setup(self):
        """Same versions: nothing; different: kinobu user in a terminal."""
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        paths = mock.Mock(system_version=root / "sys", user_version=root / "user",
                          command=lambda n: Path("/usr/local/bin") / n)
        (root / "sys").write_text("0.4.0\n")
        (root / "user").write_text("0.4.0\n")
        with mock.patch.object(launch.Paths, "installed", return_value=paths), \
                mock.patch.object(launch, "terminal", return_value=0) as terminal:
            launch.main(["user-setup"])
            terminal.assert_not_called()
            (root / "user").write_text("0.3.3\n")
            launch.main(["user-setup"])
            terminal.assert_called_once_with("/usr/local/bin/kinobu", "user")

    def test_unknown(self):
        """An unknown name prints the usage."""
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(launch.main(["fly"]), 1)


class TestTexts(unittest.TestCase):
    """The translations."""

    def test_same_keys_everywhere(self):
        """Every language has every text of Seasons, and no file repeats a key."""
        def pairs(items):
            keys = [k for k, _ in items]
            self.assertEqual(len(keys), len(set(keys)))
            return dict(items)

        english = set(json.loads((I18N / "en.json").read_text())["seasons"])
        for file in I18N.glob("*.json"):
            data = json.loads(file.read_text(), object_pairs_hook=pairs)
            self.assertEqual(set(data.get("seasons", {})), english, file.name)

    def test_no_qwen_texts(self):
        """Qwen3-TTS's texts are gone."""
        for file in I18N.glob("*.json"):
            self.assertNotIn("tier_qwen", file.read_text())


if __name__ == "__main__":
    unittest.main()
