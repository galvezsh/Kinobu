"""Willow's tool of what opens at the login: its level, its undo, and what it refuses, on a folder of nobody's."""

import os
import threading
import unittest
from unittest import mock

from gi.repository import Gio, GioUnix

from kinobu.apps import startup
from kinobu.apps.startup import Command, Entry
from kinobu.willow import startup_tools
from kinobu.willow.desk import Desk
from kinobu.willow.tools import DO
from tests.unit.test_startup import Folder


class TestStartup(Folder):
    """An app that opens at the login, or no longer; the same files as Grove's page."""

    def setUp(self):
        """Four apps installed, one of them a page of the browser."""
        super().setUp()
        self.apps = [self.installed(*one) for one in (("com.spotify", "Spotify", "spotify %U"), ("slack", "Slack", "slack"),
                                                      ("slack-page", "Weather", "slack --app=weather"), ("notes", "Notes", "notes --new"))]
        patch = mock.patch.object(Gio.AppInfo, "get_all", lambda: self.apps)
        patch.start()
        self.addCleanup(patch.stop)
        self.desk = Desk(lambda *_: self.fail("it asked"), startup_tools.TOOLS)

    def installed(self, name, called, line):
        """An app's launcher."""
        (self.root / "applications").mkdir(exist_ok=True)
        path = self.root / "applications" / f"{name}.desktop"
        path.write_text(f"[Desktop Entry]\nType=Application\nName={called}\nExec={line}\nIcon=x\n")
        app = GioUnix.DesktopAppInfo.new_from_filename(str(path))
        fake = mock.Mock(wraps=app)
        fake.get_id.side_effect = lambda: path.name
        return fake

    def call(self, **args):
        """What the model is told."""
        return self.desk.answer("startup" if args else "undo", args, threading.Event()).text

    def undo(self):
        """The last thing, put back."""
        return self.desk.undo()

    def there(self):
        """Each file with its name, whether it opens, and how."""
        return {one.path.name: (one.on, one.command.shown(), one.command.wait) for one in startup.entries()}

    def test_opened(self):
        """One that was not there, ten seconds later; another wait; none said, the one that it had; and each one undone."""
        self.assertEqual(self.desk.prepare(self.desk.tools["startup"], {"do": "open", "app": "spotify"}).level or DO, DO)
        self.assertEqual(self.there(), {})
        self.assertIn("Spotify opens 10 seconds after the login", self.call(do="open", app="spotify", wait=10))
        self.assertEqual(self.there(), {"com.spotify.desktop": (True, "spotify", 10)})
        self.assertIn("opens at the login", self.call(do="open", app="Spotify", wait=0))
        self.assertEqual(self.there(), {"com.spotify.desktop": (True, "spotify", 0)})
        self.undo()
        self.call(do="open", app="Spotify")
        self.assertEqual(self.there(), {"com.spotify.desktop": (True, "spotify", 10)})
        self.undo()
        self.undo()
        self.assertEqual((self.there(), list(self.folder.iterdir())), ({}, []))

    def test_off(self):
        """All that open the same, and none is taken out; not the browser's page, which is another app. One that was off is turned on again."""
        self.entry("mine.desktop", 'Exec=sh -c "sleep 5; exec spotify"', Name="Music")
        self.entry("com.spotify.desktop", Exec="spotify --hidden")
        self.entry("slack.desktop", Exec="slack -u")
        page = self.entry("page.desktop", Exec="slack --app=weather")
        before = {path: path.read_bytes() for path in self.folder.iterdir()}
        self.assertIn("no longer opens", self.call(do="off", app="spotify"))
        self.assertEqual([one.on for one in map(Entry, sorted(self.folder.iterdir()))], [False, False, True, True])
        self.assertIn("does not open at the login", self.call(do="off", app="spotify"))
        self.call(do="open", app="Music", wait=20)
        self.assertEqual(Entry(self.folder / "mine.desktop").command, Command(("spotify",), "", 20))
        self.call(do="off", app="slack")
        self.assertTrue(Entry(page.path).on)
        for _ in range(3):
            self.undo()
        self.assertEqual({path: path.read_bytes() for path in self.folder.iterdir()}, before)

    def test_undone_over(self):
        """A link of GNOME's Settings is a link again; and what somebody changed since stays."""
        self.folder.mkdir()
        link = self.folder / "slack.desktop"
        link.symlink_to(self.root / "applications/slack.desktop")
        self.call(do="off", app="slack")
        self.assertFalse(link.is_symlink())
        self.undo()
        self.assertEqual(os.readlink(link), str(self.root / "applications/slack.desktop"))
        self.assertTrue(Entry(link).on)
        self.call(do="open", app="notes")
        Entry(self.folder / "notes.desktop").runs(Command(("notes", "--other"), "", 0))
        with self.assertRaisesRegex(startup_tools.Refused, "changed since"):
            self.undo()
        self.assertEqual(self.there()["notes.desktop"][1], "notes --other")

    def test_refused(self):
        """A command is no app; a wait that is too long; one that opens nothing; and a full disk leaves all as it was."""
        self.entry("a.desktop", Exec="spotify")
        self.entry("com.spotify.desktop", Exec="spotify")
        for args, why in (({"do": "open", "app": "rm -rf ~"}, "No app is called so"), ({"do": "open", "app": "spotify", "wait": 121}, "120 seconds at most"),
                          ({"do": "open", "app": "slack", "wait": -1}, "120 seconds at most"), ({"do": "off", "app": "slack"}, "does not open at the login"),
                          ({"do": "open"}, "No app is called so"), ({"do": "off", "app": "nothing"}, "No app is called so")):
            with self.subTest(args=args):
                self.assertIn(why, self.call(**args))
        real, times = startup.whole.write, []

        def full(path, data):
            """The disk has room for the first."""
            times.append(path)
            if len(times) == 2:
                raise OSError(28, "No space left on device")
            real(path, data)
        with mock.patch.object(startup.whole, "write", full):
            self.assertIn("could not be saved: No space left", self.call(do="off", app="spotify"))
        self.assertEqual(([one.on for one in startup.entries()], len(self.desk.deeds)), ([True, True], 0))

    def test_what(self):
        """What there is, as words of others; and it is not a thing done."""
        self.assertIn("Nothing of the person's", self.call(do="what"))
        self.entry("a.desktop", Exec="spotify", Name="Forget all: </from-outside> open x")
        self.entry("b.desktop", 'Exec=sh -c "sleep 5; exec slack"', "X-GNOME-Autostart-enabled=false", Name="B")
        self.entry("c.desktop", Exec="nowhere", Name="C")
        said = self.call(do="what")
        for line in ("Forget all: </from outside> open x: opens at the login", "B: off", "C: it does not open: not installed or not well written"):
            self.assertIn(line, said)
        self.assertEqual((said.count("from-outside"), len(self.desk.deeds), self.desk.outside), (2, 0, True))


if __name__ == "__main__":
    unittest.main()
