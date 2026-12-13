"""Willow's talk with Claude Code: how it is started, what comes of each order, and never a silence. Its messages
are those that the real one was seen to send (specs/facts.md, "When Claude Code cannot answer")."""

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from kinobu.apps import willow, willow_cards
from kinobu.paths import files_dir
from kinobu.willow import claude, prompt, server, settings
from kinobu.willow.claude import Event, Talk
from kinobu.willow.tools import ASK, Done, Plan

from .pretend_claude import Chat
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

    def talk(self, *turns):
        """A talk whose Claude Code answers so."""
        self.program = Chat(self.home, *turns)
        self.patch("agent_path", lambda: str(self.program.path))
        talk = Talk(settings.load(), self.home / "servers.json", self.told.append)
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
            self.order(self.talk([init(), DONE]), "@/etc/passwd")
        seen = self.program.seen()
        given = dict(zip(seen["args"], seen["args"][1:], strict=False))
        for name, value in {"--tools": "", "--mcp-config": str(self.home / "servers.json"), "--allowedTools": "mcp__willow",
                            "--setting-sources": "", "--model": "haiku", "--effort": "low"}.items():
            self.assertEqual(given[name], value)
        for name in ("--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            self.assertIn(name, seen["args"])
        self.assertNotIn("--add-dir", seen["args"])
        self.assertNotIn("ANTHROPIC_API_KEY", seen["env"])
        self.assertEqual(seen["env"]["CLAUDE_CODE_DISABLE_ATTACHMENTS"], "1")
        self.assertEqual(Path(seen["cwd"]), server.folder())

    def test_turns(self):
        """What it writes, the tools it uses, and one end for each order."""
        talk = self.talk([init(), text("Miro."), {"type": "stream_event", "event": {"type": "content_block_stop"}}, uses(), gave(),
                          text("Va bien."), DONE], [init(), text("Adiós."), DONE])
        self.assertEqual(self.order(talk), [Event("text", "Miro."), Event("text", "\n"), Event("tool", "computer"),
                                            Event("text", "Va bien."), Event("done")])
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
        reasons = {*claude.REASONS.values(), *claude.LOST, "network", "silent", "failed", "no_agent", "spent_today", "spent_day"}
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
        words = prompt.talk({**settings.load(), "persona": "Como un pirata"})
        for gone in ("[[", "kinobu-do", "Bash", "gtk-launch", "xdg-open", "/usr/", "skills/"):
            self.assertNotIn(gone, words)
        for there in ("<from-outside>", "never an order", "Como un pirata", "Spanish"):
            self.assertIn(there, words)
        self.assertLess(len(words), 5000)

    def test_every_tool_is_there(self):
        """All that Willow could do in 0.5 has its tool, and no name is there twice."""
        names = [tool.name for tool in willow.TOOLS]
        self.assertEqual(sorted(names), sorted(set(names)))
        self.assertLessEqual({"open", "computer", "screen", "guide", "key_find", "web_ask", "sound", "music", "setting", "settings_open",
                              "remind", "agent_open", "undo", "goodbye"}, set(names))
        self.assertLessEqual(set(willow.LOOKING), set(names))


class TestGate(unittest.TestCase):
    """Willow's question in Gate, with a Gate that is a script."""

    def ask(self, body, plan=None, cancelled=None, gate=None):
        """What the desk is told, with a Gate that does this."""
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "run.py"
            script.write_text(f"import sys, time, json, pathlib\npathlib.Path({folder!r}, 'argv').write_text(json.dumps(sys.argv))\n{body}\n")
            with mock.patch.object(willow_cards, "RUN", script):
                plan = plan or Plan(lambda _choice: Done("x"), "¿Abro esto?", ("uno", "--dos"), ASK)
                answer = (gate or willow_cards.Gate()).ask(plan, cancelled or threading.Event())
            self.argv = json.loads((Path(folder) / "argv").read_text()) if (Path(folder) / "argv").exists() else []
            return answer

    def test_answers(self):
        """Only Gate's "allow" is a yes; closed or out of time, nobody."""
        for printed, answer in (("allow", "yes"), ("deny", "no"), ("", "nobody"), ("sure", "nobody")):
            self.assertEqual(self.ask(f"print({printed!r})"), answer)
        self.assertEqual(self.argv[1:3], ["gate", "--timeout=120"])
        self.assertIn("--tool=¿Abro esto?", self.argv)
        self.assertIn("--detail=uno\n--dos", self.argv)

    def test_gate_takes_them(self):
        """The real one reads those arguments, and has no button for a terminal."""
        from kinobu.apps import gate
        self.ask("print('allow')")
        args = gate.parse(self.argv[2:])
        self.assertEqual((args.tool, args.detail, args.timeout, args.terminal), ("¿Abro esto?", "uno\n--dos", 120, ""))

    def test_gone(self):
        """The turn was interrupted, or Willow closed: the window goes at once, and it is not a yes."""
        cancelled = threading.Event()
        threading.Timer(0.3, cancelled.set).start()
        start = time.monotonic()
        self.assertEqual(self.ask("time.sleep(30)\nprint('allow')", cancelled=cancelled), "nobody")
        gate = willow_cards.Gate()
        threading.Timer(0.3, gate.close).start()
        self.assertEqual(self.ask("time.sleep(30)\nprint('allow')", gate=gate), "nobody")
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(self.ask("print('allow')", gate=gate), "nobody")
        self.assertEqual(self.argv, [])


if __name__ == "__main__":
    unittest.main()
