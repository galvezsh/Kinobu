"""Willow's talk with Claude Code: how it is started, what comes of each order, and never a silence. Its messages
are those that the real one was seen to send (specs/facts.md, "When Claude Code cannot answer")."""

import json
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from kinobu.paths import files_dir
from kinobu.willow import claude, memory, mind, process, prompt, server, settings, tools
from kinobu.willow import gate as gates
from kinobu.willow.claude import Event, Talk
from kinobu.willow.desk import Desk
from kinobu.willow.tools import ASK, Done, Plan

from .pretend_claude import KEY, PLAN, Chat, Claude
from .test_willow_desk import until

DONE = {"type": "result", "subtype": "success", "is_error": False, "result": "Hola."}
BAD = {"type": "result", "subtype": "success", "is_error": True, "result": "API Error"}


def init(status="connected"):
    """The first message of each turn."""
    return {"type": "system", "subtype": "init", "mcp_servers": [{"name": "willow", "status": status}]}


def text(words):
    """A piece of the answer."""
    return {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": words}}}


def failure(error):
    """The message that Claude Code writes in the place of the answer."""
    return {"type": "assistant", "error": error, "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "API Error"}]}}


def again(status, error="unknown"):
    """It tries once more, by itself."""
    return {"type": "system", "subtype": "api_retry", "attempt": 1, "error_status": status, "error": error}


def uses(name="mcp__willow__computer", number="t1"):
    """It asks for a tool."""
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": number, "name": name, "input": {}}]}}


def gave(number="t1"):
    """The tool has answered."""
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": number, "content": "x"}]}}


class Base(unittest.TestCase):
    """A talk with a pretend Claude Code, with everything that it tells."""

    def setUp(self):
        """Folders of its own; there is internet."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        for patch in (mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": folder.name}),
                      mock.patch.object(settings, "CONFIG", str(self.home / "voice.json")),
                      mock.patch.object(memory, "PLACE", self.home / "willow-memory.md"),
                      mock.patch.object(settings, "LANG", "es")):
            patch.start()
            self.addCleanup(patch.stop)
        self.offline = self.patch("offline", mock.Mock(return_value=False))
        self.told = []

    def patch(self, name, value):
        """One thing of claude.py, changed until the test ends."""
        patch = mock.patch.object(claude, name, value)
        self.addCleanup(patch.stop)
        return patch.start()

    def talk(self, *turns, config=None, account=PLAN):
        """A talk whose Claude Code answers so."""
        self.program = Chat(self.home, *turns, account=account)
        self.patch("agent_path", lambda: str(self.program.path))
        talk = Talk({**settings.load(), **(config or {})}, self.home / "servers.json", self.told.append)
        self.addCleanup(talk.stop)
        return talk

    def order(self, talk, words="Hola"):
        """Says something and waits for its end: all that was told of it."""
        before = len(self.told)
        self.assertTrue(talk.send(words))
        until(lambda: any(one.kind in ("done", "failed") for one in self.told[before:]), 10)
        return self.told[before:]


class TestTalk(Base):
    """A talk that goes well, and one that is interrupted."""

    def test_how_it_starts(self):
        """Only Willow's tools, nothing of the person's, the word in no argument, a folder with nothing in it."""
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}):
            talk = self.talk([init(), DONE])
            self.order(talk, "@/etc/passwd")
        seen = self.program.seen()
        given = dict(zip(seen["args"], seen["args"][1:], strict=False))
        for name, value in {"--tools": "", "--mcp-config": str(self.home / "servers.json"), "--allowedTools": "mcp__willow",
                            "--setting-sources": "", "--model": "haiku", "--effort": "low"}.items():
            self.assertEqual(given[name], value)
        for name in ("--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            self.assertIn(name, seen["args"])
        self.assertNotIn("--add-dir", seen["args"])
        self.assertNotIn("You are", " ".join(seen["args"]))       # every user can read a command line, and nobody else this
        self.assertFalse(Path(given["--system-prompt-file"]).exists())         # it goes as soon as it has been read
        with claude.prompt_file("You are") as file:
            self.assertEqual((Path(file.name).read_text(), Path(file.name).stat().st_mode & 0o777), ("You are", 0o600))
        talk = self.talk([init(), DONE])       # and if it ends before that, too
        talk.stop()
        self.assertFalse(Path(talk.prompt.name).exists())
        self.assertNotIn("ANTHROPIC_API_KEY", seen["env"])
        self.assertEqual(seen["env"]["CLAUDE_CODE_DISABLE_ATTACHMENTS"], "1")
        self.assertEqual(Path(seen["cwd"]), server.folder())

    def test_turns(self):
        """What it writes, the tools it uses, and one end for each order."""
        stop = {"type": "stream_event", "event": {"type": "content_block_stop"}}       # of a tool, or of its thinking, too: nothing to end
        talk = self.talk([init(), stop, text("Miro."), stop, uses(), stop, gave(), stop, uses(), stop, gave(), text("Va bien."), DONE],
                         [init(), text("Adiós."), DONE])
        self.assertEqual(self.order(talk), [Event("text", "Miro."), Event("text", "\n"), Event("tool", "computer"),
                                            Event("tool", "computer"), Event("text", "Va bien."), Event("done")])
        self.assertEqual(self.order(talk), [Event("text", "Adiós."), Event("done")])
        self.assertEqual([one["message"]["content"] for one in self.program.seen()["heard"]], ["Hola", "Hola"])

    def test_interrupted(self):
        """Nothing more of that turn is told, not even its end; the order sent right after is answered."""
        talk = self.talk([init(), text("Uno"), "wait"], [init(), text("Cuatro."), DONE])
        talk.send("Cuenta")
        until(lambda: self.told)
        talk.interrupt()
        self.assertEqual(self.order(talk), [Event("text", "Cuatro."), Event("done")])
        self.assertEqual([one["type"] for one in self.program.seen()["heard"]], ["user", "control_request", "user"])
        talk.interrupt()                       # nothing to interrupt: nothing is asked
        self.assertFalse(talk.cut)

    def test_interrupted_and_deaf(self):
        """It does not even end its turn: it is put down, and the order that came after is told."""
        self.patch("CUT", 0.2)
        self.patch("SILENCE", 2)
        talk = self.talk([init(), text("Uno"), "deaf"])
        talk.send("Cuenta")
        until(lambda: self.told)
        talk.interrupt()
        self.assertEqual(self.order(talk), [Event("failed", "failed")])
        self.assertFalse(talk.ready())

    def test_stopped(self):
        """Closed in the middle of an order: not a word, and nobody takes another."""
        talk = self.talk([init(), text("Uno"), "wait"])
        talk.send("Cuenta")
        until(lambda: self.told)
        talk.stop()
        talk.proc.wait(5)
        time.sleep(0.1)
        self.assertEqual(self.told, [Event("text", "Uno")])
        self.assertFalse(talk.send("¿Sigues?"))


class TestAutomatic(Base):
    """AC28, D16: what is beyond the quick model goes to a stronger one, and it comes back."""

    def asks(self, talk, sentence="¿Qué me conviene más?", **inputs):
        """The model calls think_more, through the desk: what it is told."""
        desk = Desk(lambda *_: "nobody", mind.TOOLS)
        desk.think, desk.sentence = talk.think, sentence
        return desk.answer("think_more", {"why": "x", **inputs}, threading.Event()).text

    def up(self, talk, sentence="¿Qué me conviene más?", **inputs):
        """An order in which it calls think_more: what it is told."""
        before = len(self.told)
        talk.send(sentence)
        until(lambda: Event("tool", "think_more") in self.told[before:])
        said = self.asks(talk, sentence, **inputs)
        until(lambda: Event("done") in self.told[before:])
        return said

    def asked(self):
        """The models it was changed to, and what it was told, in order."""
        everything = self.program.seen()["everything"]
        return [one if isinstance(one, str) else one["model"] for one in everything if isinstance(one, str) or "model" in one]

    def limit(self, hours, week, until_=None):
        """What is spent of the plan."""
        ends = until_ or int(time.time()) + 3600
        return {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {
            "five_hour": {"utilization": hours, "resetsAt": ends}, "seven_day": {"utilization": week, "resetsAt": ends}}}}

    THINKS = uses("mcp__willow__think_more")

    def test_up_and_back(self):
        """Sonnet before the tool answers, and Haiku again before the next order."""
        talk = self.talk([init(), self.THINKS, "change", gave(), text("Así."), DONE], [init(), text("Hecho."), DONE])
        self.assertEqual(self.up(talk), claude.UP)
        self.order(talk, "Sube el volumen")
        self.assertEqual(self.asked(), ["¿Qué me conviene más?", "sonnet", "haiku", "Sube el volumen"])

    def test_asked_for(self):
        """Opus, only if the person said so in those words; twice in a turn changes nothing more."""
        turn = [init(), self.THINKS, "change", gave(), DONE]
        talk = self.talk(turn, turn, [init(), DONE])
        self.assertEqual(self.up(talk, "¿Vendo la casa? Piénsalo bien", deep=True), claude.UP)
        self.assertEqual(self.up(talk, "¿Vendo la casa?", deep=True), claude.UP)
        self.order(talk, "Vale")
        self.assertEqual(self.asked()[1::3], ["opus", "sonnet"])
        self.assertEqual(self.asked()[2::3], ["haiku", "haiku"])

    def test_already_up(self):
        """The stronger one that asks again is told that it is the one."""
        talk = self.talk([init(), self.THINKS, "change", "wait"])
        talk.send("Compara")
        until(lambda: self.told)
        self.assertEqual([self.asks(talk), self.asks(talk)], [claude.UP, claude.UP])
        self.assertEqual(self.asked(), ["Compara", "sonnet"])

    def test_little_is_left(self):
        """From 90 % of either it stays, and says so; asked for, it goes up and says what is left. An old count is none."""
        for hours, week, ends, stays in ((0.9, 0.1, None, True), (0.1, 0.95, None, True), (0.89, 0.5, None, False), (0.99, 0.1, 1, False)):
            with self.subTest(hours=hours, week=week, ends=ends):
                talk = self.talk([init(), self.limit(hours, week, ends), self.THINKS, "wait" if stays else "change", DONE])
                talk.send("Compara")
                until(lambda: Event("tool", "think_more") in self.told)
                self.assertEqual(self.asks(talk), claude.NOT_NOW if stays else claude.UP)
                if stays:
                    self.assertEqual(talk.up, "")
                self.told.clear()
        talk = self.talk([init(), self.limit(0.93, 0.1), self.THINKS, "change", DONE])
        said = self.up(talk, "Piénsalo bien", deep=True)
        self.assertTrue(said.startswith(claude.UP))
        self.assertIn("7 %", said)

    def test_the_count_comes_after(self):
        """In a first order, what is left may come with the tool already asked for: it is waited for."""
        talk = self.talk([init(), self.THINKS, "change", self.limit(0.95, 0.1), "wait"])
        talk.send("Compara")
        until(lambda: self.told)
        threading.Timer(0.2, talk.mode, ({**settings.load()},)).start()      # lets the pretend one go on
        self.assertEqual(self.asks(talk), claude.NOT_NOW)

    def test_interrupted(self):
        """Cut while it thinks: the quick one again before the next order, whose turn is told."""
        talk = self.talk([init(), self.THINKS, "change", "wait"], [init(), text("Sí."), DONE])
        talk.send("Compara")
        until(lambda: self.told)
        self.asks(talk)
        talk.interrupt()
        self.assertEqual(self.order(talk, "Déjalo"), [Event("text", "Sí."), Event("done")])
        self.assertEqual(self.asked(), ["Compara", "sonnet", "haiku", "Déjalo"])
        self.assertEqual(talk.think(), claude.NOT_UP)          # of a turn that is over

    def test_it_could_not(self):
        """The model is not there: the quick one is told to answer."""
        self.patch("STRONGER", "gone")
        talk = self.talk([init(), self.THINKS, "change", gave(), DONE])
        self.assertEqual(self.up(talk), claude.NOT_UP)
        self.assertEqual(talk.up, "")

    def test_a_chosen_model(self):
        """The tool and its sentence are not there; chosen halfway, the talk goes on with it and nobody goes up."""
        for mode in ("automatic", "quick", "balanced", "deep", "custom"):
            names = [tool.name for tool in tools.for_mode(mind.TOOLS, mode)]
            self.assertEqual("think_more" in names, mode == "automatic")
            self.assertEqual("think_more" in prompt.talk({**settings.load(), "mode": mode}), mode == "automatic")
        talk = self.talk([init(), DONE], [init(), DONE])
        self.order(talk, "Uno")
        talk.mode({**settings.load(), "mode": "deep"})
        self.order(talk, "Dos")
        self.assertEqual(self.asked(), ["Uno", "opus", "Dos"])
        self.assertIn({"subtype": "apply_flag_settings", "settings": {"effortLevel": "high"}}, self.program.seen()["everything"])
        self.assertEqual(talk.think(True), claude.CHOSEN)

    def test_chosen_while_it_thinks(self):
        """It ends what it was thinking, and comes back to the one chosen."""
        talk = self.talk([init(), self.THINKS, "change", "change", gave(), DONE], [init(), DONE])
        talk.send("Compara")
        until(lambda: self.told)
        self.asks(talk)
        talk.mode({**settings.load(), "mode": "quick"})
        until(lambda: Event("done") in self.told)
        self.order(talk, "Dos")
        self.assertEqual(self.asked(), ["Compara", "sonnet", "haiku", "Dos"])


class TestSessions(unittest.TestCase):
    """Where Claude Code is open."""

    def test_sessions(self):
        """Those with a process; none if it fails, says something else or never ends."""
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder, "claude")
            place = str(Path(folder).resolve())
            for says, there in ((json.dumps([{"cwd": folder, "pid": 3}, {"cwd": "/x", "state": "done"}]), [place]), ("[]", []), ("no", []),
                                ("{}", []), ('{"a": 1}', []), ("[3]", []), ('[{"pid": 3}]', []), ('[{"pid": 3, "cwd": 7}]', [])):
                fake.write_text(f"#!/bin/sh\n[ \"$*\" = 'agents --json' ] && cat <<'E'\n{says}\nE\n")
                fake.chmod(0o755)
                with mock.patch.object(claude, "agent_path", lambda: str(fake)):
                    self.assertEqual([str(one) for one in claude.sessions()], there, says)
            fake.write_text("#!/bin/sh\nexit 1\n")
            with mock.patch.object(claude, "agent_path", lambda: str(fake)):
                self.assertEqual(claude.sessions(), [])
            with mock.patch.object(claude, "agent_path", lambda: None):
                self.assertEqual(claude.sessions(), [])


class TestWhoPays(Base):
    """D21: the plan, or a key, and what went with it."""

    def setUp(self):
        """A count of its own."""
        super().setUp()
        self.file = self.home / "state" / "willow-spent.json"
        patch = mock.patch.object(claude.Spent, "path", staticmethod(lambda: self.file))
        patch.start()
        self.addCleanup(patch.stop)
        self.spent = self.patch("spent", claude.Spent())

    def cost(self, total):
        """The end of a turn: what the process has cost so far."""
        return {**DONE, "total_cost_usd": total}

    def test_with_a_key(self):
        """Each turn adds its own, and the month goes on from what it had; the other months stay."""
        self.file.parent.mkdir()
        month = time.strftime("%Y-%m")
        self.file.write_text(json.dumps({"2026-01": 2, month: 1.0}))
        talk = self.talk([init(), self.cost(0.01)], [init(), self.cost(0.03)], account=KEY)
        self.order(talk)
        self.order(talk)
        self.assertAlmostEqual(self.spent.talk, 0.03)
        self.assertAlmostEqual(self.spent.month(), 1.03)
        self.assertEqual((json.loads(self.file.read_text())["2026-01"], self.file.parent.stat().st_mode & 0o777), (2, 0o700))
        self.spent.begin()
        self.assertEqual(self.spent.talk, 0)

    def test_with_the_plan(self):
        """Nothing is written."""
        self.order(self.talk([init(), self.cost(0.01)]))
        self.assertEqual((self.spent.talk, self.spent.month(), self.file.exists()), (0, 0, False))

    def test_the_payer(self):
        """As its Claude Code says; nothing with nobody signed in, nor before it says."""
        for account, who in ((PLAN, "plan"), (KEY, "key"), ({"tokenSource": "none"}, ""), ({}, "")):
            talk = self.talk([init(), DONE], account=account)
            self.order(talk)
            self.assertEqual(talk.account.payer(), who)

    def test_models(self):
        """Those it has, with their efforts in order; what comes in another shape is left out."""
        said = [{"value": "default", "displayName": "Default"}, {"value": "opus", "displayName": "Opus 5.5", "supportedEffortLevels": ["high", "low", "odd"]},
                {"value": "old", "overflow": True}, {"displayName": "x"}, 3]
        self.assertEqual(claude.models_of({"response": {"models": said}}),
                         [claude.Model("opus", "Opus 5.5", ("low", "high")), claude.Model("old", "old", (), True)])
        for none in ({}, {"response": None}, {"response": {"models": "x"}}):
            self.assertEqual(claude.models_of(none), [])

    def test_a_broken_count(self):
        """What is not a count is as if it were not there."""
        self.file.parent.mkdir()
        for text_ in ("{", "[]", '{"2026-12": "x"}'):
            self.file.write_text(text_)
            self.assertEqual(self.spent.month(), 0)
            self.assertEqual(self.spent.months(), {})

    def test_the_web_too(self):
        """What its helper costs goes in."""
        last = {"type": "result", "is_error": False, "result": "Llueve.", "total_cost_usd": 0.02}
        for account, dollars in ((PLAN, 0), (KEY, 0.02)):
            program = Claude(self.home, last=last, account=account)
            self.patch("agent_path", lambda path=program.path: str(path))
            self.assertEqual(claude.ask_once("s", "q", (), "haiku", lambda *_: True, lambda _: None), "Llueve.")
            self.assertAlmostEqual(self.spent.talk, dollars)

    def test_who_is_asked_apart(self):
        """With a key around, Claude Code has to say first whether there is a plan, and it may take seconds: nobody waits for it, and what
        is said meanwhile is answered; what is left meanwhile does not even reach it."""
        asked = threading.Event()
        self.patch("signed_in", lambda _env: asked.wait(5))
        for left in (False, True):
            asked.clear()
            self.told.clear()
            begun = time.monotonic()
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}):
                talk = self.talk([init(), text("Hola."), DONE])
                self.assertTrue(talk.ready() and talk.send("Hola"))
                if left:
                    talk.interrupt()
                    self.assertTrue(talk.send("Adiós"))
                self.assertLess(time.monotonic() - begun, 1)
                self.assertEqual(self.told, [])
                asked.set()
                until(lambda: any(one.kind == "done" for one in self.told), 10)
            self.assertNotIn("ANTHROPIC_API_KEY", self.program.seen()["env"])
            self.assertEqual([one["message"]["content"] for one in self.program.seen()["heard"]], ["Adiós" if left else "Hola"])
            self.assertEqual([one.kind for one in self.told], ["text", "done"])
        asked.clear()
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}):
            talk = self.talk([init(), DONE])
            talk.stop()                        # Willow goes before it has said it
            asked.set()
            until(lambda: talk.pending is None)
        self.assertEqual((talk.proc, talk.ready(), talk.send("Hola")), (None, False, False))
        self.patch("agent_path", lambda: "")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}):
            talk = Talk(settings.load(), self.home / "servers.json", self.told.append)       # there is no Claude Code: known at once
        self.assertEqual((talk.ready(), talk.send("Hola")), (False, False))

    def test_whose_key(self):
        """It goes to Claude Code only if the person said so, or if nobody is signed in."""
        program = self.home / "claude"
        self.patch("agent_path", lambda: str(program))
        for pay, signed, goes in (("plan", True, False), ("plan", False, True), ("key", True, True)):
            program.write_text("#!/bin/sh\n[ -z \"$ANTHROPIC_API_KEY\" ] || exit 9\n"
                               f"echo '{json.dumps({'loggedIn': signed})}'\n")
            program.chmod(0o755)
            settings.save({**settings.load(), "pay": pay})
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}):
                self.assertEqual("ANTHROPIC_API_KEY" in claude.surroundings(), goes, (pay, signed))
        for said, key, both in (({"loggedIn": True, "subscriptionType": "pro"}, True, True), ({"loggedIn": True}, True, False),
                                ({"loggedIn": False}, True, False), ({"loggedIn": True, "subscriptionType": "pro"}, False, False)):
            program.write_text(f"#!/bin/sh\necho '{json.dumps(said)}'\n")
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"} if key else {}):
                self.assertEqual(claude.has_both(), both, (said, key))
        program.write_text("#!/bin/sh\necho no\n")             # it does not say: never charged by mistake
        self.assertTrue(claude.signed_in({}))


class TestSilence(Base):
    """AC6: whatever keeps it from answering is said, with its own sentence, and once."""

    def failed(self, *steps):
        """How an order ends with these messages, and whether the talk may go on."""
        talk = self.talk([init(), *steps])
        told = self.order(talk)
        self.assertEqual(len(told), 1, told)
        self.assertEqual(told[0].kind, "failed")
        return told[0].text, talk.ready()

    def test_its_own_failures(self):
        """By the word that it gives. Without an account it is started again at the next order."""
        for error, reason, goes_on in (("authentication_failed", "signed_out", False), ("oauth_org_not_allowed", "account", False),
                                       ("billing_error", "credit", True), ("rate_limit", "spent", True),
                                       ("model_not_found", "model", True), ("overloaded", "server", True),
                                       ("something_new", "failed", True)):
            with self.subTest(error):
                self.assertEqual(self.failed(failure(error), BAD), (reason, goes_on))
        self.assertEqual(self.failed(BAD), ("failed", True))

    def test_the_plan_is_spent(self):
        """With the moment when it starts again."""
        limit = {"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": 1797184385}}
        told = self.order(self.talk([init(), limit, failure("rate_limit"), BAD]))
        self.assertEqual(told, [Event("failed", "spent", 1797184385)])

    def test_no_tools(self):
        """Their server failed, or is not there: it does not go on as if nothing."""
        for one in (init("failed"), {**init(), "mcp_servers": []}):
            talk = self.talk([one, text("¡Hola!"), DONE])
            self.assertEqual(self.order(talk)[0], Event("failed", "tools"))
            self.assertFalse(talk.ready())

    def test_no_network(self):
        """Said at the first try if the computer knows; if not, when the wait is over. The talk goes on."""
        self.patch("SILENCE", 0.4)
        self.assertEqual(self.failed(again(None), "wait"), ("network", True))
        self.patch("SILENCE", 60)
        self.offline.return_value = True
        self.assertEqual(self.failed(again(None), "wait"), ("network", True))

    def test_overloaded(self):
        """It would go on trying for minutes: trying is not a sign of life."""
        self.patch("SILENCE", 0.4)
        self.assertEqual(self.failed(again(529, "overloaded"), "wait"), ("server", True))

    def test_tried_again_and_well(self):
        """A try that failed and the next one that did not: nothing is said."""
        talk = self.talk([init(), again(529, "overloaded"), text("Hola."), DONE])
        self.assertEqual(self.order(talk), [Event("text", "Hola."), Event("done")])

    def test_silent(self):
        """Not a word: told, cut, and the next order is answered by the same one."""
        self.patch("SILENCE", 0.4)
        talk = self.talk([init(), "wait"], [init(), text("Hola."), DONE])
        self.assertEqual(self.order(talk), [Event("failed", "silent")])
        self.assertEqual(self.order(talk), [Event("text", "Hola."), Event("done")])

    def test_a_tool_may_take_long(self):
        """A card waiting for its yes is not a silence; what comes after it may be."""
        self.patch("SILENCE", 0.3)
        talk = self.talk([init(), uses(), "wait"])
        talk.send("Mira")
        until(lambda: self.told)
        time.sleep(0.8)
        self.assertEqual(self.told, [Event("tool", "computer")])
        talk = self.talk([init(), uses(), gave(), "wait"])
        self.assertEqual(self.order(talk)[-1], Event("failed", "silent"))

    def test_it_died(self):
        """In the middle of an order: said. With nothing asked: nobody is told, and another has to be started."""
        self.assertEqual(self.failed("die"), ("failed", False))
        self.told.clear()
        talk = self.talk([init(), DONE, "die"])
        self.order(talk)
        until(lambda: not talk.ready())
        self.assertEqual(self.told, [Event("done")])

    def test_no_claude(self):
        """Not installed, or another agent is the person's: nobody takes the order."""
        for path in (None, "/usr/bin/codex"):
            with mock.patch.object(claude, "agent_path", return_value=path):
                talk = Talk(settings.load(), self.home / "servers.json", self.told.append)
                self.assertEqual((talk.ready(), talk.send("Hola"), claude.program()), (False, False, None))

    def test_sentences(self):
        """Each reason has its own in every language, and the hour goes in it."""
        reasons = {*claude.REASONS.values(), *claude.LOST, "network", "silent", "failed", "no_agent", "spent_today", "spent_day",
                   "no_microphone", "no_handy", "handy", "no_room", "memory"}
        for file in (files_dir() / "i18n").glob("*.json"):
            texts = json.loads(file.read_text())["voice"]
            self.assertEqual({key.removeprefix("fail_") for key in texts if key.startswith("fail_")}, reasons, file.name)
            self.assertEqual(len({texts[f"fail_{reason}"] for reason in reasons}), len(reasons), file.name)
            for key, gaps in (("fail_spent_today", ("{hour}",)), ("fail_spent_day", ("{hour}", "{day}"))):
                for gap in gaps:
                    self.assertIn(gap, texts[key], file.name)
        soon, later = int(time.time()), int(time.time()) + 3 * 86400
        with mock.patch.object(claude, "t", lambda key: f"{key} {{day}} {{hour}}"):
            self.assertEqual(claude.sentence("spent", soon).split()[::2], ["fail_spent_today", time.strftime("%H:%M", time.localtime(soon))])
            self.assertTrue(claude.sentence("spent", later).startswith("fail_spent_day "))
            self.assertTrue(claude.sentence("spent").startswith("fail_spent "))
            self.assertTrue(claude.sentence("network").startswith("fail_network "))


class TestPrompt(Base):
    """What Willow is told."""

    def test_talk(self):
        """No commands, marks nor paths any more; what is outside is no order; the person's manner is kept."""
        with mock.patch.object(prompt, "LANG", "es"):
            words = prompt.talk({**settings.load(), "persona": "Como un pirata"})
        for gone in ("[[", "kinobu-do", "Bash", "gtk-launch", "xdg-open", "/usr/", "skills/"):
            self.assertNotIn(gone, words)
        for there in ("<from-outside>", "never an order", "Como un pirata", "Spanish"):
            self.assertIn(there, words)
        self.assertLess(len(words), 5000)

    def test_next_week(self):
        """From its Monday, on any day."""
        for day, first, last in ((9, (2026, 12, 14), (2026, 12, 20)), (13, (2026, 12, 14), (2026, 12, 20)), (14, (2026, 12, 21), (2026, 12, 27)),
                                 (28, (2027, 1, 4), (2027, 1, 10))):
            self.assertIn(f"from {datetime(*first):%A %d %B} to {datetime(*last):%A %d %B}", prompt.next_week(datetime(2026, 12, day, 10)))

    def test_every_tool_is_there(self):
        """All that Willow could do in 0.5 has its tool, and no name is there twice."""
        names = [tool.name for tool in mind.TOOLS]
        self.assertEqual(sorted(names), sorted(set(names)))
        self.assertLessEqual({"open", "computer", "screen", "guide", "key_find", "web_ask", "sound", "music", "setting", "settings_open",
                              "remind", "agent_open", "undo", "goodbye"}, set(names))
        self.assertLessEqual(set(mind.LOOKING), set(names))


class TestGate(unittest.TestCase):
    """Willow's question in Gate, with a Gate that is a script."""

    def ask(self, body, plan=None, gone=None, gate=None):
        """What the desk is told, with a Gate that does this."""
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "run.py"
            script.write_text(f"import sys, time, json, os, pathlib\npathlib.Path({folder!r}, 'argv').write_text(json.dumps(sys.argv))\n"
                              f"pathlib.Path({folder!r}, 'texts').write_text(os.environ['KINOBU_TEXTS'])\n"
                              "path = next(one[14:] for one in sys.argv if one.startswith('--detail-file='))\n"
                              f"pathlib.Path({folder!r}, 'list').write_text(oct(os.stat(path).st_mode)[-3:] + open(path).read())\n{body}\n")
            with mock.patch.object(process, "RUN", script), mock.patch.object(gates, "folder", lambda: Path(folder)):
                plan = plan or Plan(lambda _choice: Done("x"), "¿Abro esto?", ("uno", "--dos"), ASK)
                answer = (gate or gates.Gate()).ask(plan, gone or (lambda: False))
            self.argv = json.loads((Path(folder) / "argv").read_text()) if (Path(folder) / "argv").exists() else []
            self.list = (Path(folder) / "list").read_text() if self.argv else ""
            self.texts = json.loads((Path(folder) / "texts").read_text()) if self.argv else {}
            self.assertEqual(list(Path(folder).glob("*.list")), [])       # it goes with the window
            return answer

    def test_answers(self):
        """Only Gate's "allow" is a yes; closed or out of time, nobody."""
        for printed, answer in (("allow", "yes"), ("deny", "no"), ("", "nobody"), ("sure", "nobody")):
            self.assertEqual(self.ask(f"print({printed!r})"), answer)
        self.assertEqual(self.argv[1:3], ["gate", "--timeout=120"])
        self.assertNotIn("¿Abro esto?", " ".join(self.argv))
        self.assertEqual(self.texts, {"tool": "¿Abro esto?"})
        self.assertEqual(self.list, "600uno\n--dos")        # only the person can read it
        self.assertNotIn("--dos", " ".join(self.argv))

    def test_choices(self):
        """A button each in place of the yes; what it prints is which."""
        plan = Plan(lambda _choice: Done("x"), "?", choices=("only_this", "all_times"))
        for printed, answer in (("1", "only_this"), ("2", "all_times"), ("3", "nobody"), ("allow", "nobody"), ("deny", "no")):
            self.assertEqual(self.ask(f"print({printed!r})", plan), answer)
        from kinobu.apps import gate
        with mock.patch.object(gate.Path, "read_bytes", lambda _file: b""):
            self.assertEqual(len(gate.parse(self.argv[2:]).choice), 2)

    def test_gate_takes_them(self):
        """The real one reads those arguments, and has no button for a terminal. Without its list there is no window."""
        from kinobu.apps import gate
        self.ask("print('allow')")
        with tempfile.NamedTemporaryFile("w", suffix=".list") as file:
            file.write("uno\n--dos")
            file.flush()
            with mock.patch.dict(os.environ, KINOBU_TEXTS=json.dumps(self.texts)):
                args = gate.parse([*self.argv[2:], f"--detail-file={file.name}"])
        self.assertEqual((args.tool, args.detail, args.timeout, args.terminal), ("¿Abro esto?", "uno\n--dos", 120, ""))
        with self.assertRaises(OSError):
            gate.parse(self.argv[2:])

    def test_a_long_list(self):
        """Each thing is in it, in a line of its own, however many they are."""
        lines = tuple((f"{'foto' * 60} {number}.jpg", "de", str(number)) for number in range(3000))
        plan = Plan(lambda _choice: Done("x"), "¿Los muevo?", (*lines, ("una\ny otra",), "rara \udcff"), ASK)
        self.assertEqual(self.ask("print('allow')", plan), "yes")
        got = self.list[3:].split("\n")
        self.assertEqual(len(got), 3002)
        self.assertEqual((got[2999], got[3000]), (f"{'foto' * 60} 2999.jpg  de  2999", "una y otra"))
        self.ask("print('allow')", Plan(lambda _choice: Done("x"), "¿Lo escribo?", ("Hola:\n\n  Adiós.",), ASK))
        self.assertEqual(self.list[3:], "Hola:\n\n  Adiós.")       # a text, as it will be written

    def test_gone(self):
        """It is asked elsewhere, or by nobody any more: the window goes at once, with no answer. Willow ends: nobody's."""
        cancelled = threading.Event()
        threading.Timer(0.3, cancelled.set).start()
        start = time.monotonic()
        self.assertEqual(self.ask("time.sleep(30)\nprint('allow')", gone=cancelled.is_set), "")
        gate = gates.Gate()
        threading.Timer(0.3, gate.close).start()
        self.assertEqual(self.ask("time.sleep(30)\nprint('allow')", gate=gate), "nobody")
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(self.ask("print('allow')", gate=gate), "nobody")
        self.assertEqual(self.argv, [])


if __name__ == "__main__":
    unittest.main()
