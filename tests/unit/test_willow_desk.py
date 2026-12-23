"""Willow's desk and its MCP server: nothing that asks is done without its yes, and nobody else gets in."""

import contextlib
import io
import json
import os
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from kinobu.paths import runtime
from kinobu.willow import desk as desks
from kinobu.willow import server, tools
from kinobu.willow.desk import Desk
from kinobu.willow.tools import ADMIN, ASK, DO, LOOK, Done, Plan, Refused, Tool, takes

from .pretend_claude import Mcp

TEXT = {"type": "string"}


def until(true, seconds=5):
    """Waits for something that another thread does."""
    end = time.monotonic() + seconds
    while not true():
        if time.monotonic() > end:
            raise AssertionError("it never came")
        time.sleep(0.005)


class Card:
    """The person in front of the cards: answers at once with `answer`, or when it is given with `say`."""

    def __init__(self, answer=None):
        """With no answer, each card waits."""
        self.answer, self.seen, self.up, self.most = answer, [], 0, 0
        self.given = threading.Semaphore(0)

    def __call__(self, plan, cancelled):
        """What a window does: shows it, waits, takes it away."""
        self.seen.append(plan)
        self.up += 1
        self.most = max(self.most, self.up)
        while self.answer is None and not self.given.acquire(timeout=0.01) and not cancelled.is_set():
            pass
        self.up -= 1
        return self.answer or ("nobody" if cancelled.is_set() else self.word)

    def say(self, word):
        """Answers the card that is up."""
        self.word = word
        self.given.release()


class Base(unittest.TestCase):
    """A desk with a tool of each level that writes down what it does."""

    def setUp(self):
        """Nothing done yet."""
        self.did, self.card = [], Card()

    def tool(self, name="move", level=ASK, voice_yes=True, done=None, plan=None):
        """A tool that does nothing but say it."""
        def prepare(_desk, what=""):
            """What it would do."""
            def run(choice):
                """Does it."""
                self.did.append((name, what or choice))
                return done or Done(f"{name} done")
            return Plan(run, **{"say": f"{name} {what}?", **(plan or {})})
        return Tool(name, "For a test", takes(what=TEXT), level, prepare, voice_yes)

    def desk(self, *rows, answer=None):
        """A desk with these tools and the two of every talk."""
        self.card.answer = answer
        return Desk(self.card, (*rows, *tools.TOOLS))

    def call(self, desk, name, /, **args):
        """A call that nobody cancels."""
        return desk.answer(name, args, threading.Event()).text

    def later(self, desk, name, cancelled=None, **args):
        """A call on its own thread: (the thread, the list where its text will be)."""
        out = []
        thread = threading.Thread(target=lambda: out.append(desk.answer(name, args, cancelled or threading.Event()).text))
        thread.start()
        self.addCleanup(thread.join, 5)
        return thread, out


class TestLevels(Base):
    """Who decides."""

    def test_only_with_a_yes(self):
        """Levels 3 and 4 do nothing without a yes, whatever comes in its place; 1 and 2 do not ask."""
        for level in (ASK, ADMIN):
            for answer, text in (("no", desks.NO), ("else", desks.ELSE), ("nobody", desks.NOBODY),
                                 ("YES", desks.NOBODY), ("", desks.NOBODY), ("true", desks.NOBODY)):
                with self.subTest(level=level, answer=answer):
                    self.card = Card()
                    self.card.word = answer
                    self.card.given.release()
                    self.assertEqual(self.call(self.desk(self.tool(level=level)), "move"), text)
                    self.assertEqual((self.did, len(self.card.seen)), ([], 1))
            desk = self.desk(self.tool(level=level), answer="yes")
            self.assertEqual(self.call(desk, "move", what="a"), "move done")
            self.assertEqual((self.did.pop(), desk.deeds[0].name), (("move", "a"), "move"))
        self.card = Card()
        for level in (LOOK, DO):
            self.assertEqual(self.call(self.desk(self.tool(level=level)), "move"), "move done")
        self.assertEqual((len(self.did), self.card.seen), (2, []))

    def test_a_plan_cannot_lower(self):
        """A plan raises the level, or asks for a click; it never lowers the one nor gives up the other."""
        for level, plan, seen in ((ASK, {"level": LOOK}, (ASK, True)), (ADMIN, {"level": DO, "voice_yes": True}, (ADMIN, False)),
                                  (DO, {"level": ASK}, (ASK, True)), (LOOK, {"level": ASK, "voice_yes": False}, (ASK, False)),
                                  (ASK, {"choices": ("one", "all"), "voice_yes": True}, (ASK, False))):
            with self.subTest(level=level, plan=plan):
                self.call(self.desk(self.tool(level=level, plan=plan), answer="no"), "move")
                self.assertEqual((self.card.seen[-1].level, self.card.seen[-1].voice_yes), seen)
        self.call(self.desk(self.tool(voice_yes=False, plan={"level": LOOK, "voice_yes": True}), answer="no"), "move")
        self.assertFalse(self.card.seen[-1].voice_yes)
        self.assertEqual(self.did, [])

    def test_choices(self):
        """With choices on the card, a plain yes is not one of them."""
        row = self.tool(plan={"choices": ("this", "all")})
        self.assertEqual(self.call(self.desk(row, answer="yes"), "move"), desks.NOBODY)
        self.assertEqual(self.did, [])
        self.call(self.desk(row, answer="all"), "move")
        self.assertEqual(self.did, [("move", "all")])

    def test_refused(self):
        """An unknown name, or inputs that do not fit, never get to a card; nor does a tool that refuses."""
        desk = self.desk(self.tool(), answer="yes")
        self.assertEqual(self.call(desk, "rm"), "There is no such tool.")
        for args in ({"what": 3}, {"what": None}, {"other": "a"}, {"what": "a\0"}, {"what": "\ud800"}, [], None, "what"):
            with self.subTest(args=args):
                self.assertIn("Nothing was done.", desk.answer("move", args, threading.Event()).text)

        def no(_desk):
            """Refuses."""
            raise Refused("That window is gone.")
        self.assertEqual(self.call(self.desk(Tool("no", "", takes(), ASK, no), answer="yes"), "no"), "That window is gone.")
        self.assertEqual((self.did, self.card.seen), ([], []))

    def test_a_fault(self):
        """A fault of a tool, or a card with no question, is told and the desk goes on."""
        def broken(_desk):
            """Breaks."""
            raise KeyError("secret")
        desk = self.desk(Tool("broken", "", takes(), LOOK, broken), self.tool("mute", plan={"say": ""}), self.tool(), answer="yes")
        with contextlib.redirect_stderr(io.StringIO()):
            for name in ("broken", "mute"):
                text = self.call(desk, name)
                self.assertTrue(text.startswith("It failed"))
                self.assertNotIn("secret", text)
        self.assertEqual((self.did, self.card.seen), ([], []))
        self.assertEqual(self.call(desk, "move"), "move done")

    def test_inputs(self):
        """Each type, its list of values, its items, and what cannot be missing."""
        schema = takes(("do",), do={"type": "string", "enum": ["move", "trash"]}, paths={"type": "array", "items": TEXT},
                       minutes={"type": "number"}, times={"type": "integer"}, all_day={"type": "boolean"})
        good = {"do": "move", "paths": ["a"], "minutes": 2.5, "times": 3, "all_day": True}
        self.assertEqual(tools.misfit(schema, good), "")
        for bad in ({"do": "burn"}, {"paths": "a"}, {"paths": ["a", 1]}, {"minutes": True}, {"minutes": float("nan")},
                    {"minutes": "2"}, {"times": 2.5}, {"all_day": 1}):
            with self.subTest(bad=bad):
                self.assertIn(next(iter(bad)), tools.misfit(schema, {**good, **bad}))
        self.assertEqual(tools.misfit(schema, {"paths": []}), "The input do is missing.")

    def test_the_table(self):
        """Every real tool has a level of the four, its words for the model, and inputs of known types."""
        self.assertEqual(len({tool.name for tool in tools.TOOLS}), len(tools.TOOLS))
        for tool in tools.TOOLS:
            self.assertIn(tool.level, (LOOK, DO, ASK, ADMIN))
            self.assertTrue(tool.about)
            self.assertTrue(all(one["type"] in tools.TYPES for one in tool.inputs["properties"].values()))


class TestWaiting(Base):
    """Cards one after the other, and what is cancelled meanwhile."""

    def test_one_after_the_other(self):
        """Two at once: the second card comes when the first thing is done, with its plan made again."""
        desk = self.desk(self.tool())
        _first, one = self.later(desk, "move", what="a")
        until(lambda: self.card.up)
        _second, two = self.later(desk, "move", what="b")
        until(lambda: len(desk.turns.waiting) == 2)
        self.assertEqual(len(self.card.seen), 1)
        self.card.say("no")
        until(lambda: len(self.card.seen) == 2)
        self.assertEqual((one, self.did), ([desks.NO], []))
        self.card.say("yes")
        until(lambda: two)
        self.assertEqual((two, self.did, self.card.most), (["move done"], [("move", "b")], 1))

    def test_a_new_order(self):
        """A new order is a no to all that waited, and to nothing that comes after."""
        desk = self.desk(self.tool())
        _first, one = self.later(desk, "move")
        until(lambda: self.card.up)
        _second, two = self.later(desk, "move")
        until(lambda: len(desk.turns.waiting) == 2)
        self.card.say("else")
        until(lambda: one and two)
        self.assertEqual((one, two, self.did, len(self.card.seen)), ([desks.ELSE], [desks.ELSE], [], 1))
        self.card.answer = "yes"
        self.assertEqual(self.call(desk, "move"), "move done")

    def test_cancelled(self):
        """Cancelled before it began, with the card up, in the queue or before: nothing is done."""
        desk = self.desk(self.tool(), self.tool("wind", DO))
        gone = threading.Event()
        gone.set()
        self.assertEqual(desk.answer("wind", {}, gone).text, desks.CANCELLED)
        self.assertEqual((desk.answer("move", {}, gone).text, self.card.seen), (desks.CANCELLED, []))
        first, second = threading.Event(), threading.Event()
        _one, one = self.later(desk, "move", first)
        until(lambda: self.card.up)
        _two, two = self.later(desk, "move", second)
        until(lambda: len(desk.turns.waiting) == 2)
        second.set()
        until(lambda: two)
        self.assertEqual((two, self.card.up), ([desks.CANCELLED], 1))
        first.set()
        until(lambda: one)
        self.assertEqual((one, self.did, desk.turns.waiting), ([desks.CANCELLED], [], []))

    def test_cancelled_at_the_yes(self):
        """The yes and the cancelling at once: it is not done."""
        gone = threading.Event()

        def ask(_plan, cancelled):
            """Says yes to what was just cancelled."""
            cancelled.set()
            return "yes"
        self.assertEqual(Desk(ask, (self.tool(),)).answer("move", {}, gone).text, desks.CANCELLED)
        self.assertEqual(self.did, [])


class TestTalk(Base):
    """What the desk remembers of the talk."""

    def test_undo(self):
        """The last thing first; the card's button, its own; what has no undo, or changed, is told and stays."""
        back = []
        def moved(name):
            """A thing that can be put back."""
            return Done(name, undo=lambda: back.append(name) or f"{name} is back")
        def changed():
            """It is not as it was left."""
            raise Refused("It has changed since. Nothing was touched.")
        desk = self.desk(*(self.tool(n, DO, done=moved(n)) for n in "abc"), self.tool("look", LOOK), self.tool("open", DO),
                         self.tool("edit", DO, done=Done("", undo=changed)))
        self.assertEqual(self.call(desk, "undo"), "There is nothing to undo.")
        for name in ("a", "b", "c", "look"):
            self.call(desk, name)
        self.assertEqual(desk.undo(desk.deeds[0]), "a is back")
        self.assertEqual(self.call(desk, "undo"), "c is back")
        self.call(desk, "open")
        self.assertEqual(self.call(desk, "undo"), "The last thing done (open) cannot be undone. Nothing was touched.")
        self.call(desk, "edit")
        self.assertEqual(self.call(desk, "undo"), "It has changed since. Nothing was touched.")
        self.assertEqual((back, [deed.name for deed in desk.deeds]), (["a", "c"], ["b", "open", "edit"]))

    def test_marks(self):
        """What was read leaves its mark, for good; what was not done leaves none."""
        desk = self.desk(self.tool("read", LOOK, done=Done("", private=True)), self.tool("web", ASK, done=Done("", outside=True)),
                         self.tool("look", LOOK), answer="no")
        for name, marks in (("look", (False, False)), ("web", (False, False)), ("read", (True, False)), ("look", (True, False))):
            self.call(desk, name)
            self.assertEqual((desk.private, desk.outside), marks)
        self.card.answer = "yes"
        self.call(desk, "web")
        self.assertEqual((desk.private, desk.outside), (True, True))

    def test_goodbye(self):
        """It tells the host, and is not a thing to undo."""
        desk = self.desk()
        self.assertFalse(desk.leaving)
        self.call(desk, "goodbye")
        self.assertEqual((desk.leaving, desk.deeds), (True, []))


class TestServer(Base):
    """The real server, started as Claude Code starts it."""

    def setUp(self):
        """A session folder of its own."""
        super().setUp()
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        for patch in (mock.patch.dict(os.environ, XDG_RUNTIME_DIR=home.name),
                      mock.patch.object(server, "folder", lambda: runtime("kinobu-willow"))):     # the real one, there
            patch.start()
            self.addCleanup(patch.stop)

    def test_what_a_killed_one_left(self):
        """What was said goes when Willow opens again, with its sockets; not what is of one that lives."""
        place = server.folder()
        gone = subprocess.Popen(["/usr/bin/true"])
        gone.wait()
        (place / f"{gone.pid}-talk").mkdir()
        (place / f"{gone.pid}-talk/heard-1.wav").write_bytes(b"RIFF")
        for name in (f"{gone.pid}-ab.sock", f"{server.mine()}cd.sock", "0123abcd.json", "tmpx1.list"):
            (place / name).touch()
        server.sweep()
        self.assertEqual([left.name for left in place.iterdir()], [f"{server.mine()}cd.sock"])
        self.assertEqual(place.stat().st_mode & 0o777, 0o700)

    def start(self, *rows, answer=None):
        """(The desk, its socket, Claude Code)."""
        desk = self.desk(*rows, answer=answer)
        calls = server.Calls(desk)
        self.addCleanup(calls.close)
        claude = Mcp(calls.config)
        self.addCleanup(claude.end)
        return desk, calls, claude

    def text(self, message):
        """(The number of the call, its text)."""
        return message["id"], message["result"]["content"][0]["text"]

    def test_pictures(self):
        """A picture goes beside its text."""
        _desk, _calls, claude = self.start(self.tool("look", LOOK, done=Done("the screen", pictures=(b"\xff\xd8 jpeg",))))
        claude.begin()
        claude.call("look")
        self.assertEqual(claude.heard()["result"]["content"], [
            {"type": "text", "text": "the screen"}, {"type": "image", "data": "/9gganBlZw==", "mimeType": "image/jpeg"}])

    def test_a_talk(self):
        """The list is the desk's, a call gets its text, and what is not MCP's does not stop it."""
        desk, _calls, claude = self.start(self.tool("look", LOOK, done=Done("año\n«ñ»")))
        self.assertEqual(claude.begin(), desk.listed())
        for line in ("{", "[]", "3", '{"id": {}}', '{"jsonrpc": "2.0", "id": 900}'):
            claude.raw(line)
        number = claude.call("look", what="a")
        self.assertEqual(self.text(claude.heard()), (number, "año\n«ñ»"))
        claude.raw('{"jsonrpc": "2.0", "id": "x", "method": "tools/call"}')
        self.assertEqual(self.text(claude.heard()), ("x", "There is no such tool."))
        self.assertEqual((self.did, claude.end()), ([("look", "a")], 0))

    def test_cancelled_while_it_waits(self):
        """With a card up it still reads: another call is answered, and the cancelled one is never done."""
        _desk, _calls, claude = self.start(self.tool(), self.tool("look", LOOK))
        claude.begin()
        number = claude.call("move")
        until(lambda: self.card.up)
        look = claude.call("look")
        self.assertEqual(self.text(claude.heard()), (look, "look done"))
        claude.cancel(number)
        until(lambda: not self.card.up)
        look = claude.call("look")
        self.assertEqual(self.text(claude.heard()), (look, "look done"))      # and nothing about the other
        self.assertNotIn(("move", ""), self.did)

    def test_claude_goes(self):
        """Claude Code ends with a card up: the card goes, and it is not done."""
        _desk, _calls, claude = self.start(self.tool())
        claude.begin()
        claude.call("move")
        until(lambda: self.card.up)
        claude.end()
        until(lambda: not self.card.up)
        self.assertEqual(self.did, [])

    def test_willow_goes(self):
        """Willow closes with a call waiting: Claude Code is told, the server ends, and no file is left."""
        _desk, calls, claude = self.start(self.tool())
        claude.begin()
        number = claude.call("move")
        until(lambda: self.card.up)
        calls.close()
        said = claude.heard()
        self.assertEqual((said["id"], said["result"]["isError"], claude.heard()), (number, True, None))
        self.assertEqual(claude.proc.wait(5), 1)
        self.assertEqual((self.did, list((self.home / "kinobu-willow").iterdir())), ([], []))

    def test_a_wrong_word(self):
        """Who does not know the word gets nothing, not even the list; and the word is only the person's."""
        _desk, calls, _claude = self.start(self.tool("look", LOOK))
        for word in ({"word": "no"}, {"word": ["no"]}, {"word": "\ud800"}, {}):
            with self.subTest(word=word), socket.socket(socket.AF_UNIX) as line:
                line.settimeout(5)
                line.connect(str(calls.path))
                line.sendall(b"".join(json.dumps({**word, **more}).encode() + b"\n" for more in (
                    {"list": True}, {"id": 1, "name": "look", "args": {}})))
                self.assertEqual(self.ended(line), b"")
        self.assertEqual(self.did, [])
        self.assertEqual([oct(path.stat().st_mode & 0o777) for path in (calls.config.parent, calls.config)], ["0o700", "0o600"])
        wrong = Mcp(calls.config, KINOBU_WILLOW_WORD="no")
        self.assertIsNone(wrong.heard())
        self.assertEqual(wrong.proc.wait(5), 1)
        wrong.end()

    def ended(self, line):
        """What came until the other end closed."""
        try:
            return line.recv(100)
        except ConnectionResetError:
            return b""


if __name__ == "__main__":
    unittest.main()
