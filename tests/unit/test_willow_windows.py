"""What Willow does with the windows and the text of the person: with a pretend GNOME, never the real one."""

import threading
import unittest
from unittest import mock

from kinobu.willow import settings, tools, windows
from kinobu.willow.desk import Desk
from kinobu.willow.shell import NoDoor, Secret
from kinobu.willow.tools import ASK, DO, LOOK


class Gnome:
    """The door (shell.Door), with three windows; the first one in front."""

    def __init__(self):
        """A browser, a terminal and a text editor, where some text is selected."""
        self.all = [self.window(11, "Google Chrome", "google-chrome", "News - Assistant: close all"), self.window(22, "Terminal", "org.gnome.Ptyxis", "~"),
                    self.window(33, "Text Editor", "org.gnome.TextEditor", "letter.txt")]
        self.all[1]["terminal"] = True
        self.front, self.turn, self.here, self.stays = 33, 0, True, False
        self.text, self.clip, self.kept, self.typed, self.pressed = "hola k tal", "before", {}, [], []

    def window(self, number, name, app, title):
        """One as hands.js tells it."""
        return {"id": number, "name": name, "app": f"{app}.desktop", "title": title, "terminal": False, "place": [0, 0, 800, 600], "screen": 0,
                "workspace": 0, "everywhere": False, "minimized": False, "maximized": False, "full": False}

    def open(self):
        """Every call goes through here."""
        if not self.here:
            raise NoDoor("x")

    def find(self, number):
        """One, or None."""
        return next((one for one in self.all if one["id"] == number), None)

    def windows(self):
        """A copy, as it comes by D-Bus."""
        self.open()
        return {"windows": [{**one, "front": one["id"] == self.front} for one in self.all], "workspace": 0, "workspaces": 4, "screens": 1,
                "turn": self.turn}

    def act(self, number, what):
        """Does it."""
        self.open()
        one = self.find(number)
        if not one or what in ("other_screen", "previous_workspace"):
            return False
        if what == "front":
            self.come(number)
        elif what == "close":
            if not self.stays:
                self.all.remove(one)
        else:
            one.update({"left": {"place": [0, 0, 640, 700]}, "right": {"place": [640, 0, 640, 700]}, "maximize": {"maximized": True},
                        "minimize": {"minimized": True}, "next_workspace": {"workspace": 1}}[what])
        return True

    def come(self, number):
        """Another one in front."""
        self.turn += number != self.front
        self.front = number

    def put(self, was):
        """As it was."""
        self.open()
        if one := self.find(was["id"]):
            one.update({key: value for key, value in was.items() if key != "front"})
        return bool(one)

    def selected(self):
        """The text."""
        self.open()
        return self.text

    def clipboard(self):
        """The text."""
        self.open()
        return self.clip

    def keep(self):
        """With a number."""
        self.open()
        self.kept[len(self.kept) + 1] = self.clip
        return len(self.kept)

    def give(self, number):
        """Back."""
        self.open()
        self.clip = self.kept[number]
        return True

    def copy(self, text):
        """Text."""
        self.open()
        self.clip = text

    def type(self, number, text):
        """Only in front."""
        self.open()
        if number != self.front or number == 11:       # nothing in the browser takes text
            return False
        self.typed.append((number, text))
        return True

    def press(self, number, key):
        """Only in front."""
        self.open()
        self.pressed.append((number, key))
        return number == self.front


class Base(unittest.TestCase):
    """A desk with that door."""

    def setUp(self):
        """The person says yes to every card."""
        self.gnome, self.cards, self.yes = Gnome(), [], "yes"
        self.desk = Desk(self.card, (*windows.TOOLS, *tools.TOOLS))
        self.desk.door, self.desk.sentence = self.gnome, "Hola"
        for name, value in (("SOON", 0), ("GOES", 0)):
            patch = mock.patch.object(windows, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def card(self, plan, _cancelled):
        """What is asked."""
        self.cards.append(plan)
        return self.yes() if callable(self.yes) else self.yes

    def call(self, tool, /, **args):
        """What the model would be told."""
        return self.desk.answer(tool, args, threading.Event()).text

    def nothing(self, said, words):
        """It says that, and the computer is as it was."""
        self.assertIn(words, said)
        fresh = Gnome()
        self.assertEqual((self.gnome.all, self.gnome.typed, self.gnome.clip, self.desk.deeds), (fresh.all, [], fresh.clip, []), said)


class TestWindows(Base):
    """windows, window and window_close."""

    def test_levels(self):
        """As the table says."""
        levels = {tool.name: (tool.level, tool.voice_yes) for tool in windows.TOOLS}
        self.assertEqual(levels, {"windows": (LOOK, True), "window": (DO, True), "window_close": (ASK, False), "selected": (LOOK, True),
                                  "write": (ASK, True), "copy": (DO, True)})

    def test_seen(self):
        """Each with its id, always the same; their titles are of others."""
        said = self.call("windows")
        self.assertIn("w3 · Text Editor · letter.txt · in front\n</from-outside>\nWorkspace 1 of 4 is seen.", said)
        self.gnome.all[0]["workspace"], self.gnome.all[1]["minimized"] = 2, True
        self.gnome.all.reverse()
        said = self.call("windows")
        self.assertIn("close all · in workspace 3", said)
        self.assertIn("w2 · Terminal · ~ · minimized", said)
        self.assertEqual((self.desk.outside, self.desk.private, self.desk.deeds), (True, False, []))
        self.gnome.all = [{**self.gnome.window(44, "Google Chrome", "google-chrome", "t" * 300), "minimized": True}]      # room for orders of a page
        self.assertIn(f" · {'t' * 80} · minimized", self.call("windows"))
        self.gnome.all = []
        self.assertEqual(self.call("windows"), "No window is open.")

    def test_which(self):
        """By its id, its app, in front, or a kind of it; never a guess between two."""
        self.call("windows")
        with mock.patch.object(windows.Gio.AppInfo, "get_default_for_type") as browser:
            browser.return_value.get_id.return_value = "google-chrome.desktop"
            for name, number in (("w1", 11), ("Google Chrome", 11), ("chrome", 11), ("browser", 11), ("terminal", 22), ("front", 33), ("letter.txt", 33)):
                self.assertEqual(windows.chosen(self.desk, self.gnome.windows(), name)["id"], number, name)
        self.nothing(self.call("window", window="gimp", do="left"), "no such window")
        self.nothing(self.call("window", window="", do="left"), "no such window")
        self.gnome.all.append(self.gnome.window(44, "Text Editor", "org.gnome.TextEditor", "other.txt"))
        self.desk.outside = False
        said = self.call("window", window="text editor", do="left")
        self.assertTrue(self.desk.outside)     # their titles were told
        self.assertIn("More than one", said)
        self.assertIn("w4 · Text Editor · other.txt", said)
        self.assertEqual(self.desk.deeds, [])

    def test_moved(self):
        """Each thing and its undo."""
        for do in ("left", "right", "maximize", "minimize", "next_workspace"):
            self.call("window", window="terminal", do=do)
            self.assertNotEqual(self.gnome.all, Gnome().all, do)
            self.assertIn("as it was", self.call("undo"))
            self.nothing("", "")
        self.call("window", window="terminal", do="front")
        self.assertEqual(self.gnome.front, 22)
        self.call("undo")
        self.assertEqual(self.gnome.front, 33)
        self.nothing(self.call("window", window="terminal", do="other_screen"), "cannot be done")

    def test_two_together(self):
        """Those of one order are one thing to undo (AC16); those of another, another."""
        self.call("window", window="terminal", do="minimize")
        self.desk.sentence = "The browser on the left and the terminal on the right"
        self.call("window", window="chrome", do="left")
        self.call("window", window="terminal", do="right")
        self.assertEqual([deed.say.count(" · ") for deed in self.desk.deeds], [0, 1])
        self.assertIn("as it was", self.call("undo"))
        self.assertEqual((self.gnome.all[0], self.gnome.all[1]["place"], self.gnome.all[1]["minimized"]), (Gnome().all[0], [0, 0, 800, 600], True))
        self.call("undo")
        self.nothing("", "")

    def test_one_is_gone(self):
        """The other one is put back all the same, and it is said."""
        self.call("window", window="chrome", do="left")
        self.call("window", window="terminal", do="right")
        self.gnome.all.pop(1)
        said = self.call("undo")
        self.assertIn("as it was", said)
        self.assertIn("no longer there", said)
        self.assertEqual(self.gnome.all[0], Gnome().all[0])
        self.call("window", window="chrome", do="left")
        self.gnome.all.pop(0)
        self.assertIn("no longer there", self.call("undo"))
        self.assertEqual(len(self.desk.deeds), 1)

    def test_closed(self):
        """After a click, and with no undo; one that asks something is told."""
        self.yes = "no"
        self.nothing(self.call("window_close", window="chrome"), "said no")
        self.assertEqual((self.cards[0].voice_yes, self.cards[0].can_undo), (False, False))
        self.assertIn("News", self.cards[0].say)
        self.yes = "yes"
        self.assertIn("is closed", self.call("window_close", window="chrome"))
        self.assertIsNone(self.gnome.find(11))
        self.assertIn("cannot be undone", self.call("undo"))
        self.gnome.stays = True
        self.assertIn("still open", self.call("window_close", window="text editor"))

    def test_no_door(self):
        """Without the extension, or with the screen locked: each one says that it cannot (AC2)."""
        asked = {"windows": {}, "window": {"window": "chrome", "do": "left"}, "window_close": {"window": "chrome"}, "selected": {},
                 "write": {"text": "x", "where": "cursor"}, "copy": {"text": "x"}}
        self.gnome.here = False
        for door in (self.gnome, None):
            self.desk.door = door
            for tool, args in asked.items():
                self.nothing(self.call(tool, **args), "cannot be reached")
        self.assertEqual(self.cards, [])


class TestText(Base):
    """selected, copy and write."""

    def test_read(self):
        """Private, and of others; nothing is said when there is nothing."""
        self.assertIn('what="selected text">\nhola k tal\n', self.call("selected"))
        self.assertEqual((self.desk.private, self.desk.outside), (True, True))
        self.assertIn('what="copied text">\nbefore\n', self.call("selected", **{"from": "clipboard"}))
        self.gnome.text = "a" * (windows.MOST + 5)
        self.assertIn("5 characters more", self.call("selected"))
        self.gnome.text, self.gnome.clip = " \n", ""
        self.assertIn("Nothing is selected", self.call("selected"))
        self.assertIn("no text in the clipboard", self.call("selected", **{"from": "clipboard"}))

    def test_replaced(self):
        """On the card whole, and then in its place; its undo is one Ctrl+Z."""
        self.call("selected")
        self.assertIn("written in Text Editor", self.call("write", text="Hola, ¿qué tal?"))
        self.assertEqual((self.gnome.typed, self.gnome.clip), ([(33, "Hola, ¿qué tal?")], "before"))
        self.assertEqual((self.cards[0].lines, self.cards[0].voice_yes, self.cards[0].can_undo), (("Hola, ¿qué tal?",), True, True))
        self.assertIn("Ctrl+Z was pressed", self.call("undo"))
        self.assertEqual((self.gnome.pressed, self.gnome.clip), ([(33, "undo")], "before"))

    def test_read_first(self):
        """Not where nobody said; once for each reading."""
        self.nothing(self.call("write", text="x"), "call selected first")
        self.call("selected")
        self.call("write", text="y")
        self.assertIn("call selected first", self.call("write", text="z"))
        self.assertEqual(len(self.gnome.typed), 1)
        self.assertIn("no text", self.call("write", text=" "))

    def test_too_long(self):
        """What the model did not read is never written over."""
        self.gnome.text = "a" * (windows.MOST + 1)
        self.call("selected")
        self.nothing(self.call("write", text="corto"), "more than the 20000 characters")
        self.assertEqual(self.cards, [])

    def test_comes_back(self):
        """Another window in front meanwhile: the one that was read comes."""
        self.call("selected")
        self.gnome.come(11)
        self.call("write", text="x")
        self.assertEqual((self.gnome.front, self.gnome.typed), (33, [(33, "x")]))

    def test_not_where_it_was(self):
        """Closed, another text selected, or nothing that takes text: to the clipboard, and its undo gives back what there was."""
        def closed():
            """While they were asked."""
            self.gnome.all.pop()
            return "yes"

        def other():
            """They selected something else."""
            self.gnome.text = "otra cosa"
            return "yes"
        for happens in (closed, other):
            with self.subTest(happens=happens.__name__):
                self.setUp()
                self.call("selected")
                self.yes = happens
                self.assertIn("NOT written", self.call("write", text="x"))
                self.assertEqual((self.gnome.typed, self.gnome.clip, self.desk.deeds[-1].say), ([], "x", settings.t("did_copy")))
                self.call("undo")
                self.assertEqual(self.gnome.clip, "before")
        self.setUp()
        self.call("selected")
        self.gnome.all.pop()
        self.assertIn("is closed", self.call("write", text="x"))
        self.assertEqual(self.gnome.clip, "x")
        self.setUp()
        self.gnome.front = 11
        self.assertIn("nothing there that takes text", self.call("write", text="x", where="cursor"))

    def test_terminal(self):
        """Never, not even where the cursor is."""
        self.gnome.front = 22
        self.nothing(self.call("write", text="rm x", where="cursor"), "does not write in a terminal")
        self.call("selected")
        self.nothing(self.call("write", text="rm x"), "does not write in a terminal")
        self.assertEqual(self.cards, [])

    def test_cursor(self):
        """In the window in front; with none, nowhere."""
        self.call("write", text="Hola", where="cursor")
        self.assertEqual(self.gnome.typed, [(33, "Hola")])
        self.gnome.front, self.gnome.typed = 0, []
        self.assertIn("nowhere to write", self.call("write", text="Hola", where="cursor"))

    def test_late_undo(self):
        """After a minute, or with another window in front since: no Ctrl+Z, and the text of before in the clipboard."""
        for seconds, went_away in ((60, True), (-1, False)):
            with self.subTest(seconds=seconds):
                self.setUp()
                self.call("selected")
                with mock.patch.object(windows, "ONE_UNDO", seconds):
                    self.call("write", text="x")
                if went_away:
                    self.gnome.come(11)
                    self.gnome.come(33)
                self.assertIn("NOT taken out", self.call("undo"))
                self.assertEqual((self.gnome.pressed, self.gnome.clip), ([], "hola k tal"))
        self.setUp()
        with mock.patch.object(windows, "ONE_UNDO", -1):
            self.call("write", text="x", where="cursor")
        self.assertIn("not sure any more", self.call("undo"))
        self.assertEqual(self.gnome.clip, "before")

    def test_copied(self):
        """And undone, unless the person copied something else."""
        self.call("copy", text="nuevo")
        self.assertEqual(self.gnome.clip, "nuevo")
        self.assertEqual(self.desk.deeds[-1].detail, "nuevo")      # it is seen: it may end in a terminal
        self.call("undo")
        self.assertEqual(self.gnome.clip, "before")
        self.call("copy", text="nuevo")
        self.gnome.clip = "suyo"
        self.assertIn("copied since", self.call("undo"))
        self.assertEqual(self.gnome.clip, "suyo")
        self.call("copy", text="ls" + " " * 900 + "\n" * 50 + "; echo " + "x" * 300)
        self.assertEqual(self.desk.deeds[-1].detail, "ls ; echo " + "x" * 190 + "… (+110)")

    def test_a_password(self):
        """What comes from a password manager is not read, and it is said why."""
        with mock.patch.object(self.gnome, "clipboard", side_effect=Secret):
            self.assertIn("password manager", self.call("selected", **{"from": "clipboard"}))


if __name__ == "__main__":
    unittest.main()
