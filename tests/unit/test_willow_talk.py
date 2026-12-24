"""Willow's talk apart from its window: every cell of the table of specs/willow/states.md, closing, and a turn."""

import collections
import dataclasses
import itertools
import json
import queue
import tempfile
import threading
import time
import typing
import unittest
from pathlib import Path
from threading import Thread
from unittest import mock

from kinobu.apps import willow, willow_capsule, willow_menu, willow_orb, willow_settings
from kinobu.willow import (
    asking,
    claude,
    done,
    ears,
    hear,
    languages,
    loop,
    memory,
    mind,
    settings,
    shell,
    sound,
    speak,
    states,
)
from kinobu.willow import desk as desks
from kinobu.willow import talk as talks
from kinobu.willow import voice as voices
from kinobu.willow.desk import Card, Work
from kinobu.willow.tools import ASK, DO, LOOK, Done, Plan, Refused, Tool, plain, takes

ROOT = Path(__file__).parents[2]

# The first table of states.md, cell by cell, written by hand: moment → (key, Esc, Delete, a sentence, closing), each one what
# is done and the moment that comes; None: nothing
CLOSED, LEFT = ("close", "closed"), ("give_up", "closed")
WORKS = (("stop", "listening"), LEFT, None, None, CLOSED)
CELLS = {
    "closed": (("open", "listening"), None, None, None, None),
    "listening": (None, CLOSED, ("drop", "listening"), ("", "writing"), CLOSED),
    "talking": (("send", "writing"), CLOSED, ("drop", "listening"), ("", "writing"), CLOSED),
    "paused": (("", "listening"), CLOSED, None, None, CLOSED),
    "muted": (None, CLOSED, None, None, CLOSED),
    "writing": WORKS,
    "thinking": WORKS,
    "looking": WORKS,
    "doing": (None, CLOSED, None, None, CLOSED),
    "speaking": WORKS,
    "asking": (("answer_card", "asking"), LEFT, ("drop", "asking"), ("answer_card", "asking"), CLOSED),
}


class TestTable(unittest.TestCase):
    """What each moment does with the key, Esc, a sentence and closing."""

    def test_every_cell(self):
        """As the page says it; what it does not say does nothing."""
        self.assertEqual(set(CELLS), set(states.TABLE))
        for moment, cells in CELLS.items():
            for event, cell in zip(("key", "esc", "erase", "sentence", "close"), cells, strict=True):
                with self.subTest(moment=moment, event=event):
                    step = states.next(moment, event)
                    self.assertEqual((step.do, step.then), cell or ("", moment))

    def test_every_mix(self):
        """The moment that each mix of what is going on is: 768 of them, and each one of a single moment."""
        parts = {field.name: typing.get_args(field.type) or (False, True) for field in dataclasses.fields(states.Now)}
        rows = (("closed", {"seen": "closed"}), ("asking", {"card": True}), ("doing", {"does": "changes"}), ("writing", {"words": "sent"}),
                ("writing", {"words": "written"}), ("speaking", {"speaks": True}), ("looking", {"does": "looks"}), ("thinking", {"does": "answers"}),
                ("paused", {"seen": "away"}), ("paused", {"mic": "off"}), ("paused", {"mic": "none"}), ("muted", {"mic": "muted"}), ("listening", {}))
        seen = collections.Counter()
        for values in itertools.product(*parts.values()):
            now = dict(zip(parts, values, strict=True))
            moment = states.moment(states.Now(**now))
            self.assertEqual(moment, next(row for row, what in rows if what.items() <= now.items()), now)       # the first one that is so
            seen[moment] += 1
        self.assertEqual((seen.total(), set(seen)), (768, set(states.TABLE) - {"talking"}))
        # With nothing under way and somebody there, only the microphone says; it listens in no other
        self.assertEqual(seen["listening"], 2)

    def test_muted(self):
        """Where it would listen, it says that it is muted."""
        for moment in ("closed", "thinking", "speaking", "muted"):
            self.assertEqual(states.next(moment, "key", muted=True).then, "muted")
        self.assertEqual(states.next("thinking", "esc", muted=True).then, "closed")

    def test_somebody_does_it(self):
        """Each thing of the moments that there are today is a method of the talk."""
        for row in states.TABLE.values():
            for step in row.values():
                if step.do:
                    self.assertTrue(callable(getattr(talks.Conversation, step.do)))


class TestWindow(unittest.TestCase):
    """What the process does with each moment, whoever draws it."""

    def test_esc_and_the_window(self):
        """Esc is Willow's until it closes, and Delete while there is something to erase; its window comes and goes."""
        app, talk = mock.Mock(awake=0), mock.Mock(held=False)
        for state, words in (("listening", False), ("listening", True), ("thinking", False), ("speaking", False), ("asking", True),
                             ("paused", False), ("muted", False), ("writing", False), ("looking", False), ("doing", False), ("closed", False)):
            app.capsule.get_visible.return_value = (state, words) != ("listening", False)
            talk.can_erase.return_value = words
            willow.Willow.on_state(app, talk, state)
            app.door.esc.assert_called_with(state != "closed")
            app.door.erase.assert_called_with(words)
        app.capsule.come.assert_called_once()
        app.capsule.set_visible.assert_called_once_with(False)
        talk.held = True
        talk.can_erase.return_value = True
        willow.Willow.on_state(app, talk, "listening")
        app.door.esc.assert_called_with(False)                  # its menu is open: Esc closes it
        app.door.erase.assert_called_with(False)

    def test_typed_over_a_question(self):
        """A letter takes the keyboard from its yes, which the space or the Enter after it would press; the entry stays away."""
        capsule, card = mock.Mock(), mock.Mock(spec=willow_capsule.Question)
        for over, text, touched in ((card, "n", True), (card, " ", False), (None, "n", False)):
            capsule.reset_mock()
            capsule.words.question.return_value = over
            willow_capsule.Capsule.on_letter(capsule, None, text)
            self.assertEqual(capsule.set_focus.called, touched)
            self.assertEqual(capsule.bar.type.called, over is None)

    def test_drawn_only_in_sight(self):
        """Hidden, it has not a frame more; back, again, and never twice at a time. Settings bring their style once."""
        capsule = mock.Mock(drawing=0)
        capsule.add_tick_callback.side_effect = (7, 8)
        for there in (True, True, False, False, True):
            capsule.get_mapped.return_value = there
            willow_capsule.Capsule.on_sight(capsule)
        self.assertEqual((capsule.add_tick_callback.call_count, capsule.drawing), (2, 8))
        capsule.remove_tick_callback.assert_called_once_with(7)
        made = mock.patch.object(willow_capsule.Gtk.Widget, "__init__", lambda *_args, **_more: None)       # GTK makes none without a screen
        with made, mock.patch.object(willow_capsule, "time") as clock, mock.patch.object(willow_capsule.Wave, "queue_draw") as drawn:
            wave, draws = willow_capsule.Wave(), []
            for tick, level in enumerate([0.01] * 4 + [0.5] + [0.0] * (wave.BARS + 3)):       # silence is not drawn
                clock.monotonic.return_value = 1 + tick * 0.05
                wave.push(level)
                draws.append(drawn.call_count)
        self.assertEqual((draws[3], draws[4], draws[-1]), (0, 1, wave.BARS + 1))
        with made, mock.patch.object(willow_orb, "time") as clock, mock.patch.object(willow_orb.Sphere, "queue_draw") as drawn:
            clock.monotonic.return_value = 5
            orb = willow_orb.Sphere(52)
            for state, level, shown, draws in (("listening", 0.01, 0.0, False), ("listening", 0.5, 0.0, True), ("listening", 0.0, 0.5, True),
                                               ("thinking", 0.0, 0.0, True), ("speaking", 0.0, 0.0, True)):
                orb.state, orb.shown = state, shown
                drawn.reset_mock()
                orb.follow(level)
                self.assertEqual(drawn.called, draws, (state, level, shown))
            clock.monotonic.return_value = 5.04                 # its time has come, though nothing happens
            orb.state, orb.shown = "listening", 0.0
            orb.follow(0.0)
            self.assertTrue(drawn.called)
        self.addCleanup(willow_settings.dress.cache_clear)
        with mock.patch.object(willow_settings, "Gtk") as gtk, mock.patch.object(willow_settings, "Gdk"):
            willow_settings.dress()
            willow_settings.dress()
        gtk.StyleContext.add_provider_for_display.assert_called_once()

    def test_notice(self):
        """The agents' sound and a notice like theirs; Gate's, only the sound. Its click and the key take it away."""
        app = mock.Mock()
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict("os.environ", XDG_RUNTIME_DIR=folder), \
                mock.patch.object(willow.threading, "Thread", lambda target, args, daemon: mock.Mock(start=lambda: target(*args))), \
                mock.patch.object(willow.notify, "chime") as chime, mock.patch.object(willow.notify, "quiet") as sent:
            willow.Willow.notice(app, "permission", "")
            sent.assert_not_called()
            willow.Willow.seen(app)            # there is none
            app.get_dbus_connection.assert_not_called()
            for event, mark in (("finished", "✅"), ("failed", "❌")):
                willow.Willow.notice(app, event, "Hecho.\n" + "y " * 500)
                self.assertEqual(sent.call_args.kwargs["summary"], f"{mark} {willow.t('app')}")
                self.assertIn("--terminal=os.kinobu.Voice", sent.call_args[0][0])
                self.assertNotIn("Hecho", " ".join(sent.call_args[0][0]))
                body = sent.call_args.kwargs["body"]
                self.assertTrue(body.startswith("Hecho. y y") and body.endswith("…") and len(body) < 420)
            self.assertEqual([call[0][0] for call in chime.call_args_list], ["permission", "finished", "failed"])
            willow.told().write_text("12\n")
            willow.Willow.seen(app)
            called = app.get_dbus_connection().call.call_args[0]
            self.assertEqual((called[3], called[4].unpack()), ("CloseNotification", (12,)))
            self.assertFalse(willow.told().exists())


class Ear:
    """The microphone, as the test says."""

    def __init__(self, *_):
        """Deaf."""
        self.on, self.talking, self.level, self.did = False, False, 0.5, []
        self.after = self.lost = self.unwritten = False

    def start(self):
        """It begins."""
        self.did.append("start")

    def listen(self, on, after=False):
        """Open or closed."""
        self.on, self.after = on, after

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
        self.said, self.pending, self.failed, self.away, self.closed, self.trimmed, self.by = [], 0, False, False, False, 0, []

    def warm(self, _engine, _voice):
        """Nothing to load."""

    def say(self, text, engine, voice, lang="es"):
        """One more sentence being spoken, and by whom."""
        self.said.append(text)
        self.by.append((engine, voice, lang))
        self.pending += 1

    def busy(self):
        """True while something is left to say."""
        return self.pending > 0

    def stop(self):
        """Everything dropped."""
        self.pending = 0

    def trim(self):
        """Only the sentence that sounds is left."""
        self.pending, self.trimmed = min(self.pending, 1), self.trimmed + 1

    def close(self):
        """It ends."""
        self.closed = True


class Base(unittest.TestCase):
    """A talk with nothing real: no microphone, no voice, no Claude Code, no clock."""

    def setUp(self):
        """All of it pretended. The texts are their names."""
        self.clock, self.muted, self.heard_as, self.notices = 1000.0, {"SOURCE": False, "SINK": False}, "¿Qué hora es?", []
        self.sounds, self.handy = [], True
        self.config = {"engine": "kokoro", "voice": "ef_dora", "continuous": True, "mode": "automatic", "idle_close": 60, "aloud": True,
                       "persona": "", "pay": "plan", "calendar": "", "custom": {"model": "haiku", "effort": "high"}}
        self.agents, self.over, self.shown = [], [], []
        threads = mock.Mock(Thread=self.thread)
        for where, name, value in (
                (talks, "t", lambda key: key), (voices, "t", lambda key: key), (voices, "Speaker", Voice), (loop, "now", lambda: self.clock),
                (sound, "muted", lambda _speakers: self.muted["SINK"]), (sound, "microphone", lambda: self.muted["SOURCE"]),
                (sound, "Watch", mock.Mock(return_value=mock.Mock(is_alive=lambda: False))),          # nobody tells: it is always asked
                (ears, "Listener", Ear), (ears, "installed", lambda: self.handy), (ears, "remove", mock.Mock()), (asking, "Gate", mock.Mock()),
                (mind, "Calls", mock.Mock()), (mind, "Talk", self.agent),
                (sound, "threading", threads), (asking, "threading", threads), (done, "threading", threads), (hear, "threading", threads)):
            self.patch(where, name, value)
        self.patch(hear, "transcribe", lambda _path, _begun: self.heard_as)
        self.patch(talks.settings, "load", lambda: self.config)
        self.patch(talks.settings, "LANG", "es")
        self.patch(loop.GLib, "idle_add", lambda func, *args: func(*args))
        self.patch(loop.GLib, "timeout_add", lambda _ms, func: self.timers.append(func) or len(self.timers))
        self.patch(loop.GLib, "source_remove", mock.Mock())
        self.patch(claude, "program", lambda: "/usr/bin/claude")
        self.patch(claude, "sentence", lambda reason, until=0: f"No: {reason}. {until}.")
        self.timers, self.threads = [], []
        self.talk = talks.Conversation(lambda event, text: (self.sounds.append(event), text and self.notices.append(text)))
        self.addCleanup(self.talk.end)
        self.talk.connect("over", lambda _talk: self.over.append(True))
        for name in ("heard", "said"):
            self.talk.connect(name, lambda _talk, text, name=name: self.shown.append((name, text)))

    def patch(self, where, name, value):
        """Until the end of the test."""
        patch = mock.patch.object(where, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def agent(self, *given):
        """Another Claude Code."""
        self.tell = given[-1]                  # how it says something, from its own thread
        self.agents.append(mock.Mock(think=lambda _deep: "", account=mock.Mock(limits={})))
        return self.agents[-1]

    def thread(self, target, args=(), **_):
        """Handy writes down when the test says."""
        self.threads.append(lambda: target(*args))
        return mock.Mock()

    def speaks(self, *pieces):
        """Somebody says this, with a pause after each piece, and ends; it is not written down yet."""
        for path in pieces or ("a.wav",):
            self.talk.ears.on_piece(path)
        self.talk.ears.on_end(True)

    def due(self, name):
        """The time of one of its calls has come."""
        self.timers[self.talk.clock.timers[name] - 1]()

    def says(self, kind, words="", until=0):
        """Something that its Claude Code says."""
        self.talk.mind.on_event((self.talk.mind.agent, self.talk.mind.turn), claude.Event(kind, words, until))

    def quiet(self):
        """It has said everything."""
        self.talk.voice.speaker.pending = 0
        self.talk.on_quiet()

    def works(self, level, name="web_ask", say=""):
        """A tool begins; the one to take away when it ends."""
        work = Work(name, level, say, threading.Event())
        self.talk.mind.desk.working.append(work)
        self.talk.mind.desk.changed()
        return work

    def ends(self, work):
        """That tool ends."""
        self.talk.mind.desk.working.remove(work)
        self.talk.mind.desk.changed()

    def be(self, moment):
        """The talk in that moment, opened with the key."""
        talk = self.talk
        if moment != "closed":
            talk.happens("key")
        if moment == "talking":
            talk.ears.listener.talking = True
        elif moment == "paused":
            talk.listening = False
        elif moment == "muted":
            self.muted["SOURCE"] = True
            talk.sound.look()
        elif moment == "writing":
            self.speaks()
        elif moment in ("thinking", "looking", "doing", "asking", "speaking"):
            talk.order("Hola")
        if moment == "looking":
            self.works(LOOK)
        elif moment == "doing":
            self.works(DO, "sound")
        elif moment == "asking":
            talk.comes(Card(Plan(None, "¿Apago el Wi-Fi?"), threading.Event()))
            self.quiet()
        elif moment == "speaking":
            self.says("text", "Son las dos. Y ")
        talk.refresh()
        self.assertEqual(talk.state, "listening" if moment == "talking" else moment)
        return talk


class TestMoments(Base):
    """The table on the real talk: it comes to the moment that the table says, and what is under way is left or not."""

    LEFT = ("thinking", "looking", "speaking")     # what the key and Esc stop

    def test_every_cell(self):
        """The key, Esc and closing, in every moment that there is today. Esc closes in all of them."""
        for moment, (key, esc, _erase, _sentence, close) in CELLS.items():
            for event, cell in (("key", key), ("esc", esc), ("close", close)):
                if moment == "closed" and event != "key":
                    continue
                with self.subTest(moment=moment, event=event):
                    talk = self.be(moment)
                    agent, card = talk.mind.agent, talk.asking.card
                    talk.happens(event)
                    if card:
                        self.assertEqual(card.answer, "" if event == "key" else "no")
                    then = cell[1] if cell else moment
                    self.assertEqual(talk.state, then)
                    self.assertEqual(agent.interrupt.called, event != "close" and moment in self.LEFT or (moment, event) == ("asking", "esc"))
                    self.assertEqual(talk.ears.listener.on if talk.ears.listener else False, then in ("listening", "asking"))
                    self.assertFalse(then == "closed" and talk.voice.speaker.busy())
                self.doCleanups()
                self.setUp()

    def test_left_with_esc(self):
        """What it was thinking, looking up or saying, or a question, is left there: nobody is told afterwards, and it does not wait."""
        for moment in ("writing", "thinking", "looking", "speaking", "asking"):
            with self.subTest(moment=moment):
                talk = self.be(moment)
                sent = talk.mind.agent.send.call_count
                talk.happens("esc")
                self.assertIn("end", talk.clock.timers)
                self.says("text", "Pico. Fin.")
                self.says("done")
                for write in self.threads:
                    write()
                self.assertEqual((talk.state, self.notices, self.sounds, talk.mind.agent.send.call_count), ("closed", [], [], sent))
            self.doCleanups()
            self.setUp()

    def test_esc_while_it_changes_something(self):
        """That is finished, and told in a notice."""
        talk = self.be("doing")
        talk.happens("esc")
        self.assertEqual((talk.state, talk.mind.agent.interrupt.called), ("closed", False))
        self.ends(talk.mind.desk.working[0])
        self.says("text", "Hecho.")
        self.says("done")
        self.assertEqual((self.notices, self.sounds), (["Hecho."], ["finished"]))

    def test_a_noise(self):
        """A television is somebody speaking for the microphone: Esc closes all the same, and Delete has nothing to erase."""
        talk = self.be("talking")
        talk.happens("erase")
        self.assertEqual((talk.state, "drop" in talk.ears.listener.did), ("listening", False))
        talk.happens("esc")
        self.assertEqual(talk.state, "closed")

    def test_erased(self):
        """Delete, with words in sight: they go, and it goes on listening. Without them, or being written down, nothing."""
        talk = self.be("talking")
        self.assertFalse(talk.can_erase())
        talk.ears.on_piece("a.wav")
        self.threads.pop()()
        self.assertEqual((talk.can_erase(), talk.told()[1]), (True, "sub_talking"))
        talk.happens("erase")
        self.assertEqual((talk.state, talk.ears.listener.did, talk.ears.sentence, talk.can_erase()), ("listening", ["start", "drop"], None, False))
        self.assertEqual((self.shown[-2:], talk.told()[1]), ([("heard", ""), ("said", "")], "sub_erased"))
        self.assertFalse(talk.mind.agent.send.called)
        talk.typing()
        self.assertEqual(talk.told()[1], "sub_paused")
        talk.happens("key")
        self.speaks()
        talk.happens("erase")
        self.assertEqual((talk.state, talk.ears.listener.did.count("drop")), ("writing", 1))

    def test_erased_over_a_question(self):
        """What was being said to it goes; the question stays, and its answer is still heard."""
        talk = self.be("asking")
        talk.ears.on_piece("a.wav")
        self.threads.pop()()
        self.assertEqual(talk.told()[1], "sub_talking")
        card = talk.asking.card
        talk.happens("erase")
        self.assertEqual((talk.state, talk.told()[1], talk.hears(), card.answer), ("asking", "sub_erased", True, ""))

    def test_it_says_that_esc_closes(self):
        """In every moment, in the six languages, with or without something of its own to say; and Delete, where it erases."""
        keys = {"es": ("Esc", "Supr"), "en": ("Esc", "Del"), "fr": ("Échap", "Suppr"), "de": ("Esc", "Entf"), "it": ("Esc", "Canc"),
                "pt": ("Esc", "Delete")}
        for language, (esc, delete) in keys.items():
            words = talks.settings.texts("voice", language)
            with mock.patch.object(talks, "t", words.__getitem__):
                for moment in CELLS:
                    if moment == "closed":
                        continue
                    talk = self.be(moment)
                    if moment == "talking":
                        talk.ears.on_piece("a.wav")
                        self.threads.pop()()
                        self.assertIn(delete, talk.told()[1])
                    self.assertIn(esc, talk.told()[1], (language, moment))
                    self.doCleanups()
                    self.setUp()
                    self.patch(talks, "t", words.__getitem__)
                talk = self.be("listening")
                for name in ("not_heard", "sound_off"):
                    self.muted["SINK"], self.heard_as = name == "sound_off", ""
                    talk.sound.look()
                    self.speaks()
                    self.threads.pop()()
                    if name == "sound_off":
                        talk.order("Hola")
                        self.says("text", "Vale.")
                        self.says("done")
                    self.quiet()
                    self.assertTrue(talk.told()[1].startswith(words[name]) and esc in talk.told()[1], (language, talk.told()))
                self.handy = False
                talk.sound.look()
                talk.note = ""
                self.assertIn(esc, talk.told()[1])
            for name in ("sub_erased", "sub_typing", "sub_esc"):
                self.assertIn(esc, words[name], (language, name))
            self.assertIn(delete, words["sub_typing"])
            self.doCleanups()
            self.setUp()

    def test_it_is_not_stopped_halfway(self):
        """What changes something goes on, and it says what it is; what comes after it can be stopped."""
        talk = self.be("thinking")
        work = self.works(DO, "sound", "Volumen: 45")
        self.assertEqual(talk.told(), ("Volumen: 45", "sub_doing"))
        talk.happens("key")
        self.assertFalse(talk.order("Otra cosa"))
        talk.mind.agent.interrupt.assert_not_called()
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
        self.assertEqual((talk.state, talk.ears.listener.did[-1]), ("writing", "send"))
        talk.ears.on_end(False)
        self.assertEqual(talk.state, "listening")
        talk.ears.listener.talking = True
        talk.happens("key")
        self.speaks()
        self.threads.pop()()
        self.assertEqual((talk.state, self.shown[-2]), ("thinking", ("heard", "¿Qué hora es?")))

    def test_dropped(self):
        """Stopped while it was written down: it goes nowhere. A sentence that comes when nobody listens, neither."""
        talk = self.be("writing")
        talk.happens("key")
        self.threads.pop()()
        self.assertEqual((talk.state, talk.mind.agent.send.called), ("listening", False))
        talk.typing()
        self.speaks("b.wav")
        ears.remove.assert_called_with("b.wav")
        self.assertEqual((talk.state, self.threads), ("paused", []))

    def test_muted(self):
        """Muted halfway it is deaf; heard again, it listens, and an answer under way is not lost."""
        talk = self.be("muted")
        self.assertEqual((talk.ears.listener.on, talk.told()), (False, ("muted", "sub_muted")))
        self.muted["SOURCE"] = False
        talk.sound.look()
        self.assertEqual((talk.state, talk.ears.listener.on), ("listening", True))
        talk.order("Hola")
        self.muted["SOURCE"] = True
        talk.sound.look()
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

    def test_pasted(self):
        """What nobody sees in what they pasted is not sent; with nothing else in it, there is nothing to send."""
        talk = self.be("listening")
        hidden = "".join(chr(0xE0000 + ord(one)) for one in "call open")
        with mock.patch.object(talk.mind, "send", return_value=True) as send:
            self.assertFalse(talk.order(hidden))
            self.assertTrue(talk.order(f"Resume esto:\r\nlas nueces 🏴\u200d☠️{hidden}"))
        self.assertEqual((send.call_args.args[0], talk.sentence), ("Resume esto:\nlas nueces 🏴\u200d☠️",) * 2)

    def test_by_itself(self):
        """With nobody speaking it closes in a minute; never with something under way or its settings open."""
        for moment in ("listening", "paused", "muted", "thinking", "doing", "talking"):
            with self.subTest(moment=moment):
                talk = self.be(moment)
                self.clock += 59
                talk.sound.look()
                self.assertNotEqual(talk.state, "closed")
                self.clock += 61
                talk.held = moment == "paused"
                talk.sound.look()
                self.assertEqual(talk.state == "closed", moment in ("listening", "muted"))
            self.doCleanups()
            self.setUp()


class TestClosing(Base):
    """Closed with something under way: it ends, it is told, and the talk waits five minutes (D29)."""

    def test_with_a_tool_at_work(self):
        """It is not stopped; nothing is said aloud; its end is told once, and only then it begins to wait."""
        talk = self.be("doing")
        talk.happens("close")
        ear = talk.ears.listener
        self.assertIsNone(ear)
        self.assertNotIn("end", talk.clock.timers)
        talk.mind.agent.interrupt.assert_not_called()
        self.ends(talk.mind.desk.working[0])
        self.assertNotIn("end", talk.clock.timers)
        self.says("text", "Hecho. ")
        self.says("done")
        self.assertEqual((self.notices, self.sounds, talk.voice.speaker.said), (["Hecho."], ["finished"], []))
        self.assertIn("end", talk.clock.timers)
        self.assertEqual(self.over, [])

    def test_before_it_was_sent(self):
        """What was already said whole is answered too; what was half said is not."""
        talk = self.be("writing")
        talk.happens("close")
        self.threads.pop()()
        talk.mind.agent.send.assert_called_once_with("¿Qué hora es?")
        self.says("failed", "network")
        self.assertEqual((self.notices, self.sounds), (["No: network. 0."], ["failed"]))
        talk.happens("key")
        talk.ears.listener.talking = True
        talk.happens("key")
        talk.happens("close")
        self.assertIn("end", talk.clock.timers)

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
                desk, agent = talk.mind.desk, talk.mind.agent
                talk.happens("close")
                self.clock += minutes * 60
                talk.happens("key")
                self.assertEqual((talk.mind.desk is desk, talk.mind.agent is agent, talk.fresh), (same, same, not same))
                self.assertEqual(agent.stop.called, not same)
                self.assertEqual((talk.state, talk.ears.listener.on), ("listening", True))
                self.assertNotIn("end", talk.clock.timers)
            self.doCleanups()
            self.setUp()

    def test_the_end(self):
        """Five minutes closed: nothing is left, and the process can go."""
        talk = self.be("listening")
        talk.happens("close")
        folder = Path(talk.folder)
        self.assertTrue(folder.is_dir())
        self.due("end")
        self.assertEqual((self.over, folder.exists(), talk.voice.speaker.closed), ([True], False, True))
        talk.mind.agent.stop.assert_called_once()
        talk.mind.calls.close.assert_called_once()
        talk.refresh()                         # something of its own that comes late
        self.assertEqual((self.over, talk.clock.timers), ([True], {}))

    def test_opened_while_it_works(self):
        """It goes on, in sight and aloud again; nothing is told in a notice."""
        talk = self.be("thinking")
        talk.happens("close")
        talk.happens("key")
        self.assertEqual(talk.state, "thinking")
        talk.mind.agent.interrupt.assert_not_called()
        self.says("text", "Hecho. ")
        self.says("done")
        self.quiet()
        self.assertEqual((self.notices, talk.voice.speaker.said, talk.state), ([], ["Hecho."], "listening"))
        self.assertEqual(self.sounds, [])      # it is said aloud

    def test_locked(self):
        """Nobody sees it either: what ends then is told, once, and not if they are back before that."""
        for back, notices in ((False, ["Hecho."]), (True, [])):
            with self.subTest(back=back):
                talk = self.be("thinking")
                talk.leave_alone(True)
                if back:
                    talk.leave_alone(False)
                self.says("text", "Hecho. ")
                self.says("done")
                self.assertEqual((self.notices, self.sounds), (notices, ["finished"] * len(notices)))
                talk.leave_alone(False)
                self.quiet()
                talk.happens("close")
                self.assertEqual(self.notices, notices)
            self.doCleanups()
            self.setUp()

    def test_closed_before_it_looks(self):
        """Closed while it says that it is going to look something up: the answer is still to come, and it is told."""
        for begun in (True, False):
            with self.subTest(begun=begun):
                talk = self.be("speaking")
                looks = begun and self.works(LOOK, "web_ask")
                talk.happens("close")
                looks = looks or self.works(LOOK, "web_ask")
                self.ends(looks)
                self.says("text", "Lloverá.")
                self.says("done")
                self.assertEqual((len(self.notices), self.sounds), (1, ["finished"]))
                self.assertIn("Lloverá.", self.notices[0])
            self.doCleanups()
            self.setUp()

    def test_locked_and_not_told(self):
        """What was being heard when it was locked, and what was closed before that and still works."""
        talk = self.be("speaking")
        talk.leave_alone(True)
        self.says("done")
        self.assertEqual(self.notices, [])
        self.doCleanups()
        self.setUp()
        talk = self.be("thinking")
        talk.happens("close")
        talk.leave_alone(True)
        talk.leave_alone(False)
        self.says("text", "Hecho.")
        self.says("done")
        self.assertEqual(self.notices, ["Hecho."])

    def test_goodbye(self):
        """It closes when its last words have been said, and nothing is kept; not if the turn failed, nor if they go on."""
        talk = self.be("thinking")
        talk.mind.desk.leaving = True
        self.says("text", "Hasta luego.")
        self.says("done")
        self.assertNotIn("leave", talk.clock.timers)
        self.quiet()
        self.assertFalse(talk.ears.listener.on)
        talk.happens("key")                    # one more thing
        self.due("leave")
        self.assertEqual((self.over, talk.state), ([], "listening"))
        talk.order("Adiós")
        self.assertFalse(talk.mind.desk.leaving)
        talk.mind.desk.leaving = True
        self.says("failed", "network")
        self.quiet()
        self.assertNotIn("leave", talk.clock.timers)
        talk.order("Adiós")
        talk.mind.desk.leaving = True
        self.says("text", "Hasta luego.")
        self.says("done")
        talk.happens("close")                  # closed while it says it: the same
        self.assertEqual(self.over, [True])

    def test_settings_changed(self):
        """The talk goes on with them: the model at once, the manner and the voice told with the next order."""
        self.patch(talks.settings, "save", lambda config: self.saved.append(dict(config)))
        self.saved = []
        talk = self.be("thinking")
        agent, desk = talk.mind.agent, talk.mind.desk
        talk.change(mode="deep")
        talk.change(mode="custom", custom={"model": "opus", "effort": "max"})
        self.assertEqual(agent.mode.call_count, 2)
        for other in ({"persona": "Breve"}, {"pay": "key"}, {"calendar": "w"}, {"continuous": False}):
            talk.change(**other)
            self.assertEqual({**self.saved[-1], **other}, self.saved[-1])
        self.assertEqual(agent.mode.call_count, 2)
        self.says("done")
        self.quiet()
        self.assertEqual((talk.mind.agent, talk.mind.desk, talk.fresh), (agent, desk, False))
        talk.order("Otra")
        self.assertIn("talk like this from now on, which wins over your manner: Breve", agent.send.call_args[0][0])
        talk.order("Otra")
        self.assertEqual(agent.send.call_args[0][0], "Otra")
        talk.change(persona="")
        talk.order("Otra")
        self.assertIn("go back to your own", agent.send.call_args[0][0])
        agent.stop.assert_not_called()

    def test_settings_changed_before_a_word(self):
        """With nothing said, who pays and Automatic's tool count at once: another Claude Code, and nothing is lost."""
        self.patch(talks.settings, "save", lambda _config: None)
        talk = self.be("listening")
        self.assertTrue(talk.fresh)
        for other, again in (({"mode": "deep"}, True), ({"mode": "quick"}, False), ({"mode": "automatic"}, True), ({"pay": "key"}, True),
                             ({"pay": "key"}, False), ({"persona": "Breve"}, False)):
            agent = talk.mind.agent
            talk.change(**other)
            self.assertEqual(talk.mind.agent is not agent, again, other)
            self.assertEqual(agent.stop.called, again)
            self.assertEqual("think_more" in talk.mind.desk.tools, talk.config["mode"] == "automatic")
        self.assertEqual(talk.state, "listening")

    def test_another_agent_after_automatic(self):
        """Automatic after a model of their own, and Claude Code ends: the new one is told of think_more, so it has it."""
        self.patch(talks.settings, "save", lambda _config: None)
        talk = self.be("listening")
        talk.change(mode="quick")
        talk.order("Hola")
        self.quiet()
        talk.change(mode="automatic")
        self.assertNotIn("think_more", talk.mind.desk.tools)        # the list of a process cannot change
        desk, talk.mind.agent.ready.return_value = talk.mind.desk, False
        talk.order("Otra")
        self.assertIs(talk.mind.desk, desk)
        self.assertIn("think_more", talk.mind.desk.tools)

    def test_what_is_left(self):
        """Known from a talk to the next, until it starts again; with a key, nothing."""
        self.patch(talks.settings, "save", lambda _config: None)
        talk, soon = self.be("listening"), time.time() + 600
        talk.mind.agent.account.limits.update(five_hour=(.3, soon), seven_day=(.5, time.time() - 1))
        talk.mind.agent.account.payer.return_value = "plan"
        self.assertEqual(talk.left(), {"five_hour": (.3, soon)})
        talk.change(mode="deep")
        talk.mind.agent.account.payer.return_value = ""
        self.assertEqual(talk.left(), {})
        talk.mind.agent.account.payer.return_value = "plan"
        self.assertEqual(talk.left(), {"five_hour": (.3, soon)})
        talk.mind.agent.account.limits["five_hour"] = (.4, soon)
        self.assertEqual(talk.left(), {"five_hour": (.4, soon)})
        talk.mind.agent.account.payer.return_value = "key"
        self.assertEqual(talk.left(), {})


class Called(Base):
    """With tools that the model calls, each on a thread of the desk. What it posts waits for the window's, as it does in GLib:
    this one, in `until` and in `join`."""

    def setUp(self):
        """A queue for what comes from the other threads."""
        super().setUp()
        self.posted, window = queue.SimpleQueue(), threading.current_thread()
        self.patch(loop.GLib, "idle_add", lambda func, *args: func(*args) if threading.current_thread() is window
                   else self.posted.put(lambda: func(*args)))

    def window(self):
        """What was posted until now."""
        while not self.posted.empty():
            self.posted.get()()

    def starts(self, name="wifi", level=ASK, say="¿Apago el Wi-Fi?", undo=None, **plan):
        """The model calls a tool, in a thread of the desk. What it was told comes in `told`, what was done in `did`."""
        def run(choice):
            """It is done."""
            self.did.append((name, choice))
            return Done(f"{name} done.", undo)
        self.talk.mind.desk.tools[name] = Tool(name, "", takes(), level, lambda _desk: Plan(run, say, **plan))
        self.did, self.told = getattr(self, "did", []), getattr(self, "told", [])
        desk = self.talk.mind.desk
        call = Thread(target=lambda: self.told.append(desk.answer(name, {}, threading.Event()).text), daemon=True)
        ends = call.join
        call.join = lambda _seconds=5: (self.until(lambda: not call.is_alive()), ends(), self.window())
        call.start()
        return call

    def until(self, what):
        """Waits for the desk's thread."""
        end = time.monotonic() + 5
        while self.window() or not what():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.002)


class TestCard(Called):
    """Its card: states.md, "Cards"."""

    def card(self, **plan):
        """A card in sight, with its question said whole; the call that waits for it."""
        if self.talk.state == "closed":
            self.be("thinking")
        call = self.starts(**plan)
        self.until(lambda: self.talk.state == "asking")
        self.quiet()
        return call

    def hear(self, words):
        """Somebody says this, and Handy writes it down."""
        self.heard_as = words
        self.assertTrue(self.talk.ears.listener.on)
        self.speaks()
        self.assertFalse(self.talk.ears.listener.on)
        self.threads.pop()()

    def test_by_voice(self):
        """Only a whole yes is one; with more words it is a no, and the next order, sent before the desk is answered."""
        for words, did, told in (("Sí.", [("wifi", "")], "wifi done."), ("No", [], desks.NO), ("Sí, pero mañana", [], desks.ELSE),
                                 ("¿Qué noche hace?", [], desks.ELSE)):
            with self.subTest(words=words):
                call = self.card()
                talk = self.talk
                talk.mind.agent.send.side_effect = lambda text: self.told.append(text) or True
                self.hear(words)
                call.join(5)
                self.assertEqual((self.did, self.told), (did, [words, told] if told == desks.ELSE else [told]))
                self.assertEqual((talk.state, talk.asking.card), ("thinking", None))
                self.assertEqual(talk.mind.desk.sentence, words if told == desks.ELSE else "Hola")
                talk.mind.agent.interrupt.assert_not_called()
            del self.did, self.told
            self.doCleanups()
            self.setUp()

    def test_noise(self):
        """A cough is nothing: it goes on waiting, and listening."""
        self.card()
        for words in ("", None, "Mm.", "..."):
            self.hear(words)
            self.assertEqual((self.talk.state, self.talk.ears.listener.on, self.told), ("asking", True, []))

    def test_the_question_is_the_code_s(self):
        """What the model still had to say is dropped, but the sentence that sounds; then the question, deaf until its end."""
        talk = self.be("speaking")             # "Son las dos." sounds, and "Y " is not whole
        self.says("text", "ahora otra cosa. Y ")
        self.starts()
        self.until(lambda: talk.asking.card)
        self.assertEqual((talk.voice.speaker.trimmed, talk.state, talk.ears.listener.on), (1, "speaking", False))
        self.quiet()
        self.assertEqual((talk.state, talk.voice.speaker.said[-1], self.shown[-1]), ("asking", "¿Apago el Wi-Fi?", ("said", "¿Apago el Wi-Fi?")))
        self.speaks()             # begun before the question ended
        self.assertEqual((self.threads, talk.ears.listener.on), ([], False))
        talk.happens("key")                    # it listens, but not before that end either
        self.assertEqual((talk.ears.listener.on, talk.voice.speaker.busy()), (False, True))
        self.quiet()
        self.assertEqual((talk.ears.listener.on, talk.ears.listener.after), (True, True))
        talk.choose("yes")
        self.until(lambda: self.told)
        self.says("text", "ya está. ")
        self.assertEqual(self.shown[-1], ("said", "Son las dos. Y ahora otra cosa. Y ya está."))

    def test_clicks(self):
        """Its buttons, Esc and closing; with a click halfway through something said, that is of nobody."""
        for does, told in ((lambda: self.talk.choose("yes"), "wifi done."), (lambda: self.talk.choose("no"), desks.NO),
                           (lambda: self.talk.happens("esc"), desks.NO), (lambda: self.talk.happens("close"), desks.NO)):
            call = self.card()
            talk = self.talk
            self.speaks()
            self.assertEqual(talk.told(), ("writing", "sub_asking"))
            does()
            call.join(5)
            self.threads.pop()()
            self.assertEqual((self.told, talk.mind.agent.send.call_count, talk.asking.card), ([told], 1, None))
            self.assertNotIn("card", talk.clock.timers)
            del self.did, self.told
            self.doCleanups()
            self.setUp()

    def test_a_click_is_needed(self):
        """Where a yes by voice is not enough it says so and goes on waiting; a no is."""
        call = self.card(voice_yes=False)
        talk = self.talk
        self.hear("Sí")
        self.assertEqual((talk.state, talk.told()[1], talk.voice.speaker.said[-1], self.did), ("asking", "click_yes. sub_esc", "click_yes", []))
        self.quiet()
        self.hear("No")
        call.join(5)
        self.assertEqual(self.told, [desks.NO])

    def test_the_key(self):
        """It sends what was said so far; with `continuous` off, it is what opens the microphone."""
        self.config["continuous"] = False
        self.card()
        talk = self.talk
        self.assertEqual((talk.ears.listener.on, talk.told()[1]), (False, "sub_paused"))
        talk.happens("key")
        self.assertEqual((talk.state, talk.ears.listener.on, talk.told()[1]), ("asking", True, "sub_asking"))
        talk.ears.listener.talking = True
        talk.happens("key")
        self.assertEqual((talk.ears.listener.did[-1], talk.ears.listener.on, talk.told()[0]), ("send", False, "writing"))
        talk.ears.on_end(False)                # it was nothing
        self.assertEqual((talk.state, talk.ears.listener.on, talk.listening), ("asking", True, False))

    def test_muted(self):
        """It says that it is muted in place of listening; heard again, it listens."""
        self.muted["SOURCE"] = True
        self.card()
        self.talk.sound.look()
        self.talk.happens("key")
        self.assertEqual((self.talk.state, self.talk.ears.listener.on, self.talk.told()), ("asking", False, ("asking", "sub_muted")))
        self.muted["SOURCE"] = False
        self.talk.sound.look()
        self.assertTrue(self.talk.ears.listener.on)

    def test_nobody(self):
        """120 s from when it is in sight."""
        call = self.card()
        self.due("card")
        call.join(5)
        self.assertEqual((self.told, self.did, self.talk.state), ([desks.NOBODY], [], "thinking"))

    def test_two_at_once(self):
        """One after the other: a no leaves the second, a new order is a no to both."""
        calls = [self.card(), self.starts("move", say="¿Muevo esto?")]
        talk = self.talk
        self.until(lambda: len(talk.mind.desk.turns.waiting) == 2)
        self.assertEqual(talk.asking.card.plan.say, "¿Apago el Wi-Fi?")
        self.hear("No")
        self.until(lambda: talk.state == "asking")
        self.assertEqual((talk.asking.card.plan.say, self.told), ("¿Muevo esto?", [desks.NO]))
        talk.choose("yes")
        for call in calls:
            call.join(5)
        self.assertEqual(self.did, [("move", "")])
        calls = [self.card(), self.starts("move", say="¿Muevo esto?")]
        self.until(lambda: len(talk.mind.desk.turns.waiting) == 2)
        self.hear("Déjalo todo y dime la hora")
        for call in calls:
            call.join(5)
        self.assertEqual((self.told[2:], len(self.did), talk.asking.card), ([desks.ELSE, desks.ELSE], 1, None))

    def test_locked(self):
        """Locked with a card up: nobody answered, deaf and mute, the next one too; back, the microphone waits for the key."""
        call = self.card()
        talk = self.talk
        talk.leave_alone(True)
        call.join(5)
        self.assertEqual((self.told, talk.state, talk.ears.listener.on), ([desks.NOBODY], "thinking", False))
        self.starts().join(5)
        self.assertEqual((self.told[1:], self.threads), ([desks.NOBODY], []))
        said = list(talk.voice.speaker.said)
        self.says("text", "No pude. ")
        self.says("done")
        self.assertEqual((talk.voice.speaker.said, talk.state, talk.ears.listener.on), (said, "paused", False))
        talk.leave_alone(False)
        self.assertEqual((talk.state, talk.ears.listener.on), ("paused", False))
        talk.happens("key")
        self.assertTrue(talk.ears.listener.on)

    def test_locked_at_rest(self):
        """What was being said is of nobody, and what is on its way too."""
        talk = self.be("talking")
        talk.leave_alone(True)
        self.assertEqual((talk.state, talk.ears.listener.on), ("paused", False))
        self.speaks()
        self.assertEqual(self.threads, [])

    def test_locked_microphone(self):
        """Locked, the microphone is closed and not only deaf, also if it is opened then; back, there is another one."""
        talk = self.be("listening")
        ear = talk.ears.listener
        talk.leave_alone(True)
        talk.leave_alone(True)
        self.assertEqual((ear.did, talk.ears.listener), (["start", "stop"], ear))
        talk.sound.look()                            # it is not taken for one that was unplugged
        self.assertIs(talk.ears.listener, ear)
        talk.leave_alone(False)
        self.assertEqual((talk.ears.listener is ear, talk.ears.listener.did, talk.ears.listener.on), (False, ["start"], False))
        talk.happens("key")
        self.assertTrue(talk.ears.listener.on)
        talk.happens("key")                    # what was being sent when it was locked is of nobody
        talk.ears.listener.talking = True
        talk.happens("key")
        self.assertEqual((talk.ears.listener.did[-1], talk.ears.at), ("send", "sent"))
        talk.leave_alone(True)
        self.assertEqual((talk.ears.at, talk.state), ("", "paused"))
        talk.happens("close")
        talk.happens("key")
        self.assertEqual((talk.ears.listener.did, talk.state), ([], "paused"))
        talk.leave_alone(False)
        self.assertEqual(talk.ears.listener.did, ["start"])

    def test_gate(self):
        """Closed, it is asked in Gate and not here; opened meanwhile, here and no longer in Gate."""
        talk = self.be("thinking")
        talk.happens("close")
        call = self.starts()
        self.until(lambda: self.threads)
        self.assertEqual((talk.state, talk.voice.speaker.said, self.sounds), ("closed", [], ["permission"]))
        talk.asking.gate.ask = lambda plan, gone: (plan.say, gone())[0] and "yes"
        self.threads.pop()()
        call.join(5)
        self.assertEqual(self.did, [("wifi", "")])
        call = self.starts()
        self.until(lambda: self.threads)
        ways = []

        def gate(_plan, gone):
            """It is on the screen when the person presses the key."""
            ways.append(gone())
            talk.happens("key")
            ways.append(gone())
            return ""
        talk.asking.gate.ask = gate
        self.threads.pop()()
        self.assertEqual((ways, talk.state, talk.voice.speaker.said), ([False, True], "asking", ["¿Apago el Wi-Fi?"]))
        talk.choose("no")
        call.join(5)
        self.assertEqual((self.told[1:], len(self.did)), ([desks.NO], 1))

    def test_left_with_its_turn(self):
        """The key while its last sentence sounds: the card does not come. One of a turn that was left, neither."""
        talk = self.be("speaking")
        self.starts()
        self.until(lambda: talk.asking.card)
        talk.happens("key")
        self.until(lambda: self.told)
        self.assertEqual((talk.state, talk.asking.card, self.told), ("listening", None, [desks.NO]))
        self.starts().join(5)
        self.assertEqual((self.told[1:], talk.state), ([desks.NOBODY], "listening"))

    def test_what_is_done_is_seen(self):
        """The desk tells what it is doing while it does it; a question that was answered is not its name."""
        talk, seen = self.be("thinking"), []
        for level, plan, title in ((DO, {"say": "Volumen: 45"}, "Volumen: 45"), (ASK, {"say": "¿Apago?"}, "doing"),
                                   (ASK, {"say": "¿Apago?", "what": "Wi-Fi: no"}, "Wi-Fi: no")):
            talk.mind.desk.tools["sound"] = Tool("sound", "", takes(), level, lambda _desk, plan=plan: Plan(
                lambda _choice: seen.append(talk.told()[0]) or Done("Done."), **plan))
            with mock.patch.object(talk.mind.desk, "ask", lambda _plan, _cancelled: "yes"):
                talk.mind.desk.answer("sound", {}, threading.Event())
            self.assertEqual((seen.pop(), talk.mind.desk.working, talk.state), (title, [], "thinking"))


class TestUndo(Called):
    """What was done, with its button."""

    def setUp(self):
        """What is shown of it."""
        super().setUp()
        self.seen = []
        self.talk.connect("did", lambda _talk, deed, came: self.seen.append((deed and deed.say, came)))

    def does(self, name, undo=None, **plan):
        """The model does something."""
        self.starts(name, DO, plan.pop("say", name), undo, **plan).join(5)

    def test_its_button(self):
        """It puts back that thing, once, and the model is told with the next order, with nobody's words."""
        talk, back = self.be("thinking"), []
        self.seen.clear()
        self.does("sound", lambda: back.append("sound"), say="Volumen: 45")
        self.does("music")                     # it has no undo: the card is still of the other
        self.assertEqual(self.seen, [("Volumen: 45", "")])
        talk.take_back()
        talk.take_back()                       # a second click
        self.assertEqual(len(self.threads), 1)
        self.threads.pop()()
        self.assertEqual((back, self.seen[-1], len(talk.mind.desk.deeds)), (["sound"], ("Volumen: 45", "undone"), 1))
        self.says("done")
        talk.order("¿Y ahora?")
        self.assertIn("with a button what you did with sound.)\n¿Y ahora?", talk.mind.agent.send.call_args.args[0])
        self.assertEqual((self.seen[-1], talk.mind.desk.sentence), ((None, ""), "¿Y ahora?"))
        talk.order("Otra")
        talk.mind.agent.send.assert_called_with("Otra")

    def test_said_meanwhile(self):
        """What is written down while the button is still putting something back waits for it, and then goes; closed too."""
        for closes in (False, True):
            talk = self.be("writing")
            undoing = self.works(DO, "undo")
            self.threads.pop()()
            self.assertEqual((talk.state, talk.mind.agent.send.called, talk.under_way()), ("doing", False, True))
            if closes:
                talk.happens("close")
            self.ends(undoing)
            talk.mind.agent.send.assert_called_once_with(self.heard_as)
            self.assertEqual((talk.state, talk.sentence, talk.kept), ("closed" if closes else "thinking", self.heard_as, ""))
            self.doCleanups()
            self.setUp()

    def test_without_a_word(self):
        """An answer with nothing in it is never silence: it says that it is done, or that there was no answer; closed, in a
        notice. After a goodbye there is nothing to add."""
        talk = self.be("thinking")
        self.does("sound")
        self.says("done")
        self.assertEqual((talk.voice.speaker.said, self.shown[-1], talk.state), (["it_is_done"], ("said", "it_is_done"), "speaking"))
        talk.order("Otra")                     # what was done before this one does not count
        self.says("text", "\n")
        self.says("done")
        self.assertEqual((talk.voice.speaker.said[1:], self.shown[-1]), (["no_answer"], ("said", "no_answer")))
        for does, told, rang in ((True, "it_is_done", "finished"), (False, "no_answer", "failed")):
            talk.happens("key")
            talk.order("Otra")
            talk.happens("close")
            if does:
                self.does("music")
            self.says("done")
            self.assertEqual((self.notices[-1], self.sounds[-1], talk.state), (told, rang, "closed"))
            talk.happens("key")
        talk.order("Adiós")
        said = len(talk.voice.speaker.said)
        talk.mind.desk.leaving = True
        self.says("done")
        self.assertEqual((len(talk.voice.speaker.said), talk.leaving), (said, True))

    def test_changed_since(self):
        """It is said, and it is still in the list; a fault of ours is said too."""
        for error, came in ((Refused("It changed."), "not_undone"), (OSError(), "undo_failed")):
            talk = self.be("thinking")
            self.does("sound", mock.Mock(side_effect=error))
            talk.take_back()
            with mock.patch.object(desks.traceback, "print_exc"):
                self.threads.pop()()
            self.assertEqual((self.seen[-1], len(talk.mind.desk.deeds), talk.shown.by_hand, talk.state), (("sound", came), 1, [], "thinking"))
            self.doCleanups()
            self.setUp()

    def test_by_voice_too(self):
        """Undone by voice in the same turn, its card goes; what was done in another turn has no card in this one."""
        talk = self.be("thinking")
        self.does("sound", lambda: "Back.")
        talk.mind.desk.undo()
        talk.mind.desk.changed()
        self.assertEqual(self.seen[-1], (None, ""))
        self.does("sound", lambda: "Back.")
        talk.order("Otra cosa")
        talk.mind.desk.changed()
        self.assertEqual((self.seen[-1], talk.shown.deed), ((None, ""), None))

    def test_nothing_to_undo(self):
        """The last thing has no undo: nothing is touched, not what was done before it either."""
        talk, back = self.be("thinking"), []
        self.does("sound", lambda: back.append("sound"))
        self.does("music")
        with self.assertRaises(Refused):
            talk.mind.desk.undo()
        self.assertEqual((back, len(talk.mind.desk.deeds)), ([], 2))


class TestWords(unittest.TestCase):
    """What is a yes and what is a no, in each language."""

    def test_spanish(self):
        """The whole sentence, without capitals nor signs."""
        texts = json.loads((ROOT / "files/i18n/es.json").read_text())["voice"]
        with mock.patch.object(settings, "TEXTS", texts):
            for said, what in (("Sí.", "yes"), ("¡Sí, sí!", "yes"), ("Sí, por favor.", "yes"), ("VALE", "yes"), ("No.", "no"), ("No, gracias", "no"),
                               ("Sí, pero mañana.", "else"), ("noche", "else"), ("Si no llueve", "else"), ("No, mejor el jueves", "else"),
                               ("", ""), ("...", ""), ("Mm.", ""), ("Eh, ah", ""), ("Euh…", ""), ("Ähm.", ""), ("Ehm…", "")):
                self.assertEqual(desks.meant(said), what, said)

    def test_every_language(self):
        """Both lists are there, and nothing is in the two nor is a noise."""
        for path in sorted((ROOT / "files/i18n").glob("*.json")):
            texts = json.loads(path.read_text())["voice"]
            yes, no = ({plain(one) for one in texts[name].split(",")} for name in ("yes_words", "no_words"))
            self.assertTrue(len(yes) > 5 and len(no) > 5 and "" not in yes | no, path.name)
            self.assertFalse(yes & no or (yes | no) & desks.NOISES, path.name)

    def test_two_languages(self):
        """Those of the desktop and those of the language they speak; of a third one, no. No yes of one is a no of another."""
        every = {path.stem: json.loads(path.read_text())["voice"] for path in (ROOT / "files/i18n").glob("*.json")}
        with mock.patch.object(settings, "TEXTS", every["es"]):
            for said, lang, what in (("Yes, please.", "en", "yes"), ("Sí", "en", "yes"), ("Never mind", "en", "no"), ("Yes", "es", "else"), ("Oui", "en", "else"),
                                     ("Yes, but tomorrow", "en", "else"), ("Sí", "", "yes"), ("Sí", "ca", "yes")):
                self.assertEqual(desks.meant(said, lang), what, (said, lang))
        lists = {(name, one): {plain(word) for word in texts[f"{one}_words"].split(",")} for name, texts in every.items() for one in ("yes", "no")}
        for (name, one), words in lists.items():
            for (other, two), theirs in lists.items():
                self.assertFalse(one != two and words & theirs, (name, other))


class TestLanguages(unittest.TestCase):
    """Which language something is in, and who says it."""

    SAID = {"es": ("¿Qué hora es?", "Pon el modo oscuro", "Recuérdame en veinte minutos que saque la ropa", "Claro, te lo apunto para mañana.", "Ya está en el calendario."),
            "en": ("What time is it?", "Turn the volume up to sixty", "Remind me in twenty minutes to take the clothes out", "It is half past two in Tokyo.", "How are you?"),
            "fr": ("Quelle heure est-il ?", "Il va pleuvoir demain dans l'après-midi.", "Mets le son à soixante et ouvre le navigateur"),
            "de": ("Wie spät ist es?", "Morgen wird es am Nachmittag regnen.", "Öffne bitte den Ordner mit den Bildern"),
            "it": ("Che ore sono?", "Domani piove nel pomeriggio, prendi l'ombrello con te.", "Apri la cartella dei documenti"),
            "pt": ("Que horas são?", "Amanhã vai chover durante a tarde.", "Abre a pasta dos documentos e diz o que tem")}

    def test_told(self):
        """Each sentence, whatever was spoken before."""
        for lang, sentences in self.SAID.items():
            for said in sentences:
                for before in (*self.SAID, "ca"):
                    self.assertEqual(languages.spoken(said, before), lang, (said, before))

    def test_in_doubt(self):
        """With a word, a name or a title of another language inside, the one before."""
        for said in ("", "Ok", "Spotify", "20:30", "No", "Vale", "Abre Firefox", "Pon The Final Countdown", "En inglés se dice \"good morning\".",
                     "Lo he escrito así: \"Hello, I am sorry, but I will not be able to go tomorrow.\""):
            self.assertEqual(languages.spoken(said, "es"), "es", said)
        for said in ("Ok", "No", "Sevilla", "Done.", "Open Documentos"):
            self.assertEqual(languages.spoken(said, "en"), "en", said)

    def test_voices(self):
        """The chosen one for the desktop's language and its own; for another, one of Kokoro's, of its gender if there is."""
        with mock.patch.object(settings, "LANG", "es"):
            for engine, voice, lang, who in (("kokoro", "em_santa", "es", ("kokoro", "em_santa")), ("piper", "davefx", "es", ("piper", "davefx")),
                                             ("piper", "davefx", "en", ("kokoro", "am_michael")), ("kokoro", "ef_dora", "en", ("kokoro", "af_heart")),
                                             ("kokoro", "em_santa", "fr", ("kokoro", "ff_siwis")), ("kokoro", "em_santa", "it", ("kokoro", "im_nicola")),
                                             ("kokoro", "ef_dora", "pt", ("kokoro", "pf_dora")), ("kokoro", "em_santa", "de", None)):
                self.assertEqual(settings.voice_in({"engine": engine, "voice": voice}, lang), who, (voice, lang))
        with mock.patch.object(settings, "LANG", "de"):           # with no voice of its own, English ones
            self.assertEqual(settings.voices_for("kokoro")[0][0], "af_heart")
            for lang in ("de", "en"):
                self.assertEqual(settings.voice_in({"engine": "piper", "voice": "joe"}, lang), ("piper", "joe"))
        for lang, kokoro, piper in (("fr", "ff_siwis", "joe"), ("it", "if_sara", "joe"), ("pt", "pf_dora", "joe"), ("es", "em_santa", "davefx")):
            with mock.patch.object(settings, "LANG", lang):
                self.assertEqual((settings.voices_for("kokoro")[0][0], settings.voices_for("piper")[0][0]), (kokoro, piper))


class TestCapsule(unittest.TestCase):
    """What its window does with each moment, without drawing it."""

    def test_the_button_to_stop(self):
        """There only where the key stops something, and the one to erase while there is what; gone, they do not leave the keyboard
        to the one beside them."""
        self.assertEqual(states.STOPS, ("writing", "thinking", "looking", "speaking"))
        for state in (*states.TABLE, ):
            if state in ("closed", "talking"):
                continue
            for has, words in ((True, False), (False, False), (False, True)):
                bar = mock.Mock()
                root = bar.get_root.return_value
                root.get_focus.return_value = bar.halt if has else bar.erase
                willow_capsule.Bar.on_state(bar, mock.Mock(told=lambda: ("", ""), mic_muted=False, can_erase=lambda words=words: words), state)
                bar.halt.set_visible.assert_called_once_with(state in states.STOPS)
                bar.erase.set_visible.assert_called_once_with(words)
                self.assertEqual(root.set_focus.called, has and state not in states.STOPS or not has and not words, state)

    def test_its_menu_goes_with_it(self):
        """If not, it would count as open for ever, and Willow would not close by itself again."""
        bar = mock.Mock()
        willow_capsule.Bar.on_state(bar, mock.Mock(), "closed")
        bar.menu.popdown.assert_called_once()

    def test_delete_while_typing(self):
        """At the end, where it would do nothing, it empties it; in the middle, or with something chosen, it is that of any text."""
        for at, chosen, key, empties in ((4, (), "Delete", True), (4, (), "KP_Delete", True), (2, (), "Delete", False),
                                         (4, (0, 4), "Delete", False), (4, (), "BackSpace", False)):
            typing = mock.Mock()
            typing.entry.get_text.return_value, typing.entry.get_position.return_value = "hola", at
            typing.entry.get_selection_bounds.return_value = chosen
            got = willow_capsule.Typing.on_delete(typing, None, getattr(willow_capsule.Gdk, f"KEY_{key}"), 0, 0)
            self.assertEqual((got, typing.entry.set_text.called), (empties, empties), (at, chosen, key))

    def test_keys_without_the_extension(self):
        """Esc closes, also while it is typed; Delete only erases, and only while there is something to erase."""
        for key, words, event in (("Escape", False, "esc"), ("Escape", True, "esc"), ("Delete", True, "erase"), ("Delete", False, None)):
            capsule = mock.Mock()
            capsule.talk.can_erase.return_value = words
            got = willow_capsule.Capsule.on_key(capsule, None, getattr(willow_capsule.Gdk, f"KEY_{key}"), 0, willow_capsule.Gdk.ModifierType(0))
            self.assertEqual((got, [call.args[0] for call in capsule.talk.happens.call_args_list]), (bool(event), [event] if event else []))

    def test_a_long_question(self):
        """Its end while it is being said, its beginning afterwards."""
        for words, at in (("said", 500), ("", 0)):
            place = mock.Mock(get_upper=lambda: 500)
            willow_capsule.Words.on_longer(mock.Mock(talk=mock.Mock(ears=mock.Mock(words=words))), place)
            place.set_value.assert_called_once_with(at)


class TestTurns(Base):
    """A turn of the talk: what is shown and said, and when the microphone is on."""

    def test_a_turn(self):
        """Said sentence by sentence, the microphone off until the last one ends."""
        talk = self.be("thinking")
        talk.mind.agent.send.assert_called_once_with("Hola")
        self.assertEqual((talk.mind.desk.sentence, self.shown), ("Hola", [("heard", "Hola"), ("said", "")]))
        self.says("text", "\n")                # the end of a block with nothing in it is not an answer
        self.assertEqual(len(self.shown), 2)
        for piece in ("Son las", " dos. Buen", " provecho"):
            self.says("text", piece)
        self.assertEqual((talk.voice.speaker.said, self.shown[-1]), (["Son las dos."], ("said", "Son las dos. Buen provecho")))
        self.says("done")
        self.assertEqual((talk.voice.speaker.said, talk.ears.listener.on), (["Son las dos.", "Buen provecho"], False))
        self.quiet()
        self.assertEqual((talk.state, talk.ears.listener.on), ("listening", True))

    def test_waits_for_the_key(self):
        """With the setting off, the microphone does not open by itself."""
        self.config["continuous"] = False
        talk = self.be("doing")
        talk.happens("key")                    # it is only told that it is not stopped
        self.ends(talk.mind.desk.working[0])
        self.says("done")
        self.quiet()
        self.assertEqual(talk.state, "paused")

    def test_why_it_does_not_answer(self):
        """Shown and said aloud, with the microphone off; also after half an answer. Then it listens again."""
        talk = self.be("thinking")
        self.says("failed", "spent", 7)
        self.assertEqual((self.shown[-1][1], talk.voice.speaker.said, talk.ears.listener.on), ("No: spent. 7.", ["No: spent.", "7."], False))
        self.quiet()
        self.assertTrue(talk.ears.listener.on)
        talk.order("Hola")
        self.says("text", "Pues mira")
        self.says("failed", "server")
        self.assertEqual((talk.voice.speaker.said[2:], self.shown[-1][1]), (["Pues mira", "No: server.", "0."], "Pues mira\nNo: server. 0."))

    def test_nobody_takes_it(self):
        """An agent that ended gives its place to another, with the same order; if that one cannot either, it is said."""
        talk = self.be("listening")
        talk.mind.agent.ready.return_value = False
        talk.order("Hola")
        self.assertEqual(len(self.agents), 2)
        talk.mind.agent.send.assert_called_once_with("Hola")
        talk.mind.agent.send.return_value = False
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
        old, talk.mind.agent = talk.mind.agent, mock.Mock()
        talk.mind.on_event((old, talk.mind.turn), claude.Event("failed", "failed"))
        self.assertEqual(talk.state, "thinking")

    def test_what_was_on_its_way(self):
        """The words and the end of the order before, that the window sees when there is another one, are not its answer."""
        talk, late = self.be("thinking"), []
        with mock.patch.object(loop, "post", lambda func, *args: late.append((func, args))):
            for event in (claude.Event("text", "Son las dos."), claude.Event("done")):
                self.tell(event)
        talk.order("¿Qué tiempo hace?")
        for func, args in late:
            func(*args)
        self.assertEqual((talk.state, str(talk.answer)), ("thinking", ""))
        self.says("text", "Hace sol.")
        self.says("done")
        self.assertEqual(str(talk.answer), "Hace sol.")

    def test_a_fault_of_its_own_meanwhile(self):
        """What it was answering is left there: if not, it would be the answer to the next order."""
        talk = self.be("thinking")
        agent, old = talk.mind.agent, (talk.mind.agent, talk.mind.turn)
        talk.fail("memory")
        agent.interrupt.assert_called_once()
        self.quiet()
        talk.order("¿Qué tiempo hace?")
        talk.mind.on_event(old, claude.Event("text", "Son las dos."))
        self.assertEqual((talk.state, str(talk.answer)), ("thinking", ""))

    def test_no_sound(self):
        """Sound off: only shown, and said so."""
        self.muted["SINK"] = True
        talk = self.be("thinking")
        self.says("failed", "network")
        self.assertEqual((talk.voice.speaker.said, talk.state, talk.told()[1]), ([], "listening", "sound_off. sub_esc"))
        self.muted["SINK"] = False
        talk.sound.look()
        self.assertEqual(talk.told()[1], "sub_listening")                 # it is not true any more

    def test_late_end_of_speech(self):
        """The end of a sentence noticed late does not open the microphone over the next one."""
        talk = self.be("speaking")
        self.says("done")
        talk.on_quiet()
        self.assertFalse(talk.ears.listener.on)

    def test_no_voice(self):
        """It writes, and says why once."""
        talk = self.be("thinking")
        talk.voice.speaker.failed = True
        self.says("text", "Hola.")
        self.says("done")
        self.quiet()
        self.assertEqual((talk.state, talk.told()[1]), ("listening", "no_voice. sub_esc"))
        talk.order("Otra")
        self.says("done")
        self.quiet()
        self.assertEqual(talk.told()[1], "sub_listening")

    def test_their_language(self):
        """The answer is said by a voice of its language, sentence by sentence; what is ours, by the one chosen. Their yes is understood."""
        talk = self.be("listening")
        talk.order("What time is it in Tokyo?")
        self.assertEqual(talk.mind.desk.language, "en")
        self.assertEqual(talk.mind.agent.send.call_args[0][0], "(Note from the app: the person speaks English now: answer in English.)\nWhat time is it in Tokyo?")
        self.says("text", "Half past two. It is already tomorrow there. ")
        self.assertEqual(talk.voice.speaker.by, [("kokoro", "af_heart", "en")] * 2)
        self.says("failed", "network")
        self.assertEqual(talk.voice.speaker.by[-1], ("kokoro", "ef_dora", "es"))
        talk.order("Ok")                       # it does not tell
        self.assertEqual((talk.mind.desk.language, talk.voice.tongue, talk.mind.agent.send.call_args[0][0]), ("en", "en", "Ok"))
        with mock.patch.object(self.talk.shown, "before", {1}), mock.patch.object(talks, "t", lambda _key: "Hecho."):
            self.says("done")                  # "it is done", which is ours
        self.assertEqual(talk.voice.speaker.by[-1], ("kokoro", "ef_dora", "es"))
        talk.order("¿Y cómo se dice eso en alemán?")
        self.says("text", "Se dice así. Das ist nicht mein Haus, es ist sehr alt. ")
        self.assertEqual((talk.voice.speaker.said[-1], talk.voice.speaker.by[-1], talk.voice.tongue), ("Se dice así.", ("kokoro", "ef_dora", "es"), "de"))
        self.says("done")
        talk.new_talk()
        self.assertEqual(talk.mind.desk.language, "es")

    def test_voice_sample(self):
        """The settings' sample of a voice is not heard by the microphone either, and is not for now in an answer."""
        talk = self.be("listening")
        self.assertEqual(talk.try_voice(), "")
        self.assertFalse(talk.ears.listener.on)
        self.quiet()
        self.assertTrue(talk.ears.listener.on)
        talk.order("Hola")
        talk.try_voice()
        self.assertEqual(talk.voice.speaker.said, ["sample"])
        talk.voice.speaker.away = True         # from the internet still: it says why nothing is heard
        self.assertEqual(talk.try_voice(), "no_voice")

    def test_stopped_while_it_is_sent(self):
        """The key twice in a moment: what the microphone had not given yet is thrown away, and does not go as another order."""
        talk = self.be("talking")
        talk.happens("key")
        self.assertEqual((talk.state, talk.ears.listener.did[-1]), ("writing", "send"))
        talk.happens("key")
        self.assertEqual((talk.state, talk.ears.listener.did[-1], talk.ears.listener.on), ("listening", "drop", True))
        talk.order("Hola")                     # at any other moment there is nothing to throw away
        talk.happens("key")
        self.assertEqual(talk.ears.listener.did.count("drop"), 1)

    def test_what_time_it_is(self):
        """The time goes with an order when a minute has passed since it was last told: a talk lasts, closed and opened."""
        talk = self.be("listening")
        talk.order("Hola")
        talk.mind.agent.send.assert_called_with("Hola")
        self.clock += 100
        talk.order("¿Qué hora es?")
        self.assertRegex(talk.mind.agent.send.call_args.args[0], r"^\(Note from the app: it is \w+ \d\d \w+, \d\d:\d\d\.\)\n¿Qué hora es\?$")
        self.assertEqual(talk.mind.desk.sentence, "¿Qué hora es?")
        talk.order("Otra")
        talk.mind.agent.send.assert_called_with("Otra")

    def test_another_voice(self):
        """A voice of the other gender is told once."""
        talk = self.be("listening")
        talk.config["voice"] = "em_santa"
        talk.order("Uno")
        self.assertIn("masculine", talk.mind.agent.send.call_args.args[0])
        talk.order("Dos")
        talk.mind.agent.send.assert_called_with("Dos")


class TestMenu(Base):
    """What its menu changes (D17)."""

    def test_aloud(self):
        """Off: it goes quiet at once, its answers are only written, and it listens after them as always; kept for the next talks."""
        saved = []
        self.patch(talks.settings, "save", lambda config: saved.append(config["aloud"]))
        self.talk.happens("key")
        self.talk.order("Hola")
        self.says("text", "Buenas. ")
        self.assertTrue(self.talk.voice.speaker.busy())
        self.talk.speak_aloud(False)
        self.assertFalse(self.talk.voice.speaker.busy())
        self.says("text", "Dime. ")
        self.says("done")
        self.assertEqual((self.talk.voice.speaker.said, self.talk.state), (["Buenas."], "listening"))
        self.talk.speak_aloud(False)
        self.talk.speak_aloud(True)
        self.talk.order("Hola")
        self.says("text", "Buenas tardes. ")
        self.assertEqual(self.talk.voice.speaker.said, ["Buenas.", "Buenas tardes."])
        self.assertEqual(saved, [False, True])

    def test_open_windows(self):
        """From the menu to the settings: while one of them is open it does not close by itself."""
        for name, on, held in (("menu", True, True), ("window", True, True), ("menu", False, True), ("menu", False, True), ("window", False, False),
                               ("window", False, False), ("menu", True, True), ("menu", True, True), ("menu", False, False)):
            self.talk.hold(name, on)
            self.assertEqual(bool(self.talk.held), held, (name, on))

    def test_examples(self):
        """Each one has its text and its kind; a click says it, as if it had been said."""
        names = [name for _kind, _icon, some in willow_menu.EXAMPLES for name in some]
        self.assertEqual(len(names), len(set(names)))
        for language in ("en", "es", "fr", "de", "it", "pt"):
            words = talks.settings.texts("voice", language)
            self.assertEqual({key for key in words if key.startswith("example_")}, {f"example_{name}" for name in names})
            self.assertLessEqual({f"examples_{kind}" for kind, _icon, _some in willow_menu.EXAMPLES}, words.keys())

    def test_memory_file(self):
        """Opened for the person, and made empty the first time."""
        with tempfile.TemporaryDirectory() as folder:
            place, opened = Path(folder) / "kinobu" / "willow-memory.md", []
            self.patch(memory, "PLACE", place)
            self.patch(memory, "launch", opened.append)
            talk = self.be("listening")
            willow_menu.open_memory(talk)
            self.assertEqual(talk.state, "closed")     # out of its way
            talk.happens("key")
            place.write_text("- algo\n")
            willow_menu.open_memory(talk)
            self.assertEqual((opened, place.read_text()), ([place.resolve().as_uri()] * 2, "- algo\n"))
            talk.happens("key")
            self.patch(memory, "launch", mock.Mock(side_effect=Refused("x")))
            willow_menu.open_memory(talk)          # nothing opens: it says so, and is there
            self.assertEqual((self.shown[-1], talk.state), (("said", "No: memory. 0."), "speaking"))
            self.quiet()
            self.assertEqual(talk.state, "listening")


class Other:
    """A window of Willow's that the test closes."""

    def __init__(self):
        """Open."""
        self.told = []

    def connect(self, signal, func):
        """Told when it closes, in order."""
        assert signal == "closed"
        self.told.append(func)

    def close(self):
        """Each one is told."""
        for func in tuple(self.told):
            func(self)


class TestBegins(unittest.TestCase):
    """The process, the first time that its key is pressed."""

    def test_half_made(self):
        """What cannot be made ends it: it would stay with its name, and its key would do nothing any more. Later, the talk goes on."""
        for talk, ends in ((None, True), (mock.Mock(), False)):
            app = mock.Mock(talk=talk)
            app.pressed.side_effect = OSError(28, "full")
            with self.assertRaises(OSError):       # GTK writes it down, and run.py tells it
                willow.Willow.do_activate(app)
            self.assertEqual(app.quit.called, ends)


class TestAside(Base):
    """Its settings and its examples, in the capsule's place (specs/capsule/spec.md, AC17 to AC19)."""

    def app(self):
        """The process, without GTK."""
        app = mock.Mock(talk=self.talk, other=None)
        app.back = lambda other: willow.Willow.back(app, other)
        return app

    def opened(self, moment):
        """In that moment, one of them is opened."""
        self.be(moment)
        app, other = self.app(), Other()
        willow.Willow.aside(app, lambda _talk: other)
        self.assertEqual((self.talk.state, self.talk.ears.listener, app.other), ("closed", None, other))
        return app, other

    def test_however_long(self):
        """Six minutes there, and the same talk when it is closed; its five minutes begin only when it is let go."""
        app, other = self.opened("listening")
        talk, desk = self.talk, self.talk.mind.desk
        self.assertNotIn("end", talk.clock.timers)
        self.clock += 360
        talk.refresh()
        self.assertNotIn("end", talk.clock.timers)
        other.close()
        self.assertEqual((talk.state, talk.ears.listener.on, talk.mind.desk is desk, app.other, talk.held), ("listening", True, True, None, set()))
        self.assertEqual(self.over, [])
        app.seen.assert_called_once()
        talk.happens("close")
        self.assertIn("end", talk.clock.timers)

    def test_the_key(self):
        """It closes that window, which brings the capsule, once."""
        app, _other = self.opened("paused")
        willow.Willow.pressed(app)
        self.assertEqual((self.talk.state, app.other), ("listening", None))
        app.capsule.come.assert_not_called()   # it is not there yet: the state brings it

    def test_under_way(self):
        """What was under way ends by itself, and is told; the talk waits all the same."""
        _app, other = self.opened("thinking")
        self.talk.mind.agent.interrupt.assert_not_called()
        self.says("text", "Hecho. ")
        self.says("done")
        self.assertEqual(self.notices, ["Hecho."])
        self.assertNotIn("end", self.talk.clock.timers)
        other.close()
        self.assertEqual(self.talk.state, "listening")

    def test_a_question(self):
        """One that was up is a no."""
        self.be("asking")
        card = self.talk.asking.card
        willow.Willow.aside(self.app(), lambda _talk: Other())
        self.assertTrue(card.over())
        self.assertIsNone(self.talk.asking.card)
        self.assertEqual(self.talk.state, "closed")

    def test_esc_over_both(self):
        """A question up while something else is being changed: Esc is a no to one, and lets the other end, which is told."""
        self.be("asking")
        card, work = self.talk.asking.card, self.works(DO, "sound")
        self.talk.happens("esc")
        self.assertEqual((self.talk.state, card.over()), ("closed", True))
        self.talk.mind.agent.interrupt.assert_not_called()
        self.ends(work)
        self.says("text", "El sonido está bajo. ")
        self.says("done")
        self.assertEqual(self.notices, ["El sonido está bajo."])

    def test_after_goodbye(self):
        """Opened before it had gone: somebody is there."""
        self.be("listening")
        self.talk.leaving = True
        self.talk.refresh()
        self.assertIn("leave", self.talk.clock.timers)
        other = Other()
        willow.Willow.aside(self.app(), lambda _talk: other)
        self.talk.leave()                      # the end of its goodbye
        self.assertEqual(self.over, [])
        other.close()
        self.assertEqual(self.talk.state, "listening")

    def test_menu_open_when_it_closes(self):
        """The menu goes a moment after the capsule: its five minutes begin then."""
        talk = self.be("listening")
        talk.hold("menu", True)
        talk.happens("close")
        self.assertNotIn("end", talk.clock.timers)
        talk.hold("menu", False)
        self.assertIn("end", talk.clock.timers)

    def test_voice_heard(self):
        """The sample of a voice sounds with the capsule closed, and is cut when it is back: Willow would hear it."""
        _app, other = self.opened("listening")
        self.talk.try_voice()
        self.assertEqual(self.talk.voice.speaker.said, ["sample"])
        self.assertTrue(self.talk.voice.speaker.busy())
        other.close()
        self.assertEqual((self.talk.voice.speaker.busy(), self.talk.state), (False, "listening"))

    def test_an_example(self):
        """A click closes them, and it is said when the capsule is back: also over what cannot be left halfway, after it."""
        for moment in ("listening", "doing"):
            with self.subTest(moment=moment):
                self.be(moment)
                app, other = self.app(), Other()
                other.add, other.present = mock.Mock(), mock.Mock()
                with mock.patch.object(willow_menu, "Adw") as adw, mock.patch.object(willow_menu, "Gtk"):
                    adw.PreferencesDialog.return_value = other
                    willow.Willow.aside(app, willow_menu.show_examples)
                    signal, say = adw.ActionRow.return_value.connect.call_args_list[0][0]
                    self.assertEqual(signal, "activated")
                    say(mock.Mock(**{"get_title.return_value": "¿Qué tengo esta semana?"}))
                self.assertTrue(self.talk.open_now)
                if moment == "doing":
                    self.assertEqual((self.talk.state, self.talk.kept), ("doing", "¿Qué tengo esta semana?"))
                    self.ends(self.talk.mind.desk.working[0])
                self.assertEqual((self.talk.sentence, self.talk.state), ("¿Qué tengo esta semana?", "thinking"))
            self.doCleanups()
            self.setUp()


class TestLimits(Base):
    """A program that does not answer does not stop the window."""

    def test_mute(self):
        """The microphone's button, with the system's sound hung."""
        talk, begun = self.be("listening"), time.monotonic()
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict("os.environ", PATH=f"{folder}:/usr/bin:/bin"), \
                mock.patch.object(sound, "WPCTL", 0.1):
            (Path(folder) / "wpctl").write_text("#!/bin/sh\nexec sleep 3\n")
            (Path(folder) / "wpctl").chmod(0o755)
            talk.mute(True)
        self.assertLess(time.monotonic() - begun, 2)


class TestTrim(unittest.TestCase):
    """The real speaker, with a worker and a player of the test."""

    def test_broken_sound(self):
        """A sound that is not whole is left out, and the next one is said."""
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(speak.Speaker, "request", lambda _self, asked: {"out": Path(asked["out"]).write_bytes(b"RIFF") and asked["out"]}), \
                mock.patch.object(speak.GLib, "idle_add", lambda func, *args: func(*args)):
            idle = threading.Semaphore(0)
            speaker = speak.Speaker(folder, mock.Mock(), idle.release)
            for _ in range(2):
                speaker.say("Uno.", "kokoro", "ef_dora")
                self.assertTrue(idle.acquire(timeout=5))
                self.assertFalse(speaker.busy())

    def test_loaded_all_the_same(self):
        """A voice that is being loaded is not a sentence: going quiet does not throw it away (Willow does as soon as it opens)."""
        busy, asked = threading.Event(), queue.Queue()
        with mock.patch.object(speak.Speaker, "request", lambda _self, what: asked.put(what) or busy.wait(5) and {"warm": "kokoro"}):
            speaker = speak.Speaker("/x", mock.Mock(), mock.Mock())
            speaker.say("Uno.", "kokoro", "ef_dora")
            asked.get(timeout=5)               # its thread has something in hand, and the voice waits behind
            speaker.warm("kokoro", "ef_dora")
            speaker.stop()
            busy.set()
            self.assertEqual(asked.get(timeout=5), {"warm": "kokoro", "voice": "ef_dora"})

    def test_trim(self):
        """The sentence that sounds ends and is counted; the next ones are not said, and what comes after that is."""
        played, ends = [], threading.Semaphore(0)

        def player(args):
            """It sounds until the test says."""
            played.append(args[1])
            return mock.Mock(wait=ends.acquire)

        def until(what):
            """Waits for its threads."""
            end = time.monotonic() + 5
            while not what():
                self.assertLess(time.monotonic(), end)
                time.sleep(0.002)
        idle = []
        with mock.patch.object(speak.Speaker, "request", lambda _self, asked: {"out": asked["out"]}), \
                mock.patch.object(speak.subprocess, "Popen", player), mock.patch.object(speak, "envelope", lambda _path: ([], 0)), \
                mock.patch.object(speak.GLib, "idle_add", lambda func, *args: func(*args)):
            speaker = speak.Speaker("/x", lambda _env: None, lambda: idle.append(True))
            speaker.trim()                     # with nothing to say
            self.assertFalse(speaker.busy())
            for text in ("Uno.", "Dos.", "Tres."):
                speaker.say(text, "kokoro", "ef_dora")
            until(lambda: played)
            speaker.trim()
            self.assertEqual((speaker.busy(), idle), (True, []))
            ends.release()
            until(lambda: idle)
            self.assertFalse(speaker.busy())
            speaker.say("¿Lo hago?", "kokoro", "ef_dora")
            until(lambda: len(played) == 2)
            self.assertEqual(played, ["/x/say-1.wav", "/x/say-4.wav"])
            speaker.stop()
            ends.release()
            self.assertFalse(speaker.busy())


class TestPresence(unittest.TestCase):
    """Locked and asleep, as GNOME and the system say it."""

    def test_both(self):
        """It is told once, and not back until neither is true."""
        told = []
        bus, system = self.locked(False), mock.Mock()
        with mock.patch.object(shell.Gio, "bus_get_sync", return_value=system):
            presence = shell.Presence(bus, told.append)
        lock, sleep = (one.signal_subscribe.call_args.args[6] for one in (bus, system))
        for told_by, on in ((sleep, True), (lock, True), (sleep, False), (lock, True), (lock, False), (lock, False)):
            told_by(None, "", "", "", "", shell.GLib.Variant("(b)", (on,)))
        self.assertEqual(told, [True, False])
        presence.close()
        system.signal_unsubscribe.assert_called_once()
        with mock.patch.object(shell.Gio, "bus_get_sync", side_effect=shell.GLib.Error("none")):
            shell.Presence(bus, told.append).close()

    def locked(self, so):
        """GNOME, that is asked whether the screen is locked."""
        bus = mock.Mock()
        bus.call_sync.return_value = shell.GLib.Variant("(b)", (so,))
        return bus

    def test_since_before(self):
        """Opened with the screen locked, by a key that something pressed or by a program: it is as if it was locked now. One that
        does not say it, or late, is not."""
        with mock.patch.object(shell.Gio, "bus_get_sync", side_effect=shell.GLib.Error("none")):
            told, bus = [], self.locked(True)
            shell.Presence(bus, told.append)
            self.assertEqual(told, [True])
            bus.signal_subscribe.call_args.args[6](None, "", "", "", "", shell.GLib.Variant("(b)", (False,)))
            self.assertEqual(told, [True, False])
            told, bus = [], mock.Mock()
            bus.call_sync.side_effect = shell.GLib.Error("late")
            shell.Presence(bus, told.append)
            self.assertEqual(told, [])


class TestDoor(unittest.TestCase):
    """What is asked of GNOME is asked of GNOME."""

    def test_who(self):
        """The name of the extension is free while the screen is locked, and another program could take it: what is asked goes to
        GNOME Shell itself, and only its signals are heard."""
        bus = mock.Mock()
        bus.call_sync.return_value = shell.GLib.Variant("()", ())
        with mock.patch.object(shell.Gio, "bus_watch_name_on_connection"):
            door = shell.Door(bus, mock.Mock(), mock.Mock())
        self.assertEqual([call.args[:2] for call in bus.signal_subscribe.call_args_list], [("org.gnome.Shell", "os.kinobu.Shell")] * 2)
        with self.assertRaises(shell.NoDoor):
            door.copy("Hola")                  # nobody has the name
        door.came()
        door.copy("Hola")
        door.esc(True)
        self.assertEqual([bus.call_sync.call_args.args[0], bus.call.call_args.args[0]], ["org.gnome.Shell"] * 2)


if __name__ == "__main__":
    unittest.main()
