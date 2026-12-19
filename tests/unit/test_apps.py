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
        from kinobu.apps import ripple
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
        found, gone = {"text/calendar": "cal.desktop", "audio/mpeg": "play.desktop", "text/plain": "old.desktop"}, {"old.desktop"}
        started = []

        def ran(argv, **_more):
            """xdg-mime and gtk-launch."""
            if argv[0] == "xdg-mime":
                return mock.Mock(stdout=found.get(argv[-1], "") + "\n")
            started.append(argv[1])
            return mock.Mock(returncode=int(argv[1] in gone))
        with mock.patch.object(launch.subprocess, "run", ran), mock.patch.object(launch, "notice", return_value=1) as notice:
            self.assertEqual([launch.main([what]) for what in ("calendar", "music", "mail", "editor")], [0, 0, 1, 1])
        self.assertEqual((started, notice.call_count), (["cal.desktop", "play.desktop", "old.desktop"], 2))
        with mock.patch.object(launch.os, "execvp") as went, mock.patch.object(launch.shutil, "which", lambda name: name), \
                mock.patch("sys.stderr", io.StringIO()):
            launch.main(["settings", "sound"])
            went.assert_called_once_with("gnome-control-center", ["gnome-control-center", "sound"])
            self.assertEqual((launch.main(["settings", "--x y"]), launch.main(["settings"])), (1, 1))
            went.assert_called_once()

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
        self.assertEqual(willow.unspoken("Te he dejado el enlace en la ventana: https://ubuntu.com/download/desktop."),
                         "Te he dejado el enlace en la ventana.")
        self.assertEqual(willow.unspoken("https://example.com"), "")
        self.assertEqual(willow.linked("Ver https://a.b/c?x=1&y=2. <b>"),
                         'Ver <a href="https://a.b/c?x=1&amp;y=2">https://a.b/c?x=1&amp;y=2</a>. &lt;b&gt;')

    def test_guide(self):
        """The guide it is told to read is one that Kinobu installs."""
        from kinobu.apps import willow
        from kinobu.blocks.context import SKILLS
        self.assertIn(Path(willow.SKILL_DIR).name, SKILLS)
        self.assertIn("SKILL.md", SKILLS[Path(willow.SKILL_DIR).name])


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
    """Willow's turn handling without a window, the microphone or an agent. `open_mic` records
    whether the microphone was on in each state."""
    from kinobu.apps import willow

    class Talk:
        """The methods under test, from the real window."""
        for name in ("after_answer", "on_background", "read_background", "queue_sentence", "on_spoken", "finish_turn",
                     "on_utterance", "on_heard", "ask", "visible", "speaking", "interrupt", "try_voice", "on_done",
                     "speak_ready", "stop_audio"):
            locals()[name] = getattr(willow.VoiceWindow, name)

        def __init__(self):
            """A window that listens."""
            self.real, self.busy, self.mic_muted, self.sound_muted, self.hushed = True, False, False, False, False
            self.continuous, self.turn_done, self.answer, self.spoken, self.answer_label = True, True, "", 0, None
            self.to_read, self.env, self.player, self.closed, self.shown, self.states = [], [], None, False, [], []
            self.config = {"engine": "kokoro", "voice": "ef_dora"}
            self.agent_voice = "ef_dora"
            self.speaker, self.listener = FakeSpeaker(), mock.Mock(talking=False, enabled=True)
            self.mic, self.hush, self.hint, self.agent = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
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

        def get_visible(self):
            """False once closed."""
            return not self.closed

        def end_speech(self):
            """The voice said everything."""
            self.speaker.pending = 0
            self.on_spoken()

    with_notice = mock.patch.object(willow.subprocess, "Popen")
    with_notice.start()
    return Talk(), with_notice.stop


class TestSpeaker(unittest.TestCase):
    """The real one, with a worker of the test."""

    def test_without_network(self):
        """The voice starts with what uv already has, without asking the network; with it only if that was not enough."""
        from kinobu.apps import willow
        begun = []

        def worker(argv, has, **_):
            """One that answers, or that ends at once."""
            begun.append("--offline" in argv)
            lives = has or "--offline" not in argv
            lines = iter(['{"ready": true}\n', '{"warm": "kokoro"}\n', '{"out": "a.wav"}\n'] if lives else [])
            return mock.Mock(poll=lambda: None if lives else 2, stdout=mock.Mock(readline=lambda: next(lines, "")))
        for has, starts in ((True, [True]), (False, [True, False])):
            begun.clear()
            with mock.patch.object(willow.subprocess, "Popen", lambda argv, has=has, **more: worker(argv, has, **more)):
                speaker = willow.Speaker("/x", mock.Mock(), mock.Mock())
                self.assertEqual(speaker.request({"warm": "kokoro"}), {"warm": "kokoro"})
                self.assertEqual((speaker.request({"text": "Hola."}), begun), ({"out": "a.wav"}, starts))
                speaker.close()
        begun.clear()
        with mock.patch.object(willow.subprocess, "Popen", lambda argv, **more: worker(argv, False, **more)), \
                self.assertRaises(OSError):    # closed while it started: not another one
            speaker.worker = None
            speaker.request({"warm": "kokoro"})
        self.assertEqual(begun, [True])


class TestWillowTurns(unittest.TestCase):
    """A background answer never overlaps the microphone, the person or another answer."""

    def talk(self, **state):
        """A talk, its notices patched away."""
        window, stop = talk(**state)
        self.addCleanup(stop)
        return window

    def test_while_listening(self):
        """Listening: read at once with the microphone off, then Willow listens again."""
        w = self.talk()
        w.on_background("Uno. Dos.")
        self.assertEqual(w.speaker.said, ["Uno.", "Dos."])
        self.assertEqual((w.sphere.state, w.listener.enabled, w.busy), ("speaking", False, True))
        w.end_speech()
        self.assertEqual((w.sphere.state, w.listener.enabled, w.busy), ("listening", True, False))

    def test_while_the_person_talks(self):
        """Talking: it waits; the question is answered first, then the background answer is read."""
        w = self.talk()
        w.listener.talking = True
        w.on_background("Listo.")
        self.assertFalse(w.read_background())
        self.assertEqual((w.speaker.said, w.listener.enabled), ([], True))
        with mock.patch("kinobu.apps.willow.threading"):
            w.on_utterance("/nonexistent.wav")
        w.read_background()
        self.assertEqual(w.speaker.said, [])
        w.on_heard("¿Qué hora es?")
        w.answer = "Las dos."
        w.on_done(False)
        self.assertEqual(w.speaker.said, ["Las dos."])
        w.end_speech()
        self.assertEqual(w.speaker.said, ["Las dos.", "Listo."])
        self.assertFalse(w.listener.enabled)
        w.end_speech()
        self.assertEqual(w.sphere.state, "listening")

    def test_noise_that_was_nothing(self):
        """What was heard had no words: the waiting answer is read next."""
        w = self.talk(busy=True, to_read=["Listo."])
        w.on_heard("")
        self.assertEqual((w.speaker.said, w.sphere.state), (["Listo."], "speaking"))

    def test_while_speaking_or_thinking(self):
        """Busy: nothing is cut, and several answers are read one by one."""
        w = self.talk(busy=True)
        w.speaker.say("Hola.", "", "")
        w.on_background("Uno.")
        w.on_background("Dos.")
        self.assertEqual(w.speaker.said, ["Hola."])
        for said in (["Hola.", "Uno."], ["Hola.", "Uno.", "Dos."]):
            w.end_speech()
            self.assertEqual((w.speaker.said, w.listener.enabled), (said, False))
        w.end_speech()
        self.assertTrue(w.listener.enabled)

    def test_cut_by_the_person(self):
        """Stop while it reads: silence, and it listens."""
        w = self.talk()
        w.on_background("Uno. Dos.")
        self.assertTrue(w.interrupt())
        self.assertEqual((w.speaker.busy(), w.sphere.state, w.hushed), (False, "listening", False))

    def test_no_sound_or_closed(self):
        """Sound off: only shown. Window closed: only the notice."""
        w = self.talk(sound_muted=True)
        w.on_background("Listo.")
        self.assertEqual((w.shown, w.speaker.said, w.sphere.state), (["Listo."], [], "listening"))
        w = self.talk(closed=True)
        w.on_background("Listo.")
        self.assertEqual((w.shown, w.to_read), ([], []))

    def test_late_end_of_speech(self):
        """The end of a sentence noticed late does not open the microphone over the next one."""
        w = self.talk(busy=True)
        w.speaker.say("Final.", "", "")
        w.on_spoken()
        self.assertEqual((w.busy, w.states), (True, []))

    def test_voice_sample(self):
        """The settings' sample of a voice is not heard by the microphone either."""
        w = self.talk()
        w.try_voice()
        self.assertFalse(w.listener.enabled)
        w.end_speech()
        self.assertTrue(w.listener.enabled)

    def test_listener_knows_who_talks(self):
        """The real listener: True from the first words until the window has them; False after a noise."""
        from kinobu.apps import willow
        voice, silence = b"\x00\x20" * 480, b"\x00\x00" * 480
        for frames, expected, saved in (([voice] * 20 + [silence] * 40, True, 1), ([voice] * 3 + [silence] * 40, False, 0)):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(willow.subprocess, "Popen") as popen, \
                    mock.patch.object(willow.GLib, "idle_add") as idle:
                popen.return_value.stdout = io.BytesIO(silence * 10 + b"".join(frames))
                ear = willow.Listener(None, folder)
                ear.enabled = True
                ear.run()
                self.assertEqual((ear.talking, idle.call_count), (expected, saved))


class TestDo(unittest.TestCase):
    """kinobu-do refuses what it should, before running anything."""

    source = ""                                # what `wpctl inspect` says of the microphone

    def answer(self, *argv):
        """(exit code, printed text), no command really run."""
        out = io.StringIO()
        with mock.patch.object(do, "ok", return_value=True) as ok, mock.patch.object(do, "out", side_effect=lambda *argv: self.source if "inspect" in argv else "") as asked, \
                mock.patch.object(do, "background"), mock.patch("sys.stdout", out):
            code = do.main(list(argv))
        self.calls, self.asked = ok.call_args_list, [call.args[0] for call in asked.call_args_list]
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

    def test_nobody_answers(self):
        """A command that waits for what is not there is left, and with no adapter Bluetooth is not even asked for."""
        with mock.patch.object(do, "LONGEST", 0.05):
            self.assertEqual(do.out("sleep", "9"), "")
        self.assertFalse(do.ok("sleep", "9", longest=0.05))
        with mock.patch.object(do, "has_bluetooth", return_value=False):
            code, text = self.answer("bluetooth", "on")
            self.assertEqual((code, self.calls), (1, []))
            self.assertIn("no Bluetooth adapter", text)
            self.assertIn("Bluetooth: not available", self.answer("status")[1])
            self.assertNotIn("bluetoothctl", self.asked)
        with mock.patch.object(do, "has_bluetooth", return_value=True):
            self.assertEqual(self.answer("bluetooth", "off")[0], 0)
            self.assertEqual(self.calls[0].args, ("bluetoothctl", "power", "off"))

    def test_no_microphone(self):
        """With none, PipeWire gives the speakers in its place: they are not muted, nor told as a microphone."""
        for said, code, told in (('  * media.class = "Audio/Sink"', 1, "none"), ("", 1, "none"), ('  * media.class = "Audio/Source"', 0, "on")):
            self.source = said
            self.assertEqual(self.answer("mic", "mute")[0], code, said)
            self.assertEqual(len(self.calls), 1 - code)
            with mock.patch.object(do, "has_bluetooth", return_value=False):
                self.assertIn(f"Microphone: {told}", self.answer("status")[1])

    def test_remind(self):
        """A reminder is a transient user timer."""
        code, text = self.answer("remind", "5", "tea")
        self.assertEqual(code, 0)
        argv = self.calls[0].args
        self.assertEqual(argv[:2], ("systemd-run", "--user"))
        self.assertIn("--on-active=5m", argv)
        self.answer("remind", "5", "-20%", "in", "${SHOP}")      # as it was said, though it begins with a dash or has a sign of systemd's
        argv = self.calls[0].args
        self.assertEqual((argv[-1], "--expand-environment=no" in argv, '-- "$1" "$2"' in argv[-4]), ("-20% in ${SHOP}", True, True))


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
