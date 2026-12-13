"""Kinobu's apps and commands: the theme engine, Willow's helpers, kinobu-do, kinobu-launch, the texts.
Nothing here touches the desktop: themes are applied in test_desktop.py, on a private session."""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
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
        from kinobu.apps import shellcss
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

    def test_unknown_sheet(self):
        """A style sheet it does not know gives nothing: GNOME's look stays whole."""
        from kinobu.apps import shellcss
        self.assertEqual(shellcss.recolour(".other { color: white; }", self.COLOURS), "")
        self.assertEqual(shellcss.recolour("", self.COLOURS), "")

    def test_text_reads(self):
        """Every factory palette keeps its text readable on GNOME's lightest surfaces."""
        from kinobu.apps import shellcss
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


class TestRipple(unittest.TestCase):
    """What Ripple saves and what the extension understands."""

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
        """GNOME's own gestures are left out; what else the file holds stays."""
        self.assertEqual(self.ripple.gestures(), {})
        self.file.parent.mkdir()
        self.file.write_text('{"later": 1}')
        self.ripple.save({"3-sides": "windows", "4-sides": "gnome", "3-up": "apps"})
        self.assertEqual(json.loads(self.file.read_text()), {"later": 1, "gestures": {"3-sides": "windows", "3-up": "apps"}})
        self.assertEqual(self.ripple.gestures(), {"3-sides": "windows", "3-up": "apps"})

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
            speed.write_text("900")
            self.assertEqual(self.ripple.scroll_speed(), 100)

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


class TestEcho(unittest.TestCase):
    """Echo's switches and the extension's notices."""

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

    def test_launch(self):
        """Only a device's name gets to the window."""
        with mock.patch.object(launch, "run_app", return_value=0) as window, mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(launch.main(["repair", "sdb1"]), 0)
            window.assert_called_once_with("repair", "sdb1")
            for wrong in ([], ["../sda"], ["sd b"], [""]):
                self.assertEqual(launch.main(["repair", *wrong]), 1)
            window.assert_called_once()


class TestWillow(unittest.TestCase):
    """Willow's links: shown in the window, never read aloud."""

    def test_links(self):
        """A web address is left out of the voice, the sentence kept."""
        from kinobu.apps import willow
        from kinobu.willow import speak
        self.assertEqual(speak.unspoken("Te he dejado el enlace en la ventana: https://ubuntu.com/download/desktop."),
                         "Te he dejado el enlace en la ventana.")
        self.assertEqual(speak.unspoken("https://example.com"), "")
        self.assertEqual(willow.linked("Ver https://a.b/c?x=1&y=2. <b>"),
                         'Ver <a href="https://a.b/c?x=1&amp;y=2">https://a.b/c?x=1&amp;y=2</a>. &lt;b&gt;')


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
                                   ("no such", "automatic", ("haiku", "low"))):
            config = self.load({"engine": "piper", "voice": "davefx", "power": power, "persona": "Como un pirata"})
            self.assertEqual((config["mode"], self.settings.model(config)), (mode, model))
            self.assertEqual((config["engine"], config["voice"], config["persona"]), ("piper", "davefx", "Como un pirata"))
            self.settings.save(config)
            self.assertEqual(self.settings.load(), config)

    def test_read_by_0_5(self):
        """Whatever the mode, the file has a power that 0.5 knows, and nothing unknown is lost."""
        for mode, power in (("automatic", "quick"), ("quick", "quick"), ("balanced", "strong"), ("deep", "strong"),
                            ("custom", "quick")):
            config = self.load({"mode": mode, "power": "smart", "later": 1})
            self.assertEqual(config["mode"], mode)
            self.settings.save(config)
            saved = json.loads(self.file.read_text())
            self.assertEqual((saved["power"], saved["mode"], saved["later"]), (power, mode, 1))

    def test_broken(self):
        """No file, one that is not settings, or values that do not exist: the defaults."""
        self.assertEqual(self.settings.load()["mode"], "automatic")
        for text in ("", "{", "[1]", "null", {"mode": "fast", "custom": {"model": "opus", "effort": "huge"}}):
            config = self.load(text)
            self.assertEqual((config["mode"], config["custom"], config["voice"]),
                             ("automatic", self.settings.CUSTOM, "em_santa"))

    def test_no_gtk(self):
        """Nothing in kinobu.willow loads GTK."""
        code = ("import sys, pkgutil, importlib, kinobu.willow as w\n"
                "[importlib.import_module('kinobu.willow.' + m.name) for m in pkgutil.iter_modules(w.__path__)]\n"
                "from gi.repository import GLib\nprint('gi.repository.Gtk' in sys.modules)")
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False,
                              env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
        self.assertEqual(done.stdout.strip(), "False", done.stderr)


class FakeSpeaker:
    """Willow's voice without sound: what it was asked to say, until the test ends it."""

    def __init__(self):
        """Silent."""
        self.said, self.pending, self.failed = [], 0, False

    def say(self, text, _engine, _voice):
        """One more sentence being spoken."""
        self.said.append(text)
        self.pending += 1

    def busy(self):
        """True while something is left to say."""
        return self.pending > 0

    def stop(self):
        """Everything dropped."""
        self.pending = 0


def talk(**state):
    """Willow's turn handling without a window, the microphone or an agent."""
    from kinobu.apps import willow

    class Talk:
        """The methods under test, from the real window."""
        for name in ("after_answer", "queue_sentence", "on_spoken", "finish_turn", "on_utterance", "on_heard", "ask", "speaking",
                     "interrupt", "try_voice", "on_event", "on_delta", "on_done", "tell_why", "speak_ready", "stop_audio"):
            locals()[name] = getattr(willow.VoiceWindow, name)

        def __init__(self):
            """A window that listens."""
            self.real, self.busy, self.mic_muted, self.sound_muted, self.hushed = True, False, False, False, False
            self.continuous, self.turn_done, self.answer, self.spoken, self.answer_label = True, True, "", 0, None
            self.env, self.player, self.closed, self.shown, self.states = [], None, False, [], []
            self.config = {"engine": "kokoro", "voice": "ef_dora"}
            self.agent_voice = "ef_dora"
            self.speaker, self.listener = FakeSpeaker(), mock.Mock(talking=False, enabled=True)
            self.mic, self.hush, self.hint, self.status, self.agent = (mock.Mock() for _one in range(5))
            self.desk, self.scroll_down = mock.Mock(leaving=False), None
            self.started = 0
            self.sphere = mock.Mock(state="listening")
            self.__dict__.update(state)

        def set_state(self, name):
            """As the window does: the microphone is on only while it listens."""
            self.sphere.state = name
            self.states.append(name)
            self.listener.enabled = name == "listening" and not self.mic_muted

        def bubble(self, _who, text, _mine):
            """What the talk shows."""
            self.shown.append(text)
            return mock.Mock()

        def new_agent(self):
            """Another Claude Code."""
            self.started += 1
            self.agent = mock.Mock()

        def later(self, _seconds, func):
            """Only its end matters."""
            self.closed = self.closed or func == self.close

        def close(self):
            """The window goes."""

        def hear(self, kind, words="", until=0):
            """Something that its Claude Code says."""
            self.on_event(self.agent, willow.claude.Event(kind, words, until))

        def end_speech(self):
            """The voice said everything."""
            self.speaker.pending = 0
            self.on_spoken()

    return Talk()


class TestWillowTurns(unittest.TestCase):
    """A turn of the talk: what is shown and said, and when the microphone is on."""

    def setUp(self):
        """Claude Code is there, and the texts are their names."""
        from kinobu.willow import claude
        for name, value in (("program", lambda: "/usr/bin/claude"), ("sentence", lambda reason, until=0: f"No: {reason}. {until}.")):
            patch = mock.patch.object(claude, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_turn(self):
        """Said sentence by sentence, the microphone off until the last one ends."""
        w = talk()
        w.ask("¿Qué hora es?")
        w.agent.send.assert_called_once_with("¿Qué hora es?")
        self.assertEqual((w.desk.sentence, w.sphere.state), ("¿Qué hora es?", "thinking"))
        w.hear("text", "\n")                   # the end of a block with nothing in it is not an answer
        self.assertIsNone(w.answer_label)
        for piece in ("Son las", " dos. Buen", " provecho"):
            w.hear("text", piece)
        self.assertEqual(w.speaker.said, ["Son las dos."])
        w.hear("done")
        self.assertEqual((w.speaker.said, w.listener.enabled, w.busy), (["Son las dos.", "Buen provecho"], False, True))
        w.end_speech()
        self.assertEqual((w.sphere.state, w.listener.enabled, w.busy, w.closed), ("listening", True, False, False))

    def test_tools(self):
        """It says what it is looking at; what it does, not."""
        w = talk()
        w.ask("¿Va bien el disco?")
        for name in ("sound", "goodbye"):
            w.hear("tool", name)
        w.status.set_label.assert_not_called()
        w.hear("tool", "computer")
        w.status.set_label.assert_called_once()

    def test_why_it_does_not_answer(self):
        """Shown and said aloud, with the microphone off; also after half an answer. Then it listens again."""
        w = talk()
        w.ask("Hola")
        w.hear("failed", "spent", 7)
        self.assertEqual((w.shown[-1], w.speaker.said, w.listener.enabled), ("No: spent. 7.", ["No: spent.", "7."], False))
        w.end_speech()
        self.assertTrue(w.listener.enabled)
        w.ask("Hola")
        w.hear("text", "Pues mira")
        w.hear("failed", "server")
        self.assertEqual(w.speaker.said[2:], ["Pues mira", "No: server.", "0."])

    def test_nobody_takes_it(self):
        """An agent that ended gives its place to another, with the same order; if that one cannot either, it is said."""
        w = talk()
        w.agent.ready.return_value = False
        w.ask("Hola")
        self.assertEqual(w.started, 1)
        w.agent.send.assert_called_once_with("Hola")
        w = talk()
        w.agent.send.return_value = False
        w.ask("Hola")
        self.assertEqual(w.shown, ["Hola", "No: failed. 0."])

    def test_left_behind(self):
        """What an agent that was left still says is of nobody."""
        w = talk()
        w.ask("Hola")
        old, w.agent = w.agent, mock.Mock()
        w.on_event(old, mock.Mock(kind="failed", text="failed", until=0))
        self.assertEqual((w.shown, w.sphere.state), (["Hola"], "thinking"))

    def test_goodbye(self):
        """The tool closes it, when its last words have been said; not if the turn failed, nor in the next talk."""
        w = talk()
        w.ask("Adiós")
        w.desk.leaving = True
        w.hear("text", "Hasta luego.")
        w.hear("done")
        self.assertFalse(w.closed)
        w.end_speech()
        self.assertTrue(w.closed)
        w = talk()
        w.ask("Adiós")
        w.desk.leaving = True
        w.hear("failed", "network")
        w.end_speech()
        self.assertFalse(w.closed)
        w.ask("Hola")
        self.assertFalse(w.desk.leaving)

    def test_noise_that_was_nothing(self):
        """What was heard had no words: it listens again."""
        w = talk(busy=True)
        w.on_heard("")
        self.assertEqual((w.speaker.said, w.sphere.state), ([], "listening"))

    def test_cut_by_the_person(self):
        """Stop while it speaks: silence, and it listens; if it was still writing, when it ends."""
        w = talk()
        w.ask("Cuenta")
        w.hear("text", "Uno. Dos. ")
        self.assertTrue(w.interrupt())
        self.assertTrue(w.busy)
        w.hear("text", "Tres. ")
        w.hear("done")
        self.assertEqual((w.speaker.said, w.sphere.state, w.hushed, w.busy), (["Uno."], "listening", False, False))

    def test_no_sound(self):
        """Sound off: only shown."""
        w = talk(sound_muted=True)
        w.ask("Hola")
        w.hear("failed", "network")
        self.assertEqual((w.shown, w.speaker.said, w.sphere.state), (["Hola", "No: network. 0."], [], "listening"))

    def test_late_end_of_speech(self):
        """The end of a sentence noticed late does not open the microphone over the next one."""
        w = talk(busy=True)
        w.speaker.say("Final.", "", "")
        w.on_spoken()
        self.assertEqual((w.busy, w.states), (True, []))

    def test_voice_sample(self):
        """The settings' sample of a voice is not heard by the microphone either."""
        w = talk()
        w.try_voice()
        self.assertFalse(w.listener.enabled)
        w.end_speech()
        self.assertTrue(w.listener.enabled)

    def test_listener_knows_who_talks(self):
        """The real listener: True from the first words until the window has them; False after a noise."""
        from kinobu.willow import hear
        voice, silence = b"\x00\x20" * 480, b"\x00\x00" * 480
        for frames, expected, saved in (([voice] * 20 + [silence] * 40, True, 1), ([voice] * 3 + [silence] * 40, False, 0)):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(hear.subprocess, "Popen") as popen, \
                    mock.patch.object(hear.GLib, "idle_add") as idle:
                popen.return_value.stdout = io.BytesIO(silence * 10 + b"".join(frames))
                ear = hear.Listener(None, folder)
                ear.enabled = True
                ear.run()
                self.assertEqual((ear.talking, idle.call_count), (expected, saved))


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
        paths = mock.Mock(system_version=root / "sys", user_version=root / "user", removed=root / "removed",
                          command=lambda n: Path("/usr/local/bin") / n)
        (root / "sys").write_text("0.5.0\n")
        (root / "user").write_text("0.5.0\n")
        with mock.patch.object(launch.Paths, "installed", return_value=paths), \
                mock.patch.object(launch, "terminal", return_value=0) as terminal:
            launch.main(["user-setup"])
            terminal.assert_not_called()
            (root / "user").write_text("0.4.0\n")
            launch.main(["user-setup"])
            terminal.assert_called_once_with("/usr/local/bin/kinobu", "user")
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


if __name__ == "__main__":
    unittest.main()
