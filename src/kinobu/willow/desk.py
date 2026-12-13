"""The desk: the only way to a tool. It decides if it asks first, keeps what can be undone and what was read."""

import threading
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace

from kinobu.willow.tools import ADMIN, ASK, DO, Done, Plan, Refused, Tool, misfit

# What the model is told when a thing was not done
NO = "The person said no. It was not done. Do not try it another way."
ELSE = "The person said something else instead. It was not done."
NOBODY = "Nobody answered. It was not done."
CANCELLED = "It was cancelled before it began. Nothing was done."
ANSWERS = {"no": NO, "else": ELSE, "nobody": NOBODY}

# Puts up a card with the plan and waits: "yes" (or one of its choices), "no", "else" (a new order in its
# place) or "nobody". It takes the card away when the event is set
Ask = Callable[[Plan, threading.Event], str]


@dataclass(frozen=True, eq=False)
class Deed:
    """One thing done in this talk, and how to put it back, if there is a way."""

    name: str
    say: str
    undo: Callable[[], str] | None


@dataclass(frozen=True, eq=False)
class Work:
    """One thing that is being done now."""

    name: str
    level: int                                 # the tool's own: from DO on, it is not stopped halfway
    say: str                                   # what it is, if it is not a question
    cancelled: threading.Event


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
    """The tools of one talk. `call` comes from any thread, and waits as long as its card does."""

    def __init__(self, ask: Ask, tools: tuple[Tool, ...]):
        """`ask` is the card of whoever has the windows."""
        self.ask = ask
        self.tools = {tool.name: tool for tool in tools}
        self.sentence = ""                     # what the person said last, as it was written down
        self.private = False                   # the two marks of the talk: something of the person's was read,
        self.outside = False                   # or words that are neither ours nor theirs
        self.leaving = False                   # it has said goodbye: to be closed when it goes quiet
        self.think: Callable[[bool], str] = lambda _deep: ""   # the talk's way to a stronger model (claude.Talk.think)
        self.deeds: list[Deed] = []
        self.turns = Turns()
        self.undoing = threading.Lock()
        self.working: list[Work] = []          # what is being done now
        self.changed: Callable[[], None] = lambda: None   # told each time that something begins or ends, from any thread
        self.orders = 0                        # how many times a new order came in place of an answer

    def listed(self) -> list[dict]:
        """The tools, as the model sees them."""
        return [tool.listed() for tool in self.tools.values()]

    def call(self, name: str, args: object, cancelled: threading.Event) -> str:
        """`answer`, only its words."""
        return self.answer(name, args, cancelled).text

    def answer(self, name: str, args: object, cancelled: threading.Event) -> Done:
        """Does it, asking first when its level says so, and gives back what to tell the model."""
        orders = self.orders
        tool = self.tools.get(name)
        if tool is None:
            return Done("There is no such tool.")
        if wrong := misfit(tool.inputs, args):
            return Done(f"{wrong} Nothing was done.")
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
        return replace(plan, level=level, voice_yes=voice)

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
        work = Work(tool.name, tool.level, plan.say if plan.level < ASK else "", cancelled)
        self.working.append(work)
        self.changed()
        try:
            done = plan.run(choice)
        finally:
            self.working.remove(work)
            self.changed()
        if done.private:                       # not `|=`: two at once could lose one
            self.private = True
        if done.outside:
            self.outside = True
        if tool.level >= DO and tool.name != "undo":   # a look that had to ask is still not a thing done
            self.deeds.append(Deed(tool.name, plan.say, done.undo))
        return done

    def undo(self, deed: Deed | None = None) -> str:
        """Puts back one thing done, the last one by default, and says it. `Refused`: nothing was touched."""
        with self.undoing:
            if not self.deeds or (deed and deed not in self.deeds):
                raise Refused("There is nothing to undo.")
            deed = deed or self.deeds[-1]
            if deed.undo is None:
                raise Refused(f"The last thing done ({deed.name}) cannot be undone. Nothing was touched.")
            text = deed.undo()                 # changed since: Refused, and it stays in the list
            self.deeds.remove(deed)
            return text
