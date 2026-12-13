"""Willow's talk apart from its window: every cell of the table of specs/willow/states.md, closing, and a turn."""

import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from kinobu.apps import willow
from kinobu.willow import claude, hear, states
from kinobu.willow.desk import Work
from kinobu.willow.tools import DO, LOOK, Done, Plan, Tool, takes

# The first table of states.md, cell by cell, written by hand: moment → (key, Esc, a sentence, closing), each one what
# is done and the moment that comes; None: nothing
CLOSED = ("close", "closed")
WORKS = (("stop", "listening"), ("stop", "paused"), None, CLOSED)
CELLS = {
    "closed": (("open", "listening"), None, None, None),
    "listening": (None, CLOSED, ("", "writing"), CLOSED),
    "talking": (("send", "writing"), ("drop", "listening"), ("", "writing"), CLOSED),
    "paused": (("", "listening"), CLOSED, None, CLOSED),
    "muted": (None, CLOSED, None, CLOSED),
    "writing": WORKS,
    "thinking": WORKS,
    "looking": WORKS,
    "doing": (None, None, None, CLOSED),
    "speaking": (("stop", "listening"), ("hush", "paused"), None, CLOSED),
    "asking": (("answer_card", "asking"), ("refuse", "thinking"), ("answer_card", "asking"), CLOSED),
    "their_question": (("answer_them", "their_question"), ("leave_them", "closed"), ("answer_them", "their_question"),
                       ("leave_them", "closed")),
    "their_end": (("dictate", "dictating"), ("leave_them", "closed"), None, ("leave_them", "closed")),
    "dictating": (("write_last", "dictated"), ("drop", "their_end"), None, ("drop", "closed")),
    "dictated": (("send_them", "closed"), ("drop", "their_end"), None, ("drop", "closed")),
}


class TestTable(unittest.TestCase):
    """What each moment does with the key, Esc, a sentence and closing."""

    def test_every_cell(self):
        """As the page says it; what it does not say does nothing."""
        self.assertEqual(set(CELLS), set(states.TABLE))
        for moment, cells in CELLS.items():
            for event, cell in zip(("key", "esc", "sentence", "close"), cells, strict=True):
                with self.subTest(moment=moment, event=event):
                    step = states.next(moment, event)
                    self.assertEqual((step.do, step.then), cell or ("", moment))

    def test_muted(self):
        """Where it would listen, it says that it is muted."""
        for moment in ("closed", "thinking", "speaking", "muted"):
            self.assertEqual(states.next(moment, "key", muted=True).then, "muted")
        self.assertEqual(states.next("thinking", "esc", muted=True).then, "paused")

    def test_somebody_does_it(self):
        """Each thing of the moments that there are today is a method of the talk."""
        for moment, row in states.TABLE.items():
            for step in row.values():
                if step.do and not moment.startswith(("their_", "dictat")):
                    self.assertTrue(callable(getattr(willow.Conversation, step.do)))


class TestWindow(unittest.TestCase):
    """What the process does with each moment, whoever draws it."""

    def test_esc_and_the_window(self):
        """Esc is asked for only where it is Willow's, and given back when it closes; its window comes and goes."""
        app, talk = mock.Mock(awake=0), mock.Mock(held=False)
        for state, take in (("listening", True), ("thinking", False), ("speaking", False), ("asking", True), ("paused", False),
                            ("closed", False)):
            app.capsule.get_visible.return_value = state != "listening"
            willow.Willow.on_state(app, talk, state)
            app.door.esc.assert_called_with(take)
        app.capsule.come.assert_called_once()
        app.capsule.set_visible.assert_called_once_with(False)
        talk.held = True
        willow.Willow.on_state(app, talk, "listening")
        app.door.esc.assert_called_with(False)                  # its settings are open: Esc closes them


class Ear:
    """The microphone, as the test says."""

    def __init__(self, on_utterance, _folder):
        """Deaf."""
        self.hears, self.on, self.talking, self.level, self.did = on_utterance, False, False, 0.5, []

    def start(self):
        """It begins."""
        self.did.append("start")

    def listen(self, on):
        """Open or closed."""
        self.on = on

    def send(self):
        """What there is."""
        self.did.append("send")

    def drop(self):
        """Nothing of it."""
        self.did.append("drop")
        self.talking = False

    def stop(self):
        """It ends."""
        self.did.append("stop")
        self.on = False


class Voice:
    """The speaker without sound: what it was asked to say, until the test ends it."""

    def __init__(self, *_):
        """Silent."""
        self.said, self.pending, self.failed, self.closed = [], 0, False, False

    def warm(self, _engine, _voice):
        """Nothing to load."""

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

    def close(self):
        """It ends."""
        self.closed = True


class Base(unittest.TestCase):
    """A talk with nothing real: no microphone, no voice, no Claude Code, no clock."""

    def setUp(self):
        """All of it pretended. The texts are their names."""
        self.clock, self.muted, self.heard_as, self.notices = 1000.0, {"SOURCE": False, "SINK": False}, "¿Qué hora es?", []
        self.config = {"engine": "kokoro", "voice": "ef_dora", "continuous": True, "mode": "automatic", "idle_close": 60}
        self.agents, self.over, self.shown = [], [], []
        for name, value in (("now", lambda: self.clock), ("Listener", Ear), ("Speaker", Voice), ("Calls", mock.Mock()),
                            ("Gate", mock.Mock()), ("Talk", self.agent), ("muted", lambda what: self.muted["SINK" if "SINK" in what else "SOURCE"]),
                            ("transcribe", lambda _path: self.heard_as), ("t", lambda key: key), ("remove", mock.Mock()),
                            ("threading", mock.Mock(Thread=self.thread))):
            self.patch(willow, name, value)
        self.patch(willow.settings, "load", lambda: self.config)
        self.patch(willow.GLib, "idle_add", lambda func: func())
        self.patch(willow.GLib, "timeout_add", lambda _ms, func: self.timers.append(func) or len(self.timers))
        self.patch(willow.GLib, "source_remove", mock.Mock())
        self.patch(claude, "program", lambda: "/usr/bin/claude")
        self.patch(claude, "sentence", lambda reason, until=0: f"No: {reason}. {until}.")
        self.timers, self.threads = [], []
        self.talk = willow.Conversation(self.notices.append)
        self.addCleanup(self.talk.end)
        self.talk.connect("over", lambda _talk: self.over.append(True))
        for name in ("heard", "said"):
            self.talk.connect(name, lambda _talk, text, name=name: self.shown.append((name, text)))

    def patch(self, where, name, value):
        """Until the end of the test."""
        patch = mock.patch.object(where, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def agent(self, *_):
        """Another Claude Code."""
        self.agents.append(mock.Mock(think=lambda _deep: ""))
        return self.agents[-1]

    def thread(self, target, **_):
        """Handy writes down when the test says."""
        self.threads.append(target)
        return mock.Mock()

    def due(self, name):
        """The time of one of its calls has come."""
        self.timers[self.talk.timers[name] - 1]()

    def says(self, kind, words="", until=0):
        """Something that its Claude Code says."""
        self.talk.on_event(self.talk.agent, claude.Event(kind, words, until))

    def quiet(self):
        """It has said everything."""
        self.talk.speaker.pending = 0
        self.talk.on_quiet()

    def works(self, level, name="web_ask", say=""):
        """A tool begins; the one to take away when it ends."""
        work = Work(name, level, say, threading.Event())
        self.talk.desk.working.append(work)
        self.talk.desk.changed()
        return work

    def ends(self, work):
        """That tool ends."""
        self.talk.desk.working.remove(work)
        self.talk.desk.changed()

    def be(self, moment):
        """The talk in that moment, opened with the key."""
        talk = self.talk
        if moment != "closed":
            talk.happens("key")
        if moment == "talking":
            talk.ear.talking = True
        elif moment == "paused":
            talk.listening = False
        elif moment == "muted":
            self.muted["SOURCE"] = True
            talk.look()
        elif moment == "writing":
            talk.on_utterance("a.wav")
        elif moment in ("thinking", "looking", "doing", "asking", "speaking"):
            talk.order("Hola")
        if moment == "looking":
            self.works(LOOK)
        elif moment == "doing":
            self.works(DO, "sound")
        elif moment == "asking":
            talk.asked = Plan(None, "¿Apago el Wi-Fi?")
        elif moment == "speaking":
            self.says("text", "Son las dos. Y ")
        talk.refresh()
        self.assertEqual(talk.state, "listening" if moment == "talking" else moment)
        return talk


class TestMoments(Base):
    """The table on the real talk: it comes to the moment that the table says, and what is under way is left or not."""

    LEFT = ("thinking", "looking")             # what the key and Esc stop

    def test_every_cell(self):
        """The key, Esc and closing, in every moment that there is today."""
        for moment, (key, esc, _sentence, close) in CELLS.items():
            if moment.startswith(("their_", "dictat")):
                continue
            for event, cell in (("key", key), ("esc", esc), ("close", close)):
                if moment == "closed" and event != "key":
                    continue
                with self.subTest(moment=moment, event=event):
                    talk = self.be(moment)
                    agent, gate = talk.agent, talk.gate
                    gate.reset_mock()
                    talk.happens(event)
                    if moment == "asking" and event != "key":   # Gate goes, and the desk with its no
                        gate.refuse.assert_called_once()
                        talk.asked = None
                        talk.refresh()
                    then = cell[1] if cell else moment
                    if (moment, event) == ("speaking", "esc"):   # it goes on writing, in silence
                        then = "thinking"
                    self.assertEqual(talk.state, then)
                    self.assertEqual(agent.interrupt.called, event != "close" and (
                        moment in self.LEFT or (moment, event) == ("speaking", "key")))
                    self.assertEqual(talk.ear.on if talk.ear else False, then == "listening")
                    self.assertFalse(then == "closed" and talk.speaker.busy())
                self.doCleanups()
                self.setUp()

    def test_esc_while_it_speaks(self):
        """The rest is not said either, and the microphone waits for the key."""
        talk = self.be("speaking")
        talk.happens("esc")
        self.says("text", "pico. Fin.")
        self.says("done")
        self.assertEqual((talk.speaker.said, talk.state, talk.answer), (["Son las dos."], "paused", "Son las dos. Y pico. Fin."))
        talk.order("Otra")
        self.says("text", "Vale. ")
        self.assertEqual(talk.speaker.said[-1], "Vale.")

    def test_it_is_not_stopped_halfway(self):
        """What changes something goes on, and it says what it is; what comes after it can be stopped."""
        talk = self.be("thinking")
        work = self.works(DO, "sound", "Volumen: 45")
        self.assertEqual(talk.told(), ("Volumen: 45", "sub_doing"))
        talk.happens("key")
        self.assertFalse(talk.order("Otra cosa"))
        talk.agent.interrupt.assert_not_called()
        self.ends(work)
        self.assertEqual((talk.state, talk.listening), ("thinking", True))

    def test_looking(self):
        """It says what it looks at; what was left behind is not of the next order."""
        talk = self.be("thinking")
        work = self.works(LOOK)
        self.assertEqual(talk.told()[0], "using_web")
        talk.happens("key")
        work.cancelled.set()
        talk.order("Otra")
        self.assertEqual(talk.state, "thinking")
        self.works(LOOK, "think_more")         # nothing that is seen
        self.assertEqual(talk.state, "thinking")

    def test_sent_with_the_key(self):
        """What was said so far; if it was nothing, it listens again."""
        talk = self.be("talking")
        talk.happens("key")
        self.assertEqual((talk.state, talk.ear.did[-1]), ("writing", "send"))
        talk.on_utterance(None)
        self.assertEqual(talk.state, "listening")
        talk.ear.talking = True
        talk.happens("key")
        talk.on_utterance("a.wav")
        self.threads.pop()()
        self.assertEqual((talk.state, self.shown[-2]), ("thinking", ("heard", "¿Qué hora es?")))

    def test_dropped(self):
        """Left while it was written down: it goes nowhere. A sentence that comes when nobody listens, neither."""
        talk = self.be("writing")
        talk.happens("esc")
        self.threads.pop()()
        self.assertEqual((talk.state, talk.agent.send.called), ("paused", False))
        talk.on_utterance("b.wav")
        willow.remove.assert_called_with("b.wav")
        self.assertEqual((talk.state, self.threads), ("paused", []))

    def test_muted(self):
        """Muted halfway it is deaf; heard again, it listens, and an answer under way is not lost."""
        talk = self.be("muted")
        self.assertEqual((talk.ear.on, talk.told()), (False, ("muted", "sub_muted")))
        self.muted["SOURCE"] = False
        talk.look()
        self.assertEqual((talk.state, talk.ear.on), ("listening", True))
        talk.order("Hola")
        self.muted["SOURCE"] = True
        talk.look()
        self.assertEqual(talk.state, "thinking")
        talk.happens("key")
        self.assertEqual(talk.state, "muted")

    def test_typed(self):
        """While it is typed it does not listen, and it can always be sent but while something is being changed."""
        talk = self.be("listening")
        self.assertTrue(talk.typing())
        self.assertEqual(talk.state, "paused")
        self.assertTrue(talk.order("¿Qué hora es?"))
        self.assertFalse(talk.typing())

    def test_by_itself(self):
        """With nobody speaking it closes in a minute; never with something under way or its settings open."""
        for moment in ("listening", "paused", "muted", "thinking", "doing", "talking"):
            with self.subTest(moment=moment):
                talk = self.be(moment)
                self.clock += 59
                talk.look()
                self.assertNotEqual(talk.state, "closed")
                self.clock += 61
                talk.held = moment == "paused"
                talk.look()
                self.assertEqual(talk.state == "closed", moment in ("listening", "muted"))
            self.doCleanups()
            self.setUp()


class TestClosing(Base):
    """Closed with something under way: it ends, it is told, and the talk waits five minutes (D29)."""

    def test_with_a_tool_at_work(self):
        """It is not stopped; nothing is said aloud; its end is told once, and only then it begins to wait."""
        talk = self.be("doing")
        talk.happens("close")
        ear = talk.ear
        self.assertIsNone(ear)
        self.assertNotIn("end", talk.timers)
        talk.agent.interrupt.assert_not_called()
        self.ends(talk.desk.working[0])
        self.assertNotIn("end", talk.timers)
        self.says("text", "Hecho. ")
        self.says("done")
        self.assertEqual((self.notices, talk.speaker.said), (["Hecho."], []))
        self.assertIn("end", talk.timers)
        self.assertEqual(self.over, [])

    def test_before_it_was_sent(self):
        """What was already said whole is answered too; what was half said is not."""
        talk = self.be("writing")
        talk.happens("close")
        self.threads.pop()()
        talk.agent.send.assert_called_once_with("¿Qué hora es?")
        self.says("failed", "network")
        self.assertEqual(self.notices, ["No: network. 0."])
        talk.happens("key")
        talk.ear.talking = True
        talk.happens("key")
        talk.happens("close")
        self.assertIn("end", talk.timers)

    def test_while_it_speaks(self):
        """Quiet. What was being heard is not told again, unless something is done after that."""
        talk = self.be("speaking")
        talk.happens("close")
        self.says("done")
        self.assertEqual(self.notices, [])
        self.doCleanups()
        self.setUp()
        talk = self.be("speaking")
        talk.happens("close")
        self.ends(self.works(DO, "sound"))
        self.says("done")
        self.assertEqual(self.notices, ["Son las dos. Y"])

    def test_opened_again(self):
        """At 4 minutes, the same talk with its undos; at 6, an empty one."""
        for minutes, same in ((4, True), (6, False)):
            with self.subTest(minutes=minutes):
                talk = self.be("thinking")
                self.says("done")
                desk, agent = talk.desk, talk.agent
                talk.happens("close")
                self.clock += minutes * 60
                talk.happens("key")
                self.assertEqual((talk.desk is desk, talk.agent is agent, talk.fresh), (same, same, not same))
                self.assertEqual(agent.stop.called, not same)
                self.assertEqual((talk.state, talk.ear.on), ("listening", True))
                self.assertNotIn("end", talk.timers)
            self.doCleanups()
            self.setUp()

    def test_the_end(self):
        """Five minutes closed: nothing is left, and the process can go."""
        talk = self.be("listening")
        talk.happens("close")
        folder = Path(talk.folder)
        self.assertTrue(folder.is_dir())
        self.due("end")
        self.assertEqual((self.over, folder.exists(), talk.speaker.closed), ([True], False, True))
        talk.agent.stop.assert_called_once()
        talk.calls.close.assert_called_once()
        talk.refresh()                         # something of its own that comes late
        self.assertEqual((self.over, talk.timers), ([True], {}))

    def test_opened_while_it_works(self):
        """It goes on, in sight and aloud again; nothing is told in a notice."""
        talk = self.be("thinking")
        talk.happens("close")
        talk.happens("key")
        self.assertEqual(talk.state, "thinking")
        talk.agent.interrupt.assert_not_called()
        self.says("text", "Hecho. ")
        self.says("done")
        self.quiet()
        self.assertEqual((self.notices, talk.speaker.said, talk.state), ([], ["Hecho."], "listening"))

    def test_goodbye(self):
        """It closes when its last words have been said, and nothing is kept; not if the turn failed, nor if they go on."""
        talk = self.be("thinking")
        talk.desk.leaving = True
        self.says("text", "Hasta luego.")
        self.says("done")
        self.assertNotIn("leave", talk.timers)
        self.quiet()
        self.assertFalse(talk.ear.on)
        talk.happens("key")                    # one more thing
        self.due("leave")
        self.assertEqual((self.over, talk.state), ([], "listening"))
        talk.order("Adiós")
        self.assertFalse(talk.desk.leaving)
        talk.desk.leaving = True
        self.says("failed", "network")
        self.quiet()
        self.assertNotIn("leave", talk.timers)
        talk.order("Adiós")
        talk.desk.leaving = True
        self.says("text", "Hasta luego.")
        self.says("done")
        talk.happens("close")                  # closed while it says it: the same
        self.assertEqual(self.over, [True])

    def test_settings_changed(self):
        """Another talk, but not before this turn ends."""
        talk = self.be("thinking")
        agent, desk = talk.agent, talk.desk
        talk.renew()
        self.assertIs(talk.agent, agent)
        self.says("done")
        self.assertIsNot(talk.desk, desk)
        agent.stop.assert_called_once()
        self.assertEqual((talk.told()[1], talk.fresh), ("restarted", True))


class TestCard(Base):
    """The desk asks from its own thread. Until T5c, in Gate."""

    def test_asked(self):
        """While it is up, the talk waits; Esc and closing are a no to it."""
        seen = []
        talk = self.be("thinking")

        def gate(plan, _cancelled):
            """A card, for a moment."""
            seen.append((plan.say, talk.state, talk.ear.on))
            return "no"
        talk.gate.ask = gate
        tool = Tool("wifi", "", takes(), 3, lambda _desk: Plan(lambda _choice: Done("Off."), "¿Apago el Wi-Fi?"))
        talk.desk.tools["wifi"] = tool
        self.assertIn("said no", talk.desk.call("wifi", {}, threading.Event()))
        self.assertEqual((seen, talk.state), ([("¿Apago el Wi-Fi?", "asking", False)], "thinking"))

    def test_what_is_done_is_seen(self):
        """The desk tells what it is doing while it does it; a question that was answered is not its name."""
        talk, seen = self.be("thinking"), []
        for level, say in ((DO, "Volumen: 45"), (3, "doing")):
            talk.gate.ask = lambda _plan, _cancelled: "yes"
            tool = Tool("sound", "", takes(), level,
                        lambda _desk: Plan(lambda _choice: seen.append(talk.told()[0]) or Done("Done."), "Volumen: 45"))
            talk.desk.tools["sound"] = tool
            talk.desk.call("sound", {}, threading.Event())
            self.assertEqual((seen.pop(), talk.desk.working, talk.state), (say, [], "thinking"))


class TestTurns(Base):
    """A turn of the talk: what is shown and said, and when the microphone is on."""

    def test_a_turn(self):
        """Said sentence by sentence, the microphone off until the last one ends."""
        talk = self.be("thinking")
        talk.agent.send.assert_called_once_with("Hola")
        self.assertEqual((talk.desk.sentence, self.shown), ("Hola", [("heard", "Hola"), ("said", "")]))
        self.says("text", "\n")                # the end of a block with nothing in it is not an answer
        self.assertEqual(len(self.shown), 2)
        for piece in ("Son las", " dos. Buen", " provecho"):
            self.says("text", piece)
        self.assertEqual((talk.speaker.said, self.shown[-1]), (["Son las dos."], ("said", "Son las dos. Buen provecho")))
        self.says("done")
        self.assertEqual((talk.speaker.said, talk.ear.on), (["Son las dos.", "Buen provecho"], False))
        self.quiet()
        self.assertEqual((talk.state, talk.ear.on), ("listening", True))

    def test_waits_for_the_key(self):
        """With the setting off, the microphone does not open by itself."""
        self.config["continuous"] = False
        talk = self.be("doing")
        talk.happens("key")                    # it is only told that it is not stopped
        self.ends(talk.desk.working[0])
        self.says("done")
        self.assertEqual(talk.state, "paused")

    def test_why_it_does_not_answer(self):
        """Shown and said aloud, with the microphone off; also after half an answer. Then it listens again."""
        talk = self.be("thinking")
        self.says("failed", "spent", 7)
        self.assertEqual((self.shown[-1][1], talk.speaker.said, talk.ear.on), ("No: spent. 7.", ["No: spent.", "7."], False))
        self.quiet()
        self.assertTrue(talk.ear.on)
        talk.order("Hola")
        self.says("text", "Pues mira")
        self.says("failed", "server")
        self.assertEqual((talk.speaker.said[2:], self.shown[-1][1]), (["Pues mira", "No: server.", "0."], "Pues mira\nNo: server. 0."))

    def test_nobody_takes_it(self):
        """An agent that ended gives its place to another, with the same order; if that one cannot either, it is said."""
        talk = self.be("listening")
        talk.agent.ready.return_value = False
        talk.order("Hola")
        self.assertEqual(len(self.agents), 2)
        talk.agent.send.assert_called_once_with("Hola")
        talk.agent.send.return_value = False
        talk.order("Hola")
        self.assertEqual(self.shown[-1], ("said", "No: failed. 0."))

    def test_no_claude(self):
        """It is said as soon as it opens."""
        self.patch(claude, "program", lambda: None)
        talk = self.talk
        talk.happens("key")
        self.assertEqual((self.shown[-1], talk.state), (("said", "No: no_agent. 0."), "speaking"))
        self.quiet()
        self.assertEqual(talk.state, "listening")

    def test_left_behind(self):
        """What an agent that was left still says is of nobody."""
        talk = self.be("thinking")
        old, talk.agent = talk.agent, mock.Mock()
        talk.on_event(old, claude.Event("failed", "failed"))
        self.assertEqual(talk.state, "thinking")

    def test_noise_that_was_nothing(self):
        """What was heard had no words: it listens again."""
        self.heard_as = ""
        talk = self.be("writing")
        self.threads.pop()()
        self.assertEqual((talk.state, talk.ear.on, self.shown), ("listening", True, []))

    def test_no_sound(self):
        """Sound off: only shown, and said so."""
        self.muted["SINK"] = True
        talk = self.be("thinking")
        self.says("failed", "network")
        self.assertEqual((talk.speaker.said, talk.state, talk.told()[1]), ([], "listening", "sound_off"))

    def test_late_end_of_speech(self):
        """The end of a sentence noticed late does not open the microphone over the next one."""
        talk = self.be("speaking")
        self.says("done")
        talk.on_quiet()
        self.assertFalse(talk.ear.on)

    def test_voice_sample(self):
        """The settings' sample of a voice is not heard by the microphone either, and is not for now in an answer."""
        talk = self.be("listening")
        talk.try_voice()
        self.assertFalse(talk.ear.on)
        self.quiet()
        self.assertTrue(talk.ear.on)
        talk.order("Hola")
        talk.try_voice()
        self.assertEqual(talk.speaker.said, ["sample"])

    def test_another_voice(self):
        """A voice of the other gender is told once."""
        talk = self.be("listening")
        talk.config["voice"] = "em_santa"
        talk.order("Uno")
        self.assertIn("masculine", talk.agent.send.call_args.args[0])
        talk.order("Dos")
        talk.agent.send.assert_called_with("Dos")


class TestListener(unittest.TestCase):
    """The real ear, with a microphone of bytes."""

    VOICE, SILENCE = b"\x00\x20" * 480, b"\x00\x00" * 480

    def hear(self, frames, at=None):
        """What comes of these frames. `at`: frame → what is done to the ear just before it."""
        came = []
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(hear.subprocess, "Popen") as popen, \
                mock.patch.object(hear.GLib, "idle_add", lambda func, *args: late.append((func, args))):
            late, sound, at = [], io.BytesIO(b"".join(frames)), at or {}
            ear = hear.Listener(lambda path: came.append(Path(path).stat().st_size if path else None), folder)
            count = iter(range(len(frames) + 1))

            def read(size):
                """One more frame."""
                at.get(next(count), lambda _ear: None)(ear)
                return sound.read(size)
            popen.return_value.stdout.read = read
            ear.listen(True)
            with mock.patch.object(ear, "is_alive", return_value=True):
                ear.run()
            talking = ear.talking
            for func, args in late:
                func(*args)
            left = len(list(Path(folder).iterdir()))
        return came, talking, ear, left

    def test_a_sentence(self):
        """True from the first words until the window has them; nothing after a noise."""
        came, talking, ear, _left = self.hear([self.SILENCE] * 10 + [self.VOICE] * 20 + [self.SILENCE] * 40)
        self.assertEqual((len(came), talking, ear.talking, ear.mode), (1, True, False, "off"))
        came, talking, ear, _left = self.hear([self.SILENCE] * 10 + [self.VOICE] * 3 + [self.SILENCE] * 40)
        self.assertEqual((came, talking, ear.mode), ([], False, "on"))

    def test_sent(self):
        """With the key it goes at once; with nothing said, that is told."""
        frames = [self.SILENCE] * 10 + [self.VOICE] * 60
        came, _talking, ear, _left = self.hear(frames, {40: hear.Listener.send})
        self.assertEqual((len(came), ear.mode), (1, "off"))
        self.assertGreater(came[0], 25 * 960)
        came, _talking, _ear, _left = self.hear([self.SILENCE] * 30, {15: hear.Listener.send})
        self.assertEqual(came, [None])

    def test_dropped(self):
        """What was said up to there goes nowhere, and it goes on listening; also if its file was already written."""
        frames = [self.SILENCE] * 10 + [self.VOICE] * 20 + [self.SILENCE] * 40 + [self.VOICE] * 20 + [self.SILENCE] * 40
        for when in (25, 65):                  # halfway through it; once it was on its way
            came, _talking, _ear, left = self.hear(frames, {when: hear.Listener.drop})
            self.assertEqual((len(came), left), (1, 1))
        with mock.patch.object(hear.GLib, "idle_add", lambda func, *args: func(*args)):
            ear = hear.Listener(self.fail, "/nowhere")
            ear.listen(True)
            batch = ear.batch
            ear.drop()                         # at the very moment that it ended
            ear.post(None, batch)
        self.assertEqual(ear.mode, "on")

    def test_deaf(self):
        """Closed, what was half said is thrown away; what was being sent is not."""
        frames = [self.SILENCE] * 10 + [self.VOICE] * 20 + [self.SILENCE] * 40
        came, talking, _ear, _left = self.hear(frames, {20: lambda ear: ear.listen(False)})
        self.assertEqual((came, talking), ([], False))
        came, _talking, _ear, _left = self.hear(frames, {25: lambda ear: (ear.send(), ear.listen(False))})
        self.assertEqual(len(came), 1)

    def test_no_microphone(self):
        """What is sent is answered, even so."""
        came = []
        with mock.patch.object(hear.GLib, "idle_add", lambda func, *args: func(*args)):
            ear = hear.Listener(came.append, "/nowhere")
            ear.listen(True)
            ear.send()
        self.assertEqual(came, [None])


if __name__ == "__main__":
    unittest.main()
