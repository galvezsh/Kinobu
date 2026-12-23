"""The whole talk under thousands of things in whatever order: what has to be true always, is."""

import random
import threading

from kinobu.willow import states
from kinobu.willow.desk import Card, Deed
from kinobu.willow.tools import ASK, DO, LOOK, Plan
from tests.unit.test_willow_talk import Base

SAID = ("¿Qué hora es?", "What time is it?", "sí", "no", "", None, "Mañana no")
ANSWERS = ("Son las dos. ", "Y ", " ", "¿Algo más?", "It is two o'clock. ")
CHANGES = ({"voice": "em_alex"}, {"continuous": False}, {"continuous": True}, {"mode": "deep"}, {"mode": "automatic"}, {"pay": "key"}, {"pay": "plan"},
           {"persona": "Breve"})


class TestAnyOrder(Base):
    """The person, the microphone, Handy, Claude Code, its tools, the system and the time, each when it wants."""

    def one(self, pick, step):
        """Something that may happen now. Its name."""
        talk, listener, card = self.talk, self.talk.ears.listener, self.talk.asking.card
        things = {                             # one with spaces after its name is as likely as each of its twins
            **{event: lambda event=event: talk.happens(event.strip()) for event in ("key", "key ", "key  ", "esc", "erase", "close")},
            "undone": talk.take_back, "goodbye": lambda: setattr(talk.mind.desk, "leaving", True),
            "locked": lambda: talk.leave_alone(pick.random() < 0.4), "aloud": lambda: talk.speak_aloud(pick.random() < 0.7),
            "changed": lambda: talk.change(**pick.choice(CHANGES)), "let go": lambda: talk.hold(pick.choice(("menu", "window")), False),
            "sample": talk.try_voice, "answers": lambda: self.says("text", pick.choice(ANSWERS)), "answers ": lambda: self.says("text", pick.choice(ANSWERS)),
            "answered": lambda: self.says("done"), "failed": lambda: self.says("failed", "spent"), "quiet": self.quiet, "quiet ": self.quiet,
            "did": lambda: (talk.mind.desk.deeds.append(Deed("sound", str(step), pick.choice((str, None)))), talk.mind.desk.changed())}
        if listener:
            things |= {
                "piece": lambda: talk.ears.on_piece(f"{step}.wav"), "piece ": lambda: talk.ears.on_piece(f"{step}.wav"),
                "ended": lambda: talk.ears.on_end(True), "noise": lambda: talk.ears.on_end(False), "speaks": lambda: setattr(listener, "talking", pick.random() < 0.6),
                "time": lambda: (setattr(self, "clock", self.clock + pick.choice((1, 61, 400))), talk.sound.look()),
                "muted": lambda: (self.muted.update({pick.choice(("SOURCE", "SINK")): pick.random() < 0.5}), talk.sound.look()),
                "unplugged": lambda: (self.muted.update(SOURCE=pick.choice((None, False))), talk.sound.look()),
                "lost": lambda: (setattr(listener, "lost", True), talk.sound.look())}
        if talk.open_now:
            things |= {"typed": lambda: talk.order("Hola"), "typing": talk.typing, "held": lambda: talk.hold(pick.choice(("menu", "window")), True)}
        if talk.mind.answering:
            things |= {"looks": lambda: self.works(LOOK), "does": lambda: self.works(DO, "sound")}
        if self.threads:
            things |= dict.fromkeys(("written", "written ", "written  "), lambda: (setattr(self, "heard_as", pick.choice(SAID)),
                                                                                self.threads.pop(pick.randrange(len(self.threads)))()))
        if talk.mind.desk.working:
            things["worked"] = lambda: self.ends(pick.choice(talk.mind.desk.working))
        if card:
            things |= {"yes": lambda: talk.choose("yes"), "no": lambda: talk.choose("no"), "cancelled": lambda: (card.cancelled.set(), talk.asking.goes(card)),
                       "locked ": lambda: talk.leave_alone(True)}
        else:
            things |= dict.fromkeys(("asks", "asks "), lambda: (
                self.cards.append(Card(Plan(None, "¿Lo hago?", voice_yes=pick.random() < 0.6, level=ASK), threading.Event())), talk.comes(self.cards[-1])))
        if talk.clock.timers:
            things["due"] = lambda: self.due(pick.choice(sorted(talk.clock.timers)))
        name = pick.choice(sorted(things))
        things[name]()
        return name.strip()

    def holds(self):
        """What is true whatever has happened."""
        talk, ears = self.talk, self.talk.ears
        self.assertEqual(talk.state, states.moment(talk.going_on()))
        self.assertEqual(ears.listener.on if ears.listener else False, talk.hears())
        self.assertEqual(ears.listener is not None and talk.sound.watch is not None and "look" in talk.clock.timers, talk.open_now)
        if ears.at == "written" or ears.text and talk.can_erase():
            self.assertIsNotNone(ears.sentence)
        if talk.state == "closed":
            self.assertEqual("end" in talk.clock.timers, not (talk.held or talk.under_way()))      # nothing keeps it for ever, nor cuts it short
        if talk.away:
            self.assertFalse(talk.hears() or talk.asking.here)
        if talk.state in states.REST:
            self.assertFalse(talk.under_way() or talk.voice.busy())
        self.assertLessEqual({card for card in self.cards if not card.over()}, {talk.asking.card})     # nobody waits for one that is not there

    def test_any_order(self):
        """Sixty talks of 300 things each, which go through every moment. At the end, nothing is left."""
        moments = set()
        for seed in range(60):
            pick, happened, self.cards = random.Random(seed), [], []
            with self.subTest(seed=seed):
                self.talk.happens("key")       # what makes it begin
                for step in range(300):
                    happened.append(self.one(pick, step))
                    moments.add(self.talk.state)
                    if self.over:
                        break
                    try:
                        self.holds()
                    except AssertionError as why:
                        raise AssertionError(f"after {happened[-8:]}, {self.talk.going_on()}: {why}") from None
                self.talk.end()
                self.assertEqual((self.over, self.talk.clock.timers, self.talk.ears.listener, self.talk.sound.watch), ([True], {}, None, None))
                self.assertTrue(all(agent.stop.called for agent in self.agents) and self.talk.voice.speaker.closed)
                self.assertTrue(all(card.over() for card in self.cards))
            self.doCleanups()
            self.setUp()
        self.assertEqual(moments, set(states.TABLE) - {"talking"})
