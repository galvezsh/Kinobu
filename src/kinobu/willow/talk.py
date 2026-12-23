"""Willow's talk, whoever draws it: the one that decides. What happens comes here, from the person and from each part; the table (states.py)
says what is done, and the parts do it: the ears, the voice, the question, Claude Code, what can be undone. No part knows another, nor this."""

import shutil
import tempfile
from collections.abc import Callable

from gi.repository import GObject

from kinobu import unseen
from kinobu.willow import claude, loop, settings, states
from kinobu.willow.asking import Asking
from kinobu.willow.desk import Card, meant
from kinobu.willow.done import Shown
from kinobu.willow.ears import MISSES, Ears
from kinobu.willow.loop import Clock
from kinobu.willow.mind import LOOKING, Mind
from kinobu.willow.server import folder, mine
from kinobu.willow.settings import t
from kinobu.willow.sound import Sound
from kinobu.willow.voice import Answer, Voice

KEEP = 300                                     # seconds that a closed talk waits to be opened again
GOODBYE = 0.8                                  # seconds between its last word and its window going


def with_esc(note: str) -> str:
    """Something of its own to say, and that Esc closes, as every line does."""
    return f"{note}{'' if note[-1] in '.…?!' else '.'} {t('sub_esc')}"


class Conversation(GObject.Object):
    """`state` is the moment that it is in, always worked out from what is really going on. All of it runs in the window's thread."""

    __gsignals__ = {
        "heard": (GObject.SignalFlags.RUN_FIRST, None, (str,)),    # what the person said
        "said": (GObject.SignalFlags.RUN_FIRST, None, (str,)),     # the answer so far, whole
        "card": (GObject.SignalFlags.RUN_FIRST, None, (object,)),  # the Plan of its question that is in sight, or None
        "did": (GObject.SignalFlags.RUN_FIRST, None, (object, str)),   # the Deed that can be undone, or None; its undo's text
        "state": (GObject.SignalFlags.RUN_FIRST, None, (str,)),    # another moment, or another line for the same one
        "over": (GObject.SignalFlags.RUN_FIRST, None, ()),         # nothing is left of it: the process can end
    }

    def __init__(self, tell: Callable[[str, str], object]):
        """Closed, with nothing said. `tell`: what happens when it is not in sight, "finished" or "failed" with its
        words, or "permission" without them, for Gate has them."""
        super().__init__()
        self.tell = tell
        self.config = settings.load()
        self.state, self.line = "closed", ("", "")       # the moment: only `see` writes it from here on
        self.open_now, self.since = False, None   # its window; since when it is closed with nothing under way
        self.listening = False                 # it listens as soon as nothing is under way
        self.away = False                      # locked, or asleep: it neither hears nor speaks
        self.leaving = False                   # it has said goodbye
        self.unseen = False                    # out of sight before its answer, or something was done since: to be told
        self.held: set[str] = set()            # what is open of its own, "menu" or "window": it does not close by itself, nor end
        self.fresh = True                      # nothing said in this talk yet
        self.sentence = ""                     # the one that was answered last
        self.kept = ""                         # said while something was being undone: it goes when that ends
        self.erased = False                    # with Delete, and nothing said since
        self.unheard = False                   # it has said that it understood nothing
        self.typed = False                     # there is something in its entry, not sent yet
        self.answer, self.note = Answer(), ""  # to `sentence`; and something of its own to say under its line, at rest
        self.mic_muted = False
        self.last = loop.now()                 # when somebody was there
        self.clock = Clock()
        self.sound = Sound(self.looked)
        self.asking = Asking(self.clock, self.comes, self.goes)
        self.folder = tempfile.mkdtemp(prefix=mine(), dir=folder())
        self.ears = Ears(self.folder, self.hears, self.touched, self.on_words, self.on_utterance, self.on_heard)
        self.voice = Voice(self.folder, self.config, self.on_quiet)
        self.shown = Shown(lambda deed, came: self.emit("did", deed, came), self.refresh)
        self.mind = Mind(self.config, self.asking.ask, self.refresh, self.on_event)

    # ---- the moment it is in -----------------------------------------------------------------
    def going_on(self) -> states.Now:
        """What each part says of itself."""
        return states.Now(
            seen="closed" if not self.open_now else "away" if self.away else "open",
            words=self.ears.words, mic="muted" if self.mic_muted else "none" if self.ears.deaf else "on" if self.listening else "off",
            card=self.asking.here, speaks=self.voice.busy(), does=self.mind.does())

    def see(self) -> None:
        """The moment that it is: the only place where it is written."""
        self.state = states.moment(self.going_on())

    def told(self) -> tuple[str, str]:
        """What is said of this moment: a line, and a smaller one under it, which always says that Esc closes."""
        title, work = t(self.state), self.mind.work(changes=self.state == "doing")
        if self.erased and self.hears():
            return title, t("sub_erased")
        if self.can_erase():
            return title, t("sub_talking")
        if self.state == "asking":
            if self.ears.at:
                return t("writing"), t("sub_asking")
            if self.mic_muted:
                return title, t("sub_muted")
            return title, with_esc(self.asking.note) if self.asking.note else t("sub_asking" if self.asking.ear else "sub_paused")
        if work and self.state == "doing":
            title = work.say or title
        elif work and self.state == "looking":
            title = t(LOOKING.get(work.name, "looking"))
        if self.note and self.state in ("listening", "paused"):
            return title, with_esc(self.note)
        if self.ears.deaf and self.state == "paused":
            return title, with_esc(t("type"))
        return title, t("sub_first" if self.fresh and self.state == "listening" else f"sub_{self.state}")

    def in_sight(self) -> bool:
        """True while somebody can see it: its window is there, and the screen is not locked."""
        return self.open_now and not self.away

    def refresh(self) -> None:
        """Looks again at what is going on, and whoever draws it is told if it changed."""
        if not self.folder:                    # it ended
            return
        if not self.in_sight() and (work := self.mind.work()) and work.name != "goodbye":
            self.unseen = True                 # what it was saying is not its answer yet
        if self.asking.waits:
            self.put_up()
        self.shown.look(tuple(self.mind.desk.deeds))
        if self.kept and not self.asking.card and not self.mind.work(changes=True):
            text, self.kept = self.kept, ""
            self.order(text)                   # which looks again
            return
        self.see()
        if self.state in states.REST:
            if self.leaving and "leave" not in self.clock.timers:
                self.clock.later("leave", GOODBYE, self.leave)
        self.ears.listen(self.hears(), after=self.state == "asking")
        if not (self.ears.at or self.hears()):
            self.unsaid()
        line = (self.state, *self.told()) if self.open_now else ("closed",)
        if line != self.line:
            self.line = line
            self.emit("state", self.state)
        if not self.open_now and self.since is None and not self.held and not self.under_way():
            self.rest()

    def under_way(self) -> bool:
        """True while something has to end."""
        return bool(self.ears.at or self.kept or self.mind.answering or self.asking.card or self.mind.work(changes=True))

    def can_erase(self) -> bool:
        """Whether there are words of the person in sight, being said."""
        return bool(self.ears.text) and self.hears()

    def hears(self) -> bool:
        """True while somebody can speak to it: at rest, or to answer its card once the question has been said whole."""
        if self.state == "asking":
            return self.asking.ear and not (self.ears.at or self.mic_muted or self.ears.deaf or self.voice.busy())
        return self.state == "listening"

    def level(self) -> float:
        """How loud it is now: the person, or Willow."""
        if self.hears():
            return self.ears.level()
        return self.voice.level() if self.state in ("speaking", "asking") else 0.0

    # ---- the key, Esc, Delete, closing (states.TABLE) ----------------------------------------
    def happens(self, event: str) -> None:
        """"key", "esc", "erase" or "close", in the moment it is in."""
        self.touched()
        self.see()
        if event == "erase" and not self.can_erase():
            return
        if event == "key":                     # they still need something
            self.leaving = False
        talking = self.state == "listening" and self.ears.talking
        step = states.next("talking" if talking else self.state, event, self.mic_muted)
        if step.then in states.REST:
            self.listening = step.then != "paused"
        if step.do:
            getattr(self, step.do)()
        if step.do == "open" and not claude.program() and not self.under_way():
            self.fail("no_agent", answers=False)
        elif event == "key" and step.then == "listening":
            self.try_to_hear()
        self.refresh()

    def open(self) -> None:
        """Its window comes: the same talk, if it was closed a moment ago. What was under way goes on, in sight."""
        self.clock.cancel("end")
        self.voice.stop()                              # the sample of a voice, from the settings
        if self.since is not None and loop.now() - self.since > KEEP:
            self.new_talk()
        self.open_now, self.since, self.unseen, self.erased, self.note = True, None, False, False, ""
        self.ears.open(not self.away)
        self.asking.bring()                    # it was in Gate
        self.ears.misses = MISSES                      # with none when it opens, it is said at once
        self.sound.look()
        self.sound.open()
        self.clock.later("look", 0.5, self.sound.tick, again=True)

    def try_to_hear(self) -> None:
        """It would listen now. If there is no way, it says why, with nothing under way; what is typed still counts."""
        if self.ears.deaf and not self.under_way():
            self.listening = False
            self.fail(self.ears.deaf, answers=False)

    def close(self) -> None:
        """Its window goes, with the sound and the microphone. What was under way ends by itself (D29)."""
        self.unseen = self.untold()
        if self.state == "asking":
            self.asking.settle("no")
        self.open_now = False
        self.clock.cancel("look")
        self.sound.close()
        if self.ears.at == "sent":             # it was half said
            self.unseen = False
        self.ears.close()
        self.voice.stop()

    def untold(self) -> bool:
        """Whether its end has to be told, going out of sight now: not what was already being heard."""
        return self.under_way() and self.state != "speaking"

    def send(self) -> None:
        """What was said so far goes, with no silence after it."""
        self.ears.send()

    def give_up(self) -> None:
        """Esc: what it was thinking, looking up or saying is left there, and nobody is told. Its window goes."""
        if self.mind.work(changes=True):       # with a question of another thing up: this one is finished, and told
            self.close()
            return
        self.kept = ""
        self.stop()
        self.close()
        self.unseen = False

    def drop(self) -> None:
        """What was being said goes nowhere, and it listens again."""
        self.ears.drop()
        self.unsaid()
        self.erased = True

    def unsaid(self) -> None:
        """What was said so far is of nobody, and what it had in sight comes back."""
        if self.ears.forget():
            self.emit("heard", self.sentence)
            if self.state != "asking":
                self.emit("said", str(self.answer))

    def stop(self) -> None:
        """Quiet, and the turn under way ends here."""
        self.asking.settle("no")               # one that waited for its last word
        self.voice.stop()
        if self.ears.at == "sent":             # the microphone has not given it yet
            self.ears.drop()
        self.ears.at = ""
        self.unsaid()
        self.mind.interrupt()

    def leave_alone(self, away: bool) -> None:
        """Locked or asleep: deaf and mute at once, and what waited for a yes is not done. Back, the microphone waits
        for the key. What is under way ends, and is told as if it was closed."""
        if self.open_now and away != self.away:
            self.unseen = away and self.untold()
        changed, self.away, self.listening, self.asking.ear = away != self.away, away, False, False
        if self.open_now and changed:
            self.ears.shut()
            if not away:
                self.ears.open(True)
        if away:
            self.voice.stop()
            self.asking.settle("nobody")
        self.refresh()

    def rest(self) -> None:
        """Closed and with nothing under way: it waits a while to be opened again."""
        self.since = loop.now()
        if self.leaving:
            self.end()
        else:
            self.clock.later("end", KEEP, self.end)

    def leave(self) -> None:
        """After its goodbye: nothing is kept."""
        if self.leaving:
            self.close()
            self.end()

    def end(self) -> None:
        """Nothing is left of it."""
        if not self.folder:
            return
        folder, self.folder, self.open_now = self.folder, "", False
        self.see()
        self.clock.close()
        self.ears.forget()                     # and who was writing it down
        self.ears.close()
        self.sound.close()
        self.asking.close()
        self.mind.close()
        self.voice.close()
        shutil.rmtree(folder, ignore_errors=True)   # only its own
        self.emit("over")

    # ---- time --------------------------------------------------------------------------------
    def touched(self) -> None:
        """Somebody is there."""
        self.last = loop.now()

    def writes(self, text: str) -> None:
        """What there is in its entry: until it is sent or taken away, neither the microphone nor the time takes its place."""
        self.typed = bool(text.strip())
        self.touched()

    def looked(self, mic: bool | None, sound_muted: bool) -> None:
        """What the system has muted or has not got, and whether nobody is there any more."""
        self.voice.muted = sound_muted
        if not sound_muted and self.note == t("sound_off"):    # it is not true any more
            self.note = ""
            self.refresh()
        deaf, lost = self.ears.deaf, self.ears.look(mic, not self.away)
        if lost and not self.ears.at:          # if not, it is whole and Handy has it
            self.unsaid()
        if self.ears.deaf != deaf and self.state == "listening":
            self.try_to_hear()
        if self.ears.deaf != deaf or lost:
            self.refresh()
        mic = bool(mic)
        if mic != self.mic_muted:
            self.mic_muted = mic
            self.touched()
            if self.state == "muted" and not self.typed:       # it can be heard again: that is what it was for
                self.listening = True
                self.try_to_hear()
            self.refresh()
        if self.state not in states.REST or self.held or self.ears.talking or self.typed:
            self.touched()
        elif loop.now() - self.last > float(self.config["idle_close"]):
            self.happens("close")

    def mute(self, off: bool) -> None:
        """The button mutes the system's microphone, so that nothing hears."""
        self.sound.mute(off)

    # ---- what is said ------------------------------------------------------------------------
    def on_words(self, text: str) -> None:
        """What they have said so far is seen. A card's question stays."""
        self.erased = False
        self.emit("heard", text)
        if self.state != "asking":
            self.emit("said", "")
        self.refresh()

    def on_utterance(self) -> None:
        """The sentence has ended, or there is nothing in what the microphone was told to send."""
        if self.state != "asking":
            self.listening = True              # if it had no words
        self.touched()
        self.ears.write(exact=self.state == "asking")          # to a card, "yes" and "but tomorrow" must not be heard apart
        self.refresh()

    def on_heard(self, text: str | None, why: str = "handy") -> None:
        """It is written down whole: "" without words, None if it could not be, and why."""
        if self.state == "asking":
            self.unsaid()
            if text is None:
                self.asking.note = t(f"fail_{why}")
            self.on_answer(text or "")
        elif text:
            self.ears.forget()
            if not self.order(text):
                self.kept = text
                self.refresh()
        else:
            self.unsaid()
            if text is None:
                self.fail(why, answers=False)
            elif self.open_now and not self.unheard:
                self.unheard, self.note = True, t("not_heard")
                self.aloud(self.note)
            else:
                self.unseen = False
            self.refresh()

    def order(self, text: str) -> bool:
        """What the person said or typed goes to Claude Code. False while something cannot be left halfway."""
        if not (text := unseen.without(text)).strip() or self.asking.card or self.mind.work(changes=True):     # pasted, it may have more than they saw
            return False
        self.stop()
        self.mind.wake()
        self.begin(text)
        self.mind.answering = self.mind.send(text, self.shown.told())
        if not self.mind.answering:
            self.fail("failed" if claude.program() else "no_agent")
        self.refresh()
        return True

    def begin(self, text: str) -> None:
        """A new order is the one that is answered from now on."""
        self.touched()
        self.listening = bool(self.config["continuous"])
        self.sentence, self.unheard = text, False
        self.answer, self.note = Answer(), ""
        self.leaving = self.fresh = self.erased = False
        self.voice.tongue = self.mind.begin(text)
        self.emit("heard", text)
        self.emit("said", "")
        self.shown.begin(self.mind.desk.deeds)

    def typing(self) -> bool:
        """The person begins to type: it does not listen meanwhile. False while something is under way."""
        if self.state not in states.REST:
            return False
        self.touched()
        self.listening = self.leaving = False
        self.refresh()
        return True

    # ---- what is answered --------------------------------------------------------------------
    def new_talk(self) -> None:
        """Nothing said, nothing read and nothing to undo."""
        self.note, self.fresh, self.answer, self.sentence = "", True, Answer(), ""
        self.emit("heard", "")
        self.emit("said", "")
        self.shown.clear()
        self.mind.renew()

    # ---- its card (states.md, "Cards") ---------------------------------------------------------
    def comes(self, card: Card) -> None:
        """A question. What the model still had to say is dropped, but the sentence that sounds: then it is put up."""
        if not self.folder or not self.mind.answering:   # of a turn that was left
            card.give("nobody")
        if not card.over():
            self.asking.take(card)
            self.voice.trim()
            self.refresh()

    def put_up(self) -> None:
        """In Willow's window, if it is there and it has gone quiet; if not, in Gate."""
        if self.away:
            self.asking.settle("nobody")
        elif not self.open_now:
            self.tell("permission", "")
            self.asking.elsewhere()
        elif not self.voice.busy():
            plan = self.asking.show(listens=self.listening)
            self.answer.skip()
            self.emit("said", plan.say)
            self.emit("card", plan)
            self.aloud(plan.say)

    def goes(self, card: Card) -> None:
        """It was answered, or nobody waits for it any more."""
        if card.place == "here":
            self.ears.at = ""
            self.unsaid()                      # what was being said to it is of nobody
            self.voice.stop()
            self.emit("card", None)
            self.emit("said", str(self.answer))
        self.refresh()

    def choose(self, answer: str) -> None:
        """One of its buttons."""
        self.touched()
        self.asking.settle(answer)

    def answer_card(self) -> None:
        """The key: what was said so far goes, or it listens, once the question has been said."""
        if self.hears() and self.ears.talking:
            self.send()
        elif self.ears.deaf:
            self.asking.note = t(f"fail_{self.ears.deaf}")
        else:
            self.asking.ear = True

    def on_answer(self, text: str) -> None:
        """Something said to the card. Anything but a whole yes or no is a no to it, and the next order."""
        answer = meant(text, self.mind.desk.language)
        if text:
            self.asking.note = ""
        if answer == "yes" and not self.asking.card.plan.voice_yes:
            self.asking.note = t("click_yes")
            self.aloud(self.asking.note)
        elif answer != "else":
            if answer:
                self.asking.settle(answer)
        elif self.mind.send(text, self.shown.told()):   # before the tool ends: it is taken in the same turn
            self.begin(text)
            self.asking.settle("else")
        else:
            self.asking.settle("no")
            if not self.order(text):
                self.kept = text
        self.refresh()

    # ---- what was done -------------------------------------------------------------------------
    def take_back(self) -> None:
        """The button of what was done."""
        if self.shown.take_back(self.mind.desk):
            self.touched()

    def on_event(self, event: claude.Event) -> None:
        """What Claude Code says of the order that is being answered."""
        if event.kind == "text":
            if self.answer.add(event.text):
                if self.state != "asking":
                    self.emit("said", str(self.answer))
                self.speak_ready(final=False)
        elif event.kind == "done":
            self.on_done()
        elif event.kind == "failed":
            self.on_done(claude.sentence(event.text, event.until))
        self.refresh()

    def on_done(self, why: str = "") -> None:
        """The end of the answer; `why`: it could not be, and what is said in its place."""
        self.asking.settle("nobody")           # nobody does it any more
        self.mind.answering = False
        self.touched()
        if not (why or self.answer.text or self.mind.desk.leaving):       # it ended without a word: never in silence
            if self.shown.more(self.mind.desk.deeds):
                self.answer, self.voice.tongue = Answer(t("it_is_done")), settings.LANG
                self.emit("said", str(self.answer))
            else:
                why = t("no_answer")
        self.speak_ready(final=True)
        if why:
            self.answer = Answer(f"{self.answer}\n{why}".strip())
            self.emit("said", str(self.answer))
            self.say(why, settings.LANG)
        self.leaving = self.mind.desk.leaving and not why
        if self.leaving:
            self.listening = False
        if self.voice.muted and self.answer.text:
            self.note = t("sound_off")
        elif self.voice.missing():
            self.note = t("no_voice")
        if not self.in_sight() and self.unseen and self.answer.text:
            self.tell("failed" if why else "finished", str(self.answer))
        self.unseen = False

    def fail(self, reason: str, answers: bool = True) -> None:
        """Something that keeps it from answering, as an answer of its own: shown, and said aloud. `answers`: to an
        order; if not, the last one is not in sight above it."""
        self.mind.interrupt()                  # what it was answering would pass for the answer to the next one
        if not answers:
            self.sentence = ""
            self.emit("heard", "")
        self.answer = Answer()
        self.on_done(claude.sentence(reason))

    def speak_ready(self, final: bool) -> None:
        """Says the sentences that are whole; at the end, what is left too."""
        for sentence in self.answer.ready(final):
            self.say(sentence)

    def say(self, sentence: str, lang: str = "") -> None:
        """One more sentence of the answer aloud, in its own language; not with a card, which has its own words."""
        lang = self.voice.follow(sentence, lang)
        if not self.asking.card:
            self.aloud(sentence, lang)

    def aloud(self, text: str, lang: str = "") -> None:
        """Aloud, if there is somebody. `lang`: the desktop's, unless it is told."""
        if self.in_sight():
            self.voice.say(text, lang)

    def on_quiet(self) -> None:
        """Nothing is left to say; more may have come since."""
        self.touched()
        if self.voice.missing():
            self.note = t("no_voice")
        self.refresh()

    def speak_aloud(self, on: bool) -> None:
        """Whether its answers are heard, or only written. Turned off while it speaks, it goes quiet."""
        if on == self.config["aloud"]:
            return
        self.config["aloud"] = on
        settings.keep(self.config, self.tell)
        if not on:
            self.voice.stop()
        self.refresh()

    # ---- settings ----------------------------------------------------------------------------
    def try_voice(self) -> str:
        """The sample of the voice chosen, also closed: its settings are open. While an answer is being written, not now. Why it is
        not heard, if its voices are still on their way."""
        if self.state in (*states.REST, "closed") or self.state == "speaking" and not self.mind.answering:
            self.voice.sample()
            self.refresh()
        return t("no_voice") if self.voice.speaker.away else ""

    def hold(self, name: str, on: bool) -> None:
        """Its "menu", or a "window" of its own (the settings, the examples), is open, or no longer: meanwhile it does not close by
        itself, and Esc is theirs. Closed, its five minutes begin when the last one goes."""
        (self.held.add if on else self.held.discard)(name)
        if on:
            self.leaving = False               # somebody is there, also after a goodbye
        self.emit("state", self.state)
        self.refresh()

    def change(self, **chosen: object) -> None:
        """The person changed a setting: it is kept, and the talk goes on with it. Who pays, and Automatic after a model of
        their own, need another Claude Code: at once if nothing has been said yet, or else from the next talk on."""
        before = dict(self.config)
        self.config.update(chosen)
        settings.keep(self.config, self.tell)
        another = any((before[name] == value) != (self.config[name] == value) for name, value in (("pay", "key"), ("mode", "automatic")))
        if another and self.fresh and not self.under_way():
            self.new_talk()
            self.refresh()
        elif "mode" in chosen or "custom" in chosen:
            self.mind.agent.mode(self.config)

    def left(self) -> dict[str, tuple[float, int]]:
        """What has gone of each part of the plan, and until when (Mind.left)."""
        return self.mind.left()
