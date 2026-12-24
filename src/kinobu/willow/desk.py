"""The desk: the only way to a tool. It decides if it asks first, keeps what can be undone and what was read."""

import re
import threading
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace

from kinobu import unseen
from kinobu.willow import settings
from kinobu.willow.shell import Door
from kinobu.willow.tools import ADMIN, ASK, DO, Done, Plan, Refused, Tool, misfit, plain

# What the model is told when a thing was not done
NO = ("The person said no, so it was not done: that was their choice, and nothing failed. Do not try it another way, and "
      "do not say that you could not.")
# With only "they said something else", it said sorry for not having done what nobody wanted any more (facts.md)
ELSE = ("It was not done, and that is right: the person changed their mind and said something else, which comes next. "
        "Answer only that.")
NOBODY = "Nobody answered. It was not done."
CANCELLED = "It was cancelled before it began. Nothing was done."
ANSWERS = {"no": NO, "else": ELSE, "nobody": NOBODY}

# Puts up a card with the plan and waits: "yes" (or one of its choices), "no", "else" (a new order in its
# place) or "nobody". It takes the card away when the event is set
Ask = Callable[[Plan, threading.Event], str]

# What somebody lets out without saying anything, as Handy writes it down
NOISES = frozenset("m mm mmm mhm hm hmm hum ah ahm eh ehm uh uhm um euh heu oh ohm ejem ahem".split())


def meant(sentence: str, lang: str = "") -> str:
    """What a sentence is to the card in sight: "yes" or "no" only if the whole of it is one of those of the
    desktop's language, or of `lang`, the one they speak (i18n: `yes_words`, `no_words`); "" if it has no words; if not, "else"."""
    if all(plain(word) in NOISES for word in re.findall(r"\w+", sentence)):
        return ""
    for answer in ("no", "yes"):
        if plain(sentence) in {plain(one) for some in settings.words(f"{answer}_words", lang) for one in some.split(",") if one}:
            return answer
    return "else"


class Card:
    """A question that waits for its answer: the desk's thread waits, and the window's gives it."""

    def __init__(self, plan: Plan, cancelled: threading.Event):
        """Nobody has seen it yet."""
        self.plan, self.cancelled = plan, cancelled
        self.place = ""                        # where it is in sight: "here" (Willow's window) or "gate"
        self.lock, self.given, self.answer = threading.Lock(), threading.Event(), ""

    def give(self, answer: str) -> None:
        """Its answer. Only the first one counts."""
        with self.lock:
            if answer and not self.answer:
                self.answer = answer
                self.given.set()

    def over(self) -> bool:
        """True when nobody waits for it any more."""
        return self.given.is_set() or self.cancelled.is_set()

    def wait(self) -> str:
        """Until it is answered, or cancelled: then nobody did."""
        while not self.over():
            self.given.wait(0.2)
        return self.answer or "nobody"


@dataclass(frozen=True, eq=False)
class Deed:
    """One thing done in this talk, and how to put it back, if there is a way."""

    name: str
    say: str                                   # what it is, for the person
    undo: Callable[[], str] | None
    detail: str = ""                           # and what else is seen of it
    day: tuple[str, str] | None = None
    turn: int = 0                              # which order of the person's it is of


@dataclass(frozen=True, eq=False)
class Work:
    """One thing that is being done now."""

    name: str
    level: int                                 # the tool's own: from DO on, it is not stopped halfway
    say: str                                   # what it is, if it is not a question
    cancelled: threading.Event


def clean(given: object) -> object:
    """What a tool is given, as it would be seen: what nobody sees would be done, sent or kept without being on its card."""
    if isinstance(given, list):
        return [clean(one) for one in given]
    return unseen.without(given) if isinstance(given, str) else given


def shown(text: str | tuple[str, ...]) -> str | tuple[str, ...]:
    """What a card says, with a mark where a name of the computer's has something that is not seen."""
    return unseen.without(text, "�") if isinstance(text, str) else tuple(unseen.without(one, "�") for one in text)


def both(*undos: Callable[[], str]) -> Callable[[], str]:
    """The undo of several things that are one. `Refused` only if none could be undone."""
    def undo() -> str:
        """Each of them."""
        said, refused, outside = [], [], False
        for one in undos:
            try:
                said.append(one())
            except Refused as why:
                refused.append(str(why))
                outside = outside or why.outside
        if not said:
            raise Refused(" ".join(refused), outside)
        return " ".join((*said, *refused))
    return undo


class Deeds(list):
    """What was done in a talk, the last one at the end, from whatever thread. One undo at a time, and nothing is added meanwhile."""

    def __init__(self):
        """Nothing."""
        super().__init__()
        self.lock = threading.Lock()

    def add(self, deed: Deed, joins: bool) -> None:
        """One more. `joins`: with the last one, if it is of the same tool and order, it is one thing."""
        with self.lock:
            last = self[-1] if self else None
            if joins and last and (last.name, last.turn) == (deed.name, deed.turn):
                self[-1] = replace(deed, say=f"{last.say} · {deed.say}", undo=both(deed.undo, last.undo))
            else:
                self.append(deed)

    def undo(self, deed: Deed | None = None) -> str:
        """Puts back one, the last one by default, and says it. `Refused`: nothing was touched."""
        with self.lock:
            if not self or (deed and deed not in self):
                raise Refused("There is nothing to undo.")
            deed = deed or self[-1]
            if deed.undo is None:
                raise Refused(f"The last thing done ({deed.name}) cannot be undone. Nothing was touched.")
            text = deed.undo()                 # changed since: Refused, and it stays in the list
            self.remove(deed)
            return text


class Names:
    """The short names that the model uses for long things: a letter and a number, always the same for the same thing."""

    def __init__(self):
        """None yet."""
        self.lock = threading.Lock()
        self.all: dict[str, tuple[object, object]] = {}    # what each one is (its key), and the thing

    def of(self, letter: str, key: object, thing: object) -> str:
        """That of this thing."""
        with self.lock:
            name = next((name for name, (other, _thing) in self.all.items() if name[0] == letter and other == key), "")
            name = name or f"{letter}{sum(one[0] == letter for one in self.all) + 1}"
            self.all[name] = key, thing
            return name

    def thing(self, name: str, kind: type) -> object:
        """What has that name, or None."""
        thing = self.all.get(name, (None, None))[1]
        return thing if isinstance(thing, kind) else None

    def move(self, moved: Callable[[object], tuple[object, object] | None]) -> None:
        """Those things that are another now keep their name. `moved` gives the key and the thing, or None if it is the same."""
        with self.lock:
            for name, (_key, thing) in tuple(self.all.items()):
                if now := moved(thing):
                    self.all[name] = now


class Turns:
    """Who waits for a card: one at a time, in the order they came."""

    def __init__(self):
        """Nobody yet."""
        self.changed = threading.Condition()
        self.waiting: list[object] = []

    @contextmanager
    def take(self, cancelled: threading.Event) -> Iterator[None]:
        """Waits for its turn and keeps it. Cancelled, it stops waiting: who takes it looks at that first."""
        mine = object()
        with self.changed:
            self.waiting.append(mine)
            while self.waiting[0] is not mine and not cancelled.is_set():
                self.changed.wait(0.2)
        try:
            yield
        finally:
            with self.changed:
                self.waiting.remove(mine)
                self.changed.notify_all()


class Desk:
    """The tools of one talk. `answer` comes from any thread, and waits as long as its card does."""

    def __init__(self, ask: Ask, tools: tuple[Tool, ...]):
        """`ask` is the card of whoever has the windows."""
        self.ask = ask
        self.offer(tools)
        self.turn, self.heard = 0, ("", "", "")    # `heard`: their last three sentences, the last one at the end
        self.language = settings.LANG          # the one they speak: their words for a yes, for remembering…
        self.private = False                   # the two marks of the talk: something of the person's was read,
        self.outside = False                   # or words that are neither ours nor theirs
        self.leaving = False                   # it has said goodbye: to be closed when it goes quiet
        self.think: Callable[[bool], str] = lambda _deep: ""   # the talk's way to a stronger model (claude.Talk.think)
        self.deeds, self.names = Deeds(), Names()
        self.door: Door | None = None          # GNOME's, of whoever has the windows
        self.read: object = None               # what was selected and read last (windows.Read), until it is written over
        self.turns = Turns()
        self.mine = threading.local()          # `cancelled` of the call of each thread: what takes long looks at it
        self.working: list[Work] = []          # what is being done now
        self.changed: Callable[[], None] = lambda: None   # told each time that something begins or ends, from any thread
        self.orders = 0                        # how many times a new order came in place of an answer

    def offer(self, tools: tuple[Tool, ...]) -> None:
        """The tools that there are. A Claude Code that has begun does not see others: it asks for the list once."""
        self.tools = {tool.name: tool for tool in tools}

    @property
    def sentence(self) -> str:
        """What the person said last, as it was written down."""
        return self.heard[-1]

    @sentence.setter
    def sentence(self, words: str) -> None:
        """Another order."""
        self.turn += 1
        self.heard = (*self.heard[1:], words)

    def listed(self) -> list[dict]:
        """The tools, as the model sees them."""
        return [tool.listed() for tool in self.tools.values()]

    def answer(self, name: str, args: object, cancelled: threading.Event) -> Done:
        """Does it, asking first when its level says so, and gives back what to tell the model."""
        orders = self.orders
        tool = self.tools.get(name)
        if tool is None:
            return Done("There is no such tool.")
        if wrong := misfit(tool.inputs, args):
            return Done(f"{wrong} Nothing was done.")
        args = {name: clean(value) for name, value in args.items()}
        try:
            plan = self.prepare(tool, args)
            if plan.level < ASK:
                return self.run(tool, plan, "", cancelled)
            with self.turns.take(cancelled):
                if self.orders != orders:      # a new order is a no to all that was waiting
                    return Done(ELSE)
                if cancelled.is_set():
                    return Done(CANCELLED)
                # Made again: what was done while it waited may have changed what is true
                return self.asked(tool, self.prepare(tool, args, plan.level), cancelled)
        except Refused as refused:
            self.outside = self.outside or refused.outside     # as in `run`: the marks stay before the text goes
            return Done(str(refused))
        except Exception:                      # a fault of ours: the talk goes on, and it is never silent
            traceback.print_exc()
            return Done("It failed, by a fault of Willow's own. It may be half done: tell the person.")

    def prepare(self, tool: Tool, args: dict, level: int = 0) -> Plan:
        """The plan, with the highest level of the tool's, its own and `level`, and the strictest yes."""
        plan = tool.prepare(self, **args)
        level = max(tool.level, plan.level or 0, level)
        voice = tool.voice_yes and plan.voice_yes is not False and not plan.choices and level < ADMIN
        if level >= ASK and not plan.say:
            raise ValueError(f"{tool.name}: a card with no question")
        return replace(plan, level=level, voice_yes=voice, say=shown(plan.say), what=shown(plan.what), detail=shown(plan.detail),
                       lines=tuple(map(shown, plan.lines)))

    def asked(self, tool: Tool, plan: Plan, cancelled: threading.Event) -> Done:
        """The card, and the thing only after its yes."""
        answer = self.ask(plan, cancelled)
        if answer == "else":
            self.orders += 1
        if cancelled.is_set():
            return Done(CANCELLED)
        if answer not in (plan.choices or ("yes",)):
            return Done(ANSWERS.get(answer, NOBODY))
        return self.run(tool, plan, answer if plan.choices else "", cancelled)

    def run(self, tool: Tool, plan: Plan, choice: str, cancelled: threading.Event) -> Done:
        """Does the plan; from here on it is not stopped halfway. The marks stay before the text goes."""
        if cancelled.is_set():
            return Done(CANCELLED)
        with self.doing(Work(tool.name, tool.level, plan.what or (plan.say if plan.level < ASK else ""), cancelled)):
            done = plan.run(choice)
        if done.private:                       # not `|=`: two at once could lose one
            self.private = True
        if done.outside:
            self.outside = True
        if tool.level >= DO and tool.name != "undo" and not plan.only_looks:     # nor a look that had to ask
            deed = Deed(tool.name, done.what or plan.what or plan.say, done.undo, "" if done.what else "\n".join(filter(None, (plan.detail, shown(done.detail)))),
                        None if done.what else plan.day, self.turn)
            self.deeds.add(deed, done.joins)
            self.changed()
        return done

    @contextmanager
    def doing(self, work: Work) -> Iterator[None]:
        """It is being done meanwhile, and whoever draws it knows."""
        self.working.append(work)
        self.mine.cancelled = work.cancelled
        self.changed()
        try:
            yield
        finally:
            self.working.remove(work)
            self.changed()

    def take_back(self, deed: Deed) -> str:
        """`undo`, from the button of that thing. What came of it: the name of its text."""
        with self.doing(Work("undo", DO, deed.say, threading.Event())):
            try:
                self.undo(deed)
                return "undone"
            except Refused:
                return "not_undone"
            except Exception:                  # as in `answer`: never silent
                traceback.print_exc()
                return "undo_failed"

    def undo(self, deed: Deed | None = None) -> str:
        """The same, from a tool."""
        text = self.deeds.undo(deed)
        if "<from-outside" in (text or ""):    # the names of what could not go back
            self.outside = True
        return text
