"""The question that waits for its yes, in Willow's window or in Gate (specs/willow/states.md, "Cards")."""

import threading
from collections.abc import Callable

from kinobu.willow.desk import Card
from kinobu.willow.gate import WAIT, Gate
from kinobu.willow.loop import Clock, post
from kinobu.willow.tools import Plan


class Asking:
    """One at a time, as the desk brings them. All in the window's thread but `ask`."""

    def __init__(self, clock: Clock, came: Callable[[Card], object], gone: Callable[[Card], object]):
        """`came` gets a new one, to `take` it or not; `gone`, the one that there was, answered or with nobody waiting for it."""
        self.clock, self.came, self.gone = clock, came, gone
        self.gate = Gate()
        self.card: Card | None = None          # in sight, or about to be
        self.ear = False                       # its answer is listened to as soon as the question has been said
        self.note = ""                         # what is said under it, in the place of its line

    @property
    def here(self) -> bool:
        """Whether it is in Willow's window."""
        return self.card is not None and self.card.place == "here"

    @property
    def waits(self) -> bool:
        """Whether it has to be put up."""
        return self.card is not None and not self.card.place

    def ask(self, plan: Plan, cancelled: threading.Event) -> str:
        """From the desk's thread, which waits for the answer."""
        card = Card(plan, cancelled)
        post(self.came, card)
        answer = card.wait()
        post(self.goes, card)
        return answer

    def take(self, card: Card) -> None:
        """It is the one that there is now."""
        self.card = card

    def show(self, listens: bool) -> Plan:
        """In Willow's window, for a while."""
        self.card.place, self.ear, self.note = "here", listens, ""
        self.clock.later("card", WAIT, lambda: self.settle("nobody"))
        return self.card.plan

    def elsewhere(self) -> None:
        """In Gate: a window in a process of its own."""
        card = self.card
        card.place = "gate"
        threading.Thread(target=lambda: card.give(self.gate.ask(card.plan, lambda: card.over() or card.place != "gate")), daemon=True).start()

    def bring(self) -> None:
        """From Gate to Willow's window, which has come."""
        if self.card:
            self.card.place = ""

    def settle(self, answer: str) -> None:
        """The one that there is has its answer, if it had none."""
        if card := self.card:
            card.give(answer)
            self.goes(card)

    def goes(self, card: Card) -> None:
        """It was answered, or nobody waits for it any more."""
        if card is self.card:
            self.card = None
            self.clock.cancel("card")
            self.gone(card)

    def close(self) -> None:
        """Nothing is left of it."""
        if self.card:
            self.card.give("nobody")
        self.gate.close()
