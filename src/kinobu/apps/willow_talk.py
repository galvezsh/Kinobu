"""Willow's talk: who is heard, what is answered, its cards and what can be undone, apart from the window that draws it
(willow_capsule.py) and from the application (willow.py). What each moment does is in willow/states.py."""

import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import datetime

from gi.repository import GLib, GObject

from kinobu.apps.willow_cards import WAIT, Gate
from kinobu.willow import (
    agenda,
    claude,
    computer,
    file_changes,
    files,
    mail,
    memory,
    projects,
    settings,
    settings_tools,
    shell,
    states,
    tools,
    web,
    windows,
)
from kinobu.willow.claude import Talk
from kinobu.willow.desk import Card, Deed, Desk, Work, meant
from kinobu.willow.hear import MICROPHONE, SPEAKERS, Listener, Sentence, installed, microphone, muted, remove
from kinobu.willow.languages import spoken
from kinobu.willow.prompt import gender_note, language_note
from kinobu.willow.server import Calls
from kinobu.willow.settings import ENGINES, t
from kinobu.willow.speak import Speaker, unspoken
from kinobu.willow.tools import DO, Plan

KEEP = 300                                     # seconds that a closed talk waits to be opened again
MISSES = 3                                     # looks, each 0.5 s, with no microphone before it is said: PipeWire may be back
GOODBYE = 0.8                                  # seconds between its last word and its window going
SENTENCE = re.compile(r"(.+?[.!?…:;])(\s+|$)", re.S)
# All that Willow can do, and what its window says while it looks
TOOLS = (*settings_tools.TOOLS, *agenda.TOOLS, *computer.TOOLS, *projects.TOOLS, *memory.TOOLS, *web.TOOLS, *files.TOOLS, *file_changes.TOOLS,
         *mail.TOOLS, *windows.TOOLS, *tools.TOOLS)
LOOKING = {"web_ask": "using_web", "computer": "using_computer", "screen": "looking", "guide": "looking",
           "key_find": "looking", "windows": "looking", "selected": "looking",
           "files_find": "looking", "file_read": "looking", "calendar": "using_calendar"}


def with_esc(note: str) -> str:
    """Something of its own to say, and that Esc closes, as every line does."""
    return f"{note}{'' if note[-1] in '.…?!' else '.'} {t('sub_esc')}"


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

    def __init__(self, tell: Callable[[str, str], object]):
        """Closed, with nothing said. `tell`: what happens when it is not in sight, "finished" or "failed" with its
        words, or "permission" without them, for Gate has them."""
        super().__init__()
        self.tell = tell
        self.door: shell.Door | None = None    # GNOME's, when there is one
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
        self.before: set[Deed] = set()         # what was already done when this turn began
        self.by_hand: list[str] = []           # the tools whose things were undone with the button since the last order
        self.away = False                      # locked, or asleep: it neither hears nor speaks
        self.leaving = False                   # it has said goodbye
        self.unseen = False                    # out of sight before its answer, or something was done since: to be told
        self.agent: Talk | None = None
        self.known: dict[str, tuple[float, int]] = {}    # what is gone of the plan, as the talks before this one knew it
        self.held = 0                          # windows of its own that are open (the menu, the settings): it does not close by itself, nor end
        self.fresh = True                      # nothing said in this talk yet
        self.words: Sentence | None = None     # what is being said, or written down
        self.sentence = ""                     # the one that was answered last
        self.kept = ""                         # said while something was being undone: it goes when that ends
        self.erased = False                    # with Delete, and nothing said since
        self.unheard = False                   # it has said that it understood nothing
        self.voiceless = False                 # it has said that its voice does not start
        self.answer, self.spoken, self.note = "", 0, ""
        self.tongue = settings.LANG            # the language of the last sentence of the answer
        self.mic_muted, self.sound_muted = False, False
        self.looks, self.looking = 0, False    # how many times `look` has been; whether `look_apart` is on its way
        self.misses = 0                        # how many looks in a row found no microphone, or it went away by itself
        self.deaf = ""                         # why it cannot hear: "no_microphone" or "no_handy"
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
        return "listening" if self.listening and not self.deaf else "paused"

    def work(self, changes: bool = False) -> Work | None:
        """What a tool is doing now; `changes`: only one that changes something, which is not stopped halfway.
        One that only looks and was left behind does not count."""
        for work in tuple(self.desk.working):
            if work.level >= DO or not changes and not work.cancelled.is_set():
                return work
        return None

    def told(self) -> tuple[str, str]:
        """What is said of this moment: a line, and a smaller one under it, which always says that Esc closes."""
        title, work = t(self.state), self.work(changes=self.state == "doing")
        if self.erased and self.hears():
            return title, t("sub_erased")
        if self.can_erase():
            return title, t("sub_talking")
        if self.state == "asking":
            if self.writing:
                return t("writing"), t("sub_asking")
            if self.mic_muted:
                return title, t("sub_muted")
            return title, with_esc(self.card_note) if self.card_note else t("sub_asking" if self.card_ear else "sub_paused")
        if work and self.state == "doing":
            title = work.say or title
        elif work and self.state == "looking":
            title = t(LOOKING.get(work.name, "looking"))
        if self.note and self.state in ("listening", "paused"):
            return title, with_esc(self.note)
        if self.deaf and self.state == "paused":
            return title, with_esc(t("type"))
        return title, t("sub_first" if self.fresh and self.state == "listening" else f"sub_{self.state}")

    def in_sight(self) -> bool:
        """True while somebody can see it: its window is there, and the screen is not locked."""
        return self.open_now and not self.away

    def refresh(self) -> None:
        """Looks again at what is going on, and whoever draws it is told if it changed."""
        if not self.folder:                    # it ended
            return
        if not self.in_sight() and (work := self.work()) and work.name != "goodbye":
            self.unseen = True                 # what it was saying is not its answer yet
        if self.asked and not self.asked.place:
            self.put_up()
        self.look_done()
        if self.kept and not self.asked and not self.work(changes=True):
            text, self.kept = self.kept, ""
            self.order(text)                   # which looks again
            return
        self.state = self.moment()
        if self.state in states.REST:
            if self.leaving and "leave" not in self.timers:
                self.later("leave", GOODBYE, self.leave)
        if self.ear:
            self.ear.listen(self.hears(), after=self.state == "asking")
        if not (self.writing or self.hears()):
            self.unsaid()
        line = (self.state, *self.told()) if self.open_now else ("closed",)
        if line != self.line:
            self.line = line
            self.emit("state", self.state)
        if not self.open_now and self.since is None and not self.held and not self.under_way():
            self.rest()

    def under_way(self) -> bool:
        """True while something has to end."""
        return bool(self.writing or self.kept or self.answering or self.asked or self.work(changes=True))

    def can_erase(self) -> bool:
        """Whether there are words of the person in sight, being said."""
        return bool(self.words and self.words.text) and self.hears()

    def hears(self) -> bool:
        """True while somebody can speak to it: at rest, or to answer its card once the question has been said whole."""
        if self.state == "asking":
            return self.card_ear and not (self.writing or self.mic_muted or self.deaf or self.speaker.busy())
        return self.state == "listening"

    def level(self) -> float:
        """How loud it is now: the person, or Willow."""
        if self.hears():
            return self.ear.level
        if self.state in ("speaking", "asking") and self.env:
            i = int((time.monotonic() - self.env_start) / 0.02)
            return self.env[i] if i < len(self.env) else 0.0
        return 0.0

    # ---- the key, Esc, Delete, closing (states.TABLE) ----------------------------------------
    def happens(self, event: str) -> None:
        """"key", "esc", "erase" or "close", in the moment it is in."""
        self.touched()
        self.state = self.moment()
        if event == "erase" and not self.can_erase():
            return
        if event == "key":                     # they still need something
            self.leaving = False
        talking = self.state == "listening" and self.ear.talking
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
        self.cancel("end")
        self.quiet()                           # the sample of a voice, from the settings
        if self.since is not None and now() - self.since > KEEP:
            self.new_talk()
        self.open_now, self.since, self.unseen, self.erased, self.note = True, None, False, False, ""
        self.listen()
        if self.asked:                         # it was in Gate
            self.asked.place = ""
        self.misses = MISSES                   # with none when it opens, it is said at once
        self.look()
        self.later("look", 0.5, self.look_apart, again=True)

    def listen(self) -> None:
        """Another ear, deaf until it is told; with the screen locked, the microphone is not even opened."""
        self.ear = Listener(self.on_piece, self.on_utterance, self.folder)
        if not self.away:
            self.ear.start()

    def try_to_hear(self) -> None:
        """It would listen now. If there is no way, it says why, with nothing under way; what is typed still counts."""
        if self.deaf and not self.under_way():
            self.listening = False
            self.fail(self.deaf, answers=False)

    def close(self) -> None:
        """Its window goes, with the sound and the microphone. What was under way ends by itself (D29)."""
        self.unseen = self.untold()
        if self.state == "asking":
            self.settle("no")
        self.open_now = False
        self.cancel("look")
        self.ear.stop()
        self.ear = None
        if self.awaiting:                      # it was half said
            self.awaiting = self.writing = self.unseen = False
        self.quiet()

    def untold(self) -> bool:
        """Whether its end has to be told, going out of sight now: not what was already being heard."""
        return self.under_way() and self.state != "speaking"

    def send(self) -> None:
        """What was said so far goes, with no silence after it."""
        self.writing = self.awaiting = True
        self.ear.send()

    def give_up(self) -> None:
        """Esc: what it was thinking, looking up or saying is left there, and nobody is told. Its window goes."""
        if self.work(changes=True):            # with a question of another thing up: this one is finished, and told
            self.close()
            return
        self.kept = ""
        self.stop()
        self.close()
        self.unseen = False

    def drop(self) -> None:
        """What was being said goes nowhere, and it listens again."""
        self.ear.drop()
        self.unsaid()
        self.erased = True

    def unsaid(self) -> None:
        """What was said so far is of nobody, and what it had in sight comes back."""
        words, self.words = self.words, None
        if words:
            words.leave()
            if words.text:
                self.emit("heard", self.sentence)
                if self.state != "asking":
                    self.emit("said", self.answer.strip())

    def stop(self) -> None:
        """Quiet, and the turn under way ends here."""
        self.settle("no")                      # one that waited for its last word
        self.quiet()
        if self.awaiting and self.ear:         # the microphone has not given it yet
            self.ear.drop()
        self.writing = self.awaiting = False
        self.unsaid()
        if self.answering:
            self.answering = False
            self.agent.interrupt()

    def quiet(self) -> None:
        """What was left to say is not said."""
        self.speaker.stop()
        self.env = []

    def leave_alone(self, away: bool) -> None:
        """Locked or asleep: deaf and mute at once, and what waited for a yes is not done. Back, the microphone waits
        for the key. What is under way ends, and is told as if it was closed."""
        if self.open_now and away != self.away:
            self.unseen = away and self.untold()
        changed, self.away, self.listening, self.card_ear = away != self.away, away, False, False
        if self.ear and changed:
            self.ear.stop()                    # GNOME shows it in use while it is open, though it is deaf
            if self.awaiting:                  # it was half said
                self.awaiting = self.writing = False
            if not away:
                self.listen()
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
        """What the system has muted, now."""
        self.looks += 1
        self.looked(microphone(), muted(SPEAKERS))

    def look_apart(self) -> None:
        """The same, from time to time, on a thread: the system takes 0.06 s to say it, and the orb would stop. One at
        a time, and what it brings does not count if `look` came meanwhile."""
        if self.looking:
            return
        self.looking, looks = True, self.looks

        def work() -> None:
            """From a thread of its own."""
            sound = microphone(), muted(SPEAKERS)
            self.post(lambda: came(*sound))

        def came(*sound: bool | None) -> None:
            """In the window's thread."""
            self.looking = False
            if self.open_now and looks == self.looks:
                self.looked(*sound)
        threading.Thread(target=work, daemon=True).start()

    def looked(self, mic: bool | None, sound_muted: bool) -> None:
        """What the system has muted or has not got, and whether nobody is there any more."""
        self.sound_muted = sound_muted
        deaf, lost = self.deaf, self.ear.lost
        self.misses = self.misses + 1 if lost or mic is None else 0
        if lost:                               # unplugged, or PipeWire started again: another one, and what was being
            self.ear.stop()                    # said is begun again, never sent in part
            self.listen()
            if self.awaiting or not self.writing:      # if not, it is whole and Handy has it
                self.awaiting = self.writing = False
                self.unsaid()
        self.deaf = "no_handy" if not installed() else "no_microphone" if self.misses > MISSES else ""
        if self.deaf != deaf and self.state == "listening":
            self.try_to_hear()
        if self.deaf != deaf or lost:
            self.refresh()
        mic = bool(mic)
        if mic != self.mic_muted:
            self.mic_muted = mic
            self.touched()
            if self.state == "muted":          # it can be heard again: that is what it was for
                self.listening = True
                self.try_to_hear()
            self.refresh()
        if self.state not in states.REST or self.held or self.ear.talking:
            self.touched()
        elif now() - self.last > float(self.config["idle_close"]):
            self.happens("close")

    def mute(self, off: bool) -> None:
        """The button mutes the system's microphone, so that nothing hears."""
        if microphone() is not None:           # with none, it would be the speakers
            subprocess.run(["wpctl", "set-mute", MICROPHONE, "1" if off else "0"], check=False)
        self.look()

    # ---- what is said ------------------------------------------------------------------------
    def on_piece(self, path: str) -> None:
        """The microphone has what was said up to a pause: it is written down while they go on."""
        if not self.awaiting and not self.hears():
            remove(path)
            return
        self.touched()
        if not self.words:
            self.words = Sentence(self.on_words, self.on_heard)
        self.words.add(path)

    def on_words(self, text: str) -> None:
        """What they have said so far is seen. A card's question stays."""
        self.erased = False
        self.emit("heard", text)
        if self.state != "asking":
            self.emit("said", "")
        self.refresh()

    def on_utterance(self, spoke: bool) -> None:
        """The sentence has ended, or there is nothing in what the microphone was told to send."""
        if not self.awaiting and not self.hears():
            return
        self.awaiting, self.writing = False, spoke and self.words is not None
        if self.state != "asking":
            self.listening = True              # if it had no words
        self.touched()
        if self.writing:                       # to a card, "yes" and "but tomorrow" must not be heard apart
            self.words.end(exact=self.state == "asking")
        self.refresh()

    def on_heard(self, text: str | None) -> None:
        """It is written down whole: "" without words, None if Handy could not."""
        self.writing = False
        if self.state == "asking":
            self.unsaid()
            if text is None:
                self.card_note = t("fail_handy")
            self.on_answer(text or "")
        elif text:
            self.words = None
            if not self.order(text):
                self.kept = text
                self.refresh()
        else:
            self.unsaid()
            if text is None:
                self.fail("handy", answers=False)
            elif self.open_now and not self.unheard:
                self.unheard, self.note = True, t("not_heard")
                self.aloud(self.note)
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
        self.sentence, self.unheard = text, False
        self.answer, self.spoken, self.note = "", 0, ""
        self.leaving = self.fresh = self.erased = False
        self.desk.sentence, self.desk.leaving = text, False
        self.desk.language = self.tongue = spoken(text, self.desk.language)
        self.seen, self.deed, self.undone = set(self.desk.deeds), None, ""
        self.before = set(self.seen)
        self.emit("heard", text)
        self.emit("said", "")
        self.emit("did", None, "")

    def told_with(self, text: str) -> str:
        """The order, after what the model has to know and was not told."""
        notes = []
        if gender_note(self.config["voice"]) != gender_note(self.agent_voice):
            notes.append(f"the voice changed; from now on speak of yourself in the {gender_note(self.config['voice'])} form")
            self.agent_voice = self.config["voice"]
        if self.config["persona"] != self.agent_manner:
            self.agent_manner = self.config["persona"]
            notes.append(f"the person asks you to talk like this from now on, which wins over your manner: {self.agent_manner}"
                         if self.agent_manner else "the person no longer asks for another manner of talking: go back to your own")
        if (lang := spoken(text, self.agent_language)) != self.agent_language:
            self.agent_language = lang
            notes.append(language_note(lang))
        if self.by_hand:                       # only the tools' names: the rest may have words of others
            notes.append(f"the person has undone with a button what you did with {', '.join(self.by_hand)}")
            self.by_hand = []
        if now() - self.timed >= 60:           # its instructions have the time, of when it started
            notes.append(f"it is {datetime.now():%A %d %B, %H:%M}")
            self.timed = now()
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
        if self.agent:
            self.agent.stop()
            self.calls.close()
            self.note, self.fresh, self.answer, self.sentence = "", True, "", ""
            self.emit("heard", "")
            self.emit("said", "")
            self.emit("did", None, "")
        self.seen, self.deed, self.undone, self.by_hand = set(), None, "", []
        claude.spent.begin()
        self.desk = Desk(self.ask, ())         # `new_agent` gives it its tools
        self.desk.changed = lambda: self.post(self.refresh)
        self.desk.door = self.door
        self.calls = Calls(self.desk)
        self.new_agent()

    def new_agent(self) -> None:
        """Claude Code, with this talk's tools. What it says comes to the window's thread."""
        def tell(event: claude.Event) -> None:
            """From its own thread."""
            self.post(lambda: self.on_event(agent, event))
        if self.agent:
            self.known.update(self.agent.limits)
        self.desk.offer(tools.for_mode(TOOLS, self.config["mode"]))      # its instructions are of the mode of now: its tools too
        agent = self.agent = Talk(self.config, self.calls.config, tell)
        self.desk.think = agent.think
        self.agent_voice, self.agent_manner, self.timed = self.config["voice"], self.config["persona"], now()
        self.agent_language = settings.LANG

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
            self.tell("permission", "")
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
            self.writing = self.awaiting = False
            self.unsaid()                      # what was being said to it is of nobody
            self.cancel("card")
            self.quiet()
            self.emit("card", None)
            self.emit("said", self.answer.strip())
        self.refresh()

    def choose(self, answer: str) -> None:
        """One of its buttons."""
        self.touched()
        self.settle(answer)

    def answer_card(self) -> None:
        """The key: what was said so far goes, or it listens, once the question has been said."""
        if self.hears() and self.ear.talking:
            self.send()
        elif self.deaf:
            self.card_note = t(f"fail_{self.deaf}")
        else:
            self.card_ear = True

    def on_answer(self, text: str) -> None:
        """Something said to the card. Anything but a whole yes or no is a no to it, and the next order."""
        answer = meant(text, self.desk.language)
        if text:
            self.card_note = ""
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
            if not self.order(text):
                self.kept = text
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
        if not (why or self.answer.strip() or self.desk.leaving):       # it ended without a word: never in silence
            if set(self.desk.deeds) != self.before:
                self.answer, self.tongue = t("it_is_done"), settings.LANG
                self.emit("said", self.answer)
            else:
                why = t("no_answer")
        self.speak_ready(final=True)
        if why:
            self.answer = f"{self.answer.strip()}\n{why}".strip()
            self.emit("said", self.answer)
            self.say(why, settings.LANG)
        self.leaving = self.desk.leaving and not why
        if self.leaving:
            self.listening = False
        if self.sound_muted and self.answer.strip():
            self.note = t("sound_off")
        else:
            self.look_voice()
        if not self.in_sight() and self.unseen and self.answer.strip():
            self.tell("failed" if why else "finished", self.answer.strip())
        self.unseen = False

    def look_voice(self) -> None:
        """Without its voice it writes, and says so once."""
        if self.speaker.failed and not self.voiceless:
            self.voiceless, self.note = True, t("no_voice")

    def fail(self, reason: str, answers: bool = True) -> None:
        """Something that keeps it from answering, as an answer of its own: shown, and said aloud. `answers`: to an
        order; if not, the last one is not in sight above it."""
        if not answers:
            self.sentence = ""
            self.emit("heard", "")
        self.answer, self.spoken = "", 0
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

    def say(self, sentence: str, lang: str = "") -> None:
        """One more sentence of the answer aloud, in its own language; not with a card, which has its own words."""
        self.tongue = lang or spoken(unspoken(sentence), self.tongue)
        if not self.asked:
            self.aloud(sentence, self.tongue)

    def aloud(self, text: str, lang: str = "") -> None:
        """Aloud, sentence by sentence, if there is somebody and a voice to say it. `lang`: the desktop's, unless it is told."""
        if not self.open_now or self.away or self.sound_muted or not self.config["aloud"] or self.config["engine"] not in ENGINES:
            return
        lang = lang or settings.LANG
        if not (voice := settings.voice_in(self.config, lang)):       # nobody speaks it: it is only written
            return
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if sentence := unspoken(sentence):
                self.speaker.say(sentence, *voice, lang)

    def on_play(self, env: list[float]) -> None:
        """A sentence begins to sound."""
        self.env, self.env_start = env, time.monotonic()

    def on_quiet(self) -> None:
        """Nothing is left to say; more may have come since."""
        self.touched()
        self.look_voice()
        self.refresh()

    def speak_aloud(self, on: bool) -> None:
        """Whether its answers are heard, or only written. Turned off while it speaks, it goes quiet."""
        if on == self.config["aloud"]:
            return
        self.config["aloud"] = on
        settings.save(self.config)
        if not on:
            self.speaker.stop()
        self.refresh()

    # ---- settings ----------------------------------------------------------------------------
    def try_voice(self) -> None:
        """The sample of the voice chosen, also closed: its settings are open. While an answer is being written, not now."""
        if self.state in (*states.REST, "closed") or self.state == "speaking" and not self.answering:
            self.speaker.stop()
            self.speaker.say(t("sample"), self.config["engine"], self.config["voice"])
            self.refresh()

    def hold(self, on: bool) -> None:
        """Its menu, its settings or its examples are open, or no longer: meanwhile it does not close by itself, and Esc
        is theirs. Closed, its five minutes begin when the last one goes."""
        self.held = max(0, self.held + (1 if on else -1))
        if on:
            self.leaving = False               # somebody is there, also after a goodbye
        self.emit("state", self.state)
        self.refresh()

    def change(self, **chosen: object) -> None:
        """The person changed a setting: it is kept, and the talk goes on with it. Who pays, and Automatic after a model of
        their own, need another Claude Code: at once if nothing has been said yet, or else from the next talk on."""
        before = dict(self.config)
        self.config.update(chosen)
        settings.save(self.config)
        another = any((before[name] == value) != (self.config[name] == value) for name, value in (("pay", "key"), ("mode", "automatic")))
        if another and self.fresh and not self.under_way():
            self.new_talk()
            self.refresh()
        elif "mode" in chosen or "custom" in chosen:
            self.agent.mode(self.config)

    def left(self) -> dict[str, tuple[float, int]]:
        """What has gone of each part of the plan (0 to 1), and until when: what this talk knows, or one before it. With a
        key, nothing."""
        known = {**self.known, **self.agent.limits} if self.agent.payer() == "plan" else {}
        return {name: (gone, until) for name, (gone, until) in known.items() if until > time.time()}
