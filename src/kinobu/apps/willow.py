# Willow, the voice assistant of Kinobu. It listens (PipeWire + Handy), answers with a headless Claude Code (Haiku at
# low effort by default, or more from its settings) whose only tools are Willow's own (kinobu/willow/: the desk asks
# before what cannot be undone or goes out) and speaks the answer sentence by sentence (tts_worker.py: Kokoro or Piper).
# The talk is here, apart from its window (willow_capsule.py), which only draws it. Closed, what was under way ends by
# itself and is told in a notice; the talk is forgotten five minutes later, and with it this process.
# The microphone follows the system's mute (Super+Alt+K); with the sound muted it answers in text.
# Settings (engine, voice, listening mode, power, an optional manner) live in ~/.config/kinobu/voice.json.
# kinobu-launch voice opens it (Super+Shift+Space).
# What has no window (settings, prompt, Claude Code, hearing, speaking, the tools) is in kinobu/willow/.
import argparse
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402

from kinobu.apps import willow_settings  # noqa: E402
from kinobu.apps.willow_capsule import Capsule  # noqa: E402
from kinobu.apps.willow_cards import WAIT, Gate  # noqa: E402
from kinobu.willow import claude, computer, projects, settings, settings_tools, shell, states, tools, web  # noqa: E402
from kinobu.willow.claude import Talk  # noqa: E402
from kinobu.willow.desk import Card, Deed, Desk, Work, meant  # noqa: E402
from kinobu.willow.hear import Listener, muted, remove, transcribe  # noqa: E402
from kinobu.willow.prompt import gender_note  # noqa: E402
from kinobu.willow.server import Calls  # noqa: E402
from kinobu.willow.settings import ENGINES, t  # noqa: E402
from kinobu.willow.speak import Speaker, prepare, unspoken  # noqa: E402
from kinobu.willow.tools import DO, Plan  # noqa: E402

APP_ID = "os.kinobu.Voice"
KEEP = 300                                     # seconds that a closed talk waits to be opened again
GOODBYE = 0.8                                  # seconds between its last word and its window going
SENTENCE = re.compile(r"(.+?[.!?…:;])(\s+|$)", re.S)
# All that Willow can do, and what its window says while it looks
TOOLS = (*settings_tools.TOOLS, *computer.TOOLS, *projects.TOOLS, *web.TOOLS, *tools.TOOLS)
LOOKING = {"web_ask": "using_web", "computer": "using_computer", "screen": "looking", "guide": "looking",
           "key_find": "looking"}


def now() -> float:
    """Seconds, those that the computer slept too."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


class Conversation(GObject.Object):
    """The talk: who is heard, what is answered and what can be undone, whoever draws it.

    `state` is the moment it is in (willow/states.py), always worked out from what is really going on. All of it
    runs in the window's thread but `ask`, which the desk calls from its own."""

    __gsignals__ = {
        "heard": (GObject.SignalFlags.RUN_FIRST, None, (str,)),    # what the person said
        "said": (GObject.SignalFlags.RUN_FIRST, None, (str,)),     # the answer so far, whole
        "card": (GObject.SignalFlags.RUN_FIRST, None, (object,)),  # the Plan of its question that is in sight, or None
        "did": (GObject.SignalFlags.RUN_FIRST, None, (object, str)),   # the Deed that can be undone, or None; its undo's text
        "state": (GObject.SignalFlags.RUN_FIRST, None, (str,)),    # another moment, or another line for the same one
        "over": (GObject.SignalFlags.RUN_FIRST, None, ()),         # nothing is left of it: the process can end
    }

    def __init__(self, tell: Callable[[str], object]):
        """Closed, with nothing said. `tell`: the notice for what ends when nobody is looking."""
        super().__init__()
        self.tell = tell
        self.config = settings.load()
        self.state, self.line = "closed", ("", "")
        self.open_now, self.since = False, None   # its window; since when it is closed with nothing under way
        self.listening = False                 # it listens as soon as nothing is under way
        self.awaiting = False                  # what was said so far was sent, and is on its way from the microphone
        self.writing = False                   # Handy writes down what was said
        self.answering = False                 # Claude Code has an order
        self.asked: Card | None = None         # its card, in sight or about to be
        self.card_ear = False                  # its answer is listened to as soon as the question has been said
        self.card_note = ""
        self.deed: Deed | None = None          # the last thing done in this turn that has an undo
        self.undone = ""                       # what came of its button
        self.seen: set[Deed] = set()           # those that were already shown, or are of another turn
        self.by_hand: list[str] = []           # the tools whose things were undone with the button since the last order
        self.away = False                      # locked, or asleep: it neither hears nor speaks
        self.hushed = False                    # the rest of this answer is not said
        self.leaving = False                   # it has said goodbye
        self.unseen = False                    # closed before its answer, or something was done since: to be told
        self.stale = False                     # its settings changed: another talk as soon as this turn ends
        self.held = False                      # it does not close by itself (the settings are open)
        self.fresh = True                      # nothing said in this talk yet
        self.turn = 0                          # another one each time that what is under way is left
        self.answer, self.spoken, self.note = "", 0, ""
        self.mic_muted, self.sound_muted = False, False
        self.env, self.env_start, self.last = [], 0.0, now()
        self.timers: dict[str, int] = {}
        self.ear: Listener | None = None
        self.folder = tempfile.mkdtemp(prefix="kinobu-voice-")
        self.gate = Gate()
        self.speaker = Speaker(self.folder, self.on_play, self.on_quiet)
        self.speaker.warm(self.config["engine"], self.config["voice"])
        self.new_talk()

    # ---- the moment it is in -----------------------------------------------------------------
    def moment(self) -> str:
        """The row of the table, from what is going on now."""
        if not self.open_now:
            return "closed"
        if self.asked and self.asked.place == "here":
            return "asking"
        if self.work(changes=True):
            return "doing"
        if self.writing:
            return "writing"
        if self.speaker.busy():
            return "speaking"
        if self.answering:
            work = self.work()
            return "looking" if work and work.name in LOOKING else "thinking"
        if self.away:
            return "paused"
        if self.mic_muted:
            return "muted"
        return "listening" if self.listening else "paused"

    def work(self, changes: bool = False) -> Work | None:
        """What a tool is doing now; `changes`: only one that changes something, which is not stopped halfway.
        One that only looks and was left behind does not count."""
        for work in tuple(self.desk.working):
            if work.level >= DO or not changes and not work.cancelled.is_set():
                return work
        return None

    def told(self) -> tuple[str, str]:
        """What is said of this moment: a line, and a smaller one under it."""
        title, work = t(self.state), self.work(changes=self.state == "doing")
        if self.state == "asking":
            if self.writing:
                return t("writing"), t("sub_asking")
            if self.mic_muted:
                return title, t("sub_muted")
            return title, self.card_note or t("sub_asking" if self.card_ear else "sub_paused")
        if work and self.state == "doing":
            title = work.say or title
        elif work and self.state == "looking":
            title = t(LOOKING.get(work.name, "looking"))
        if self.note and self.state in ("listening", "paused"):
            return title, self.note
        return title, t("sub_first" if self.fresh and self.state == "listening" else f"sub_{self.state}")

    def refresh(self) -> None:
        """Looks again at what is going on, and whoever draws it is told if it changed."""
        if not self.folder:                    # it ended
            return
        if not self.open_now and self.work(changes=True):
            self.unseen = True
        if self.asked and not self.asked.place:
            self.put_up()
        self.look_done()
        self.state = self.moment()
        if self.state in states.REST:
            if self.stale:
                self.new_talk()
            if self.leaving and "leave" not in self.timers:
                self.later("leave", GOODBYE, self.leave)
        if self.ear:
            self.ear.listen(self.hears(), after=self.state == "asking")
        line = (self.state, *self.told()) if self.open_now else ("closed",)
        if line != self.line:
            self.line = line
            self.emit("state", self.state)
        if not self.open_now and self.since is None and not self.under_way():
            self.rest()

    def under_way(self) -> bool:
        """True while something has to end."""
        return bool(self.writing or self.answering or self.asked or self.work(changes=True))

    def hears(self) -> bool:
        """True while somebody can speak to it: at rest, or to answer its card once the question has been said whole."""
        if self.state == "asking":
            return self.card_ear and not (self.writing or self.mic_muted or self.speaker.busy())
        return self.state == "listening"

    def level(self) -> float:
        """How loud it is now: the person, or Willow."""
        if self.hears():
            return self.ear.level
        if self.state in ("speaking", "asking") and self.env:
            i = int((time.monotonic() - self.env_start) / 0.02)
            return self.env[i] if i < len(self.env) else 0.0
        return 0.0

    # ---- the key, Esc, closing (states.TABLE) ------------------------------------------------
    def happens(self, event: str) -> None:
        """"key", "esc" or "close", in the moment it is in."""
        self.touched()
        self.state = self.moment()
        if event == "key":                     # they still need something
            self.leaving = False
        talking = self.state == "listening" and self.ear.talking
        step = states.next("talking" if talking else self.state, event, self.mic_muted)
        if step.then in states.REST:
            self.listening = step.then != "paused"
        if step.do:
            getattr(self, step.do)()
        self.refresh()

    def open(self) -> None:
        """Its window comes: the same talk, if it was closed a moment ago. What was under way goes on, in sight."""
        self.cancel("end")
        if self.since is not None and now() - self.since > KEEP:
            self.new_talk()
        self.open_now, self.since, self.unseen, self.hushed, self.note = True, None, False, False, ""
        self.ear = Listener(self.on_utterance, self.folder)
        self.ear.start()
        if self.asked:                         # it was in Gate
            self.asked.place = ""
        self.look()
        self.later("look", 0.5, self.look, again=True)
        if not claude.program() and not self.under_way():
            self.fail("no_agent")

    def close(self) -> None:
        """Its window goes, with the sound and the microphone. What was under way ends by itself (D29)."""
        self.unseen = self.under_way() and self.state != "speaking"
        if self.state == "asking":
            self.settle("no")
        self.open_now = False
        self.cancel("look")
        self.ear.stop()
        self.ear = None
        if self.awaiting:                      # it was half said
            self.awaiting = self.writing = self.unseen = False
        self.quiet()

    def send(self) -> None:
        """What was said so far goes, with no silence after it."""
        self.writing = self.awaiting = True
        self.ear.send()

    def drop(self) -> None:
        """What was being said goes nowhere."""
        self.ear.drop()

    def stop(self) -> None:
        """Quiet, and the turn under way ends here."""
        self.settle("no")                      # one that waited for its last word
        self.turn += 1
        self.quiet()
        self.writing = self.awaiting = False
        if self.answering:
            self.answering = False
            self.agent.interrupt()

    def hush(self) -> None:
        """Quiet, the rest of the answer too. It goes on being written, if it was."""
        self.hushed = True
        self.quiet()

    def quiet(self) -> None:
        """What was left to say is not said."""
        self.speaker.stop()
        self.env = []

    def leave_alone(self, away: bool) -> None:
        """Locked or asleep: deaf and mute at once, and what waited for a yes is not done. Back, the microphone waits
        for the key."""
        self.away, self.listening, self.card_ear = away, False, False
        if away:
            self.quiet()
            self.settle("nobody")
        self.refresh()

    def rest(self) -> None:
        """Closed and with nothing under way: it waits a while to be opened again."""
        self.since = now()
        if self.leaving:
            self.end()
        else:
            self.later("end", KEEP, self.end)

    def leave(self) -> None:
        """After its goodbye: nothing is kept."""
        if self.leaving:
            self.close()
            self.end()

    def end(self) -> None:
        """Nothing is left of it."""
        if not self.folder:
            return
        folder, self.folder, self.open_now, self.state = self.folder, "", False, "closed"
        for name in tuple(self.timers):
            self.cancel(name)
        if self.ear:
            self.ear.stop()
            self.ear = None
        self.agent.stop()
        if self.asked:
            self.asked.give("nobody")
        self.gate.close()
        self.calls.close()
        self.speaker.close()
        shutil.rmtree(folder, ignore_errors=True)   # only its own
        self.emit("over")

    # ---- time --------------------------------------------------------------------------------
    def touched(self) -> None:
        """Somebody is there."""
        self.last = now()

    def later(self, name: str, seconds: float, func: Callable[[], object], again: bool = False) -> None:
        """Calls it then, once or each time."""
        def due() -> bool:
            """The timer's own end."""
            if not again:
                self.timers.pop(name, None)
            func()
            return again and name in self.timers
        self.cancel(name)
        self.timers[name] = GLib.timeout_add(int(seconds * 1000), due)

    def cancel(self, name: str) -> None:
        """That call does not come."""
        if timer := self.timers.pop(name, None):
            GLib.source_remove(timer)

    def look(self) -> None:
        """What the system has muted, and whether nobody is there any more."""
        mic, self.sound_muted = muted("@DEFAULT_AUDIO_SOURCE@"), muted("@DEFAULT_AUDIO_SINK@")
        if mic != self.mic_muted:
            self.mic_muted = mic
            self.touched()
            if self.state == "muted":          # it can be heard again: that is what it was for
                self.listening = True
            self.refresh()
        if self.state not in states.REST or self.held or self.ear.talking:
            self.touched()
        elif now() - self.last > float(self.config["idle_close"]):
            self.happens("close")

    def mute(self, off: bool) -> None:
        """The button mutes the system's microphone, so that nothing hears."""
        subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "1" if off else "0"], check=False)
        self.look()

    # ---- what is said ------------------------------------------------------------------------
    def on_utterance(self, path: str | None) -> None:
        """The microphone has a whole sentence, or nothing of what it was told to send."""
        if not self.awaiting and not self.hears():
            if path:
                remove(path)
            return
        self.awaiting, self.writing = False, path is not None
        if self.state != "asking":
            self.listening = True              # if it had no words
        self.touched()
        if path:
            self.turn += 1
            turn = self.turn

            def work() -> None:
                """Handy writes it down, apart."""
                text = transcribe(path)
                remove(path)
                self.post(lambda: self.on_heard(text, turn))
            threading.Thread(target=work, daemon=True).start()
        self.refresh()

    def on_heard(self, text: str | None, turn: int) -> None:
        """It is written down. Left meanwhile, it is of nobody."""
        if turn != self.turn:
            return
        self.writing = False
        if self.state == "asking":
            self.on_answer(text or "")
        elif text:
            self.order(text)
        else:
            self.unseen = False
            self.refresh()

    def order(self, text: str) -> bool:
        """What the person said or typed goes to Claude Code. False while something cannot be left halfway."""
        if self.asked or self.work(changes=True):
            return False
        self.stop()
        if not self.agent.ready():             # it ended, or could not go on: another, with the same tools and undos
            self.agent.stop()
            self.new_agent()
        self.begin(text)
        self.answering = self.agent.send(self.told_with(text))
        if not self.answering:
            self.fail("failed" if claude.program() else "no_agent")
        self.refresh()
        return True

    def begin(self, text: str) -> None:
        """A new order is the one that is answered from now on."""
        self.touched()
        self.listening = bool(self.config["continuous"])
        self.answer, self.spoken, self.note = "", 0, ""
        self.hushed = self.leaving = self.fresh = False
        self.desk.sentence, self.desk.leaving = text, False
        self.seen, self.deed, self.undone = set(self.desk.deeds), None, ""
        self.emit("heard", text)
        self.emit("said", "")
        self.emit("did", None, "")

    def told_with(self, text: str) -> str:
        """The order, after what the model has to know and was not told."""
        notes = []
        if gender_note(self.config["voice"]) != gender_note(self.agent_voice):
            notes.append(f"the voice changed; from now on speak of yourself in the {gender_note(self.config['voice'])} form")
            self.agent_voice = self.config["voice"]
        if self.by_hand:                       # only the tools' names: the rest may have words of others
            notes.append(f"the person has undone with a button what you did with {', '.join(self.by_hand)}")
            self.by_hand = []
        return f"(Note from the app: {'; '.join(notes)}.)\n{text}" if notes else text

    def typing(self) -> bool:
        """The person begins to type: it does not listen meanwhile. False while something is under way."""
        if self.state not in states.REST:
            return False
        self.touched()
        self.listening = False
        self.refresh()
        return True

    # ---- what is answered --------------------------------------------------------------------
    def new_talk(self) -> None:
        """Nothing said, nothing read and nothing to undo."""
        if self.stale or self.since is not None:
            self.agent.stop()
            self.calls.close()
            self.note = t("restarted") if self.stale else ""
            self.stale, self.fresh, self.answer = False, True, ""
            self.emit("heard", "")
            self.emit("said", "")
            self.emit("did", None, "")
        self.seen, self.deed, self.undone, self.by_hand = set(), None, "", []
        claude.spent.begin()
        self.desk = Desk(self.ask, tools.for_mode(TOOLS, self.config["mode"]))
        self.desk.changed = lambda: self.post(self.refresh)
        self.calls = Calls(self.desk)
        self.new_agent()

    def new_agent(self) -> None:
        """Claude Code, with this talk's tools. What it says comes to the window's thread."""
        def tell(event: claude.Event) -> None:
            """From its own thread."""
            self.post(lambda: self.on_event(agent, event))
        agent = self.agent = Talk(self.config, self.calls.config, tell)
        self.desk.think = agent.think
        self.agent_voice = self.config["voice"]

    def post(self, func: Callable[[], object]) -> None:
        """To the window's thread, in its order."""
        GLib.idle_add(lambda: func() and False)

    # ---- its card (states.md, "Cards") ---------------------------------------------------------
    def ask(self, plan: Plan, cancelled: threading.Event) -> str:
        """The desk's card, from the desk's thread, which brings them one at a time."""
        card = Card(plan, cancelled)
        self.post(lambda: self.comes(card))
        answer = card.wait()
        self.post(lambda: self.goes(card))
        return answer

    def comes(self, card: Card) -> None:
        """A question. What the model still had to say is dropped, but the sentence that sounds: then it is put up."""
        if not self.folder or not self.answering:   # of a turn that was left
            card.give("nobody")
        if card.over():
            return
        self.asked = card
        self.speaker.trim()
        self.refresh()

    def put_up(self) -> None:
        """In Willow's window, if it is there and it has gone quiet; if not, in Gate."""
        card = self.asked
        if self.away:
            self.settle("nobody")
        elif not self.open_now:
            card.place = "gate"
            threading.Thread(target=lambda: card.give(self.gate.ask(card.plan, lambda: card.over() or card.place != "gate")),
                             daemon=True).start()
        elif not self.speaker.busy():
            card.place, self.card_ear, self.card_note = "here", self.listening, ""
            self.spoken = len(self.answer)
            self.later("card", WAIT, lambda: self.settle("nobody"))
            self.emit("said", card.plan.say)
            self.emit("card", card.plan)
            self.aloud(card.plan.say)

    def settle(self, answer: str) -> None:
        """The card that there is has its answer, if it had none."""
        if card := self.asked:
            card.give(answer)
            self.goes(card)

    def goes(self, card: Card) -> None:
        """It was answered, or nobody waits for it any more."""
        if card is not self.asked:
            return
        self.asked = None
        if card.place == "here":
            self.turn += 1                     # what was being said to it is of nobody
            self.writing = self.awaiting = False
            self.cancel("card")
            self.quiet()
            self.emit("card", None)
            self.emit("said", self.answer.strip())
        self.refresh()

    def choose(self, answer: str) -> None:
        """One of its buttons."""
        self.touched()
        self.settle(answer)

    def refuse(self) -> None:
        """Esc."""
        self.settle("no")

    def answer_card(self) -> None:
        """The key: what was said so far goes, or it listens, once the question has been said."""
        if self.hears() and self.ear.talking:
            self.send()
        else:
            self.card_ear = True

    def on_answer(self, text: str) -> None:
        """Something said to the card. Anything but a whole yes or no is a no to it, and the next order."""
        answer, self.card_note = meant(text), ""
        if answer == "yes" and not self.asked.plan.voice_yes:
            self.card_note = t("click_yes")
            self.aloud(self.card_note)
        elif answer != "else":
            if answer:
                self.settle(answer)
        elif self.agent.send(self.told_with(text)):   # before the tool ends: it is taken in the same turn
            self.begin(text)
            self.settle("else")
        else:
            self.settle("no")
            self.order(text)
        self.refresh()

    # ---- what was done -------------------------------------------------------------------------
    def look_done(self) -> None:
        """The last thing done in this turn that can be undone is shown, until it is undone by voice."""
        deeds = tuple(self.desk.deeds)
        new = next((deed for deed in reversed(deeds) if deed.undo and deed not in self.seen), None)
        if not new and not (self.deed and not self.undone and self.deed not in deeds):
            return
        self.seen.update(deeds)
        self.deed, self.undone = new, ""
        self.emit("did", new, "")

    def take_back(self) -> None:
        """Its button. It may take a while, so it is done apart, and seen as anything that is being done."""
        desk, deed = self.desk, self.deed
        if deed is None or self.undone:
            return
        self.touched()
        self.undone = "undoing"

        def work() -> None:
            """From a thread of its own."""
            came = desk.take_back(deed)
            self.post(lambda: self.taken_back(deed, came))
        threading.Thread(target=work, daemon=True).start()

    def taken_back(self, deed: Deed, came: str) -> None:
        """What came of it is seen in its place."""
        if came == "undone" and deed in self.seen:
            self.by_hand.append(deed.name)
        if deed is self.deed:
            self.undone = came
            self.emit("did", deed, came)
        self.refresh()

    def on_event(self, agent: Talk, event: claude.Event) -> None:
        """What Claude Code says of the order that is being answered. Of one that was left, nothing."""
        if agent is not self.agent or not self.answering:
            return
        if event.kind == "text":
            if self.answer or event.text.strip():    # spaces before its first word are not one yet
                self.answer += event.text
                if self.state != "asking":
                    self.emit("said", self.answer.strip())
                self.speak_ready(final=False)
        elif event.kind == "done":
            self.on_done()
        elif event.kind == "failed":
            self.on_done(claude.sentence(event.text, event.until))
        self.refresh()

    def on_done(self, why: str = "") -> None:
        """The end of the answer; `why`: it could not be, and what is said in its place."""
        self.settle("nobody")                  # nobody does it any more
        self.answering = False
        self.touched()
        self.speak_ready(final=True)
        if why:
            self.answer = f"{self.answer.strip()}\n{why}".strip()
            self.emit("said", self.answer)
            self.say(why)
        self.leaving = self.desk.leaving and not why
        if self.leaving:
            self.listening = False
        if self.sound_muted and self.answer.strip():
            self.note = t("sound_off")
        elif self.speaker.failed:
            self.note = t("no_voice")
        if not self.open_now and self.unseen and self.answer.strip():
            self.tell(self.answer.strip())
        self.unseen = False

    def fail(self, reason: str) -> None:
        """Something that keeps it from answering, as an answer of its own: shown, and said aloud."""
        self.answer, self.spoken, self.hushed = "", 0, False
        self.on_done(claude.sentence(reason))

    def speak_ready(self, final: bool) -> None:
        """Says the sentences that are whole; at the end, what is left too."""
        while m := SENTENCE.match(self.answer, self.spoken):
            if not final and not m.group(2):   # the last one may still grow
                break
            self.say(m.group(1))
            self.spoken = m.end()
        if final:
            self.say(self.answer[self.spoken:])
            self.spoken = len(self.answer)

    def say(self, sentence: str) -> None:
        """One more sentence of the answer aloud; not with a card, which has its own words."""
        if not (self.hushed or self.asked):
            self.aloud(sentence)

    def aloud(self, text: str) -> None:
        """Aloud, sentence by sentence, if there is somebody and a voice to say it."""
        if not self.open_now or self.away or self.sound_muted or self.config["engine"] not in ENGINES:
            return
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if sentence := unspoken(sentence):
                self.speaker.say(sentence, self.config["engine"], self.config["voice"])

    def on_play(self, env: list[float]) -> None:
        """A sentence begins to sound."""
        self.env, self.env_start = env, time.monotonic()

    def on_quiet(self) -> None:
        """Nothing is left to say; more may have come since."""
        self.touched()
        self.refresh()

    # ---- settings ----------------------------------------------------------------------------
    def try_voice(self) -> None:
        """The sample of the voice chosen. While an answer is being written, not now."""
        if self.state in states.REST or self.state == "speaking" and not self.answering:
            self.speaker.stop()
            self.speaker.say(t("sample"), self.config["engine"], self.config["voice"])
            self.refresh()

    def hold(self, on: bool) -> None:
        """Its settings are open, or no longer: meanwhile it does not close by itself, and Esc is theirs."""
        self.held = on
        self.emit("state", self.state)

    def renew(self) -> None:
        """Its power or its manner changed: another talk, once this turn ends."""
        self.stale = True
        self.refresh()


class Willow(Adw.Application):
    """The process: one talk and its window."""

    def __init__(self):
        """Nothing open."""
        super().__init__(application_id=APP_ID)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self.quit)
        self.talk, self.capsule, self.door, self.presence, self.awake = None, None, None, None, 0

    def do_activate(self) -> None:
        """The key: the first time, and each time after."""
        if self.talk is None:
            self.hold()                        # closed, it stays a while
            self.talk = Conversation(self.notice)
            self.capsule = Capsule(self, self.talk, lambda: willow_settings.show(self.talk))
            self.door = shell.Door(self.get_dbus_connection(), lambda: self.talk.happens("esc"))
            self.presence = shell.Presence(self.get_dbus_connection(), self.talk.leave_alone)
            self.talk.connect("state", self.on_state)
            self.talk.connect("over", lambda _talk: self.quit())
        if self.talk.open_now:
            self.capsule.come()             # it may be behind
        self.withdraw_notification("turn")     # it is seen now
        self.talk.happens("key")

    def do_shutdown(self) -> None:
        """The session ends, or it is told to."""
        if self.talk:
            self.talk.end()
            self.door.close()
            self.presence.close()
        Adw.Application.do_shutdown(self)

    def on_state(self, talk: Conversation, state: str) -> None:
        """Its window comes and goes with it, and the screen does not go off while they talk."""
        if state == "closed":
            self.capsule.set_visible(False)
        elif not self.capsule.get_visible():
            self.capsule.come()
        self.door.esc(state in states.TAKES_ESC and not talk.held)
        awake = state not in ("closed", "paused", "muted")
        if awake and not self.awake:
            self.awake = self.inhibit(self.capsule, Gtk.ApplicationInhibitFlags.IDLE, t("app"))
        elif self.awake and not awake:
            self.uninhibit(self.awake)
            self.awake = 0

    def notice(self, text: str) -> None:
        """What ended with its window closed. A click on it opens Willow."""
        notice = Gio.Notification.new(t("app"))
        notice.set_body(text)
        self.send_notification("turn", notice)


def main(argv=None):
    p = argparse.ArgumentParser(prog="willow")
    p.add_argument("--prepare", action="store_true", help="set up the voice worker (Kinobu's voice block)")
    args = p.parse_args(argv)
    if args.prepare:
        return prepare()
    return Willow().run([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
