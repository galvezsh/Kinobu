"""The last thing done that can be undone, which is in sight with its button, and what came of it."""

import threading
from collections.abc import Callable, Iterable

from kinobu.willow.desk import Deed, Desk
from kinobu.willow.loop import post


class Shown:
    """One at a time: the last one of this turn, until it is undone by voice. All in the window's thread but the undoing."""

    def __init__(self, tell: Callable[[Deed | None, str], object], changed: Callable[[], object]):
        """`tell` gets which one is in sight now, or None, and what came of its undo; `changed`: it has come, whichever it was of."""
        self.tell, self.changed = tell, changed
        self.deed: Deed | None = None
        self.came = ""                         # of its button: "undoing", and then what the desk says
        self.seen: set[Deed] = set()           # those that were already shown, or are of another turn
        self.before: set[Deed] = set()         # what was already done when this turn began
        self.by_hand: list[str] = []           # the tools whose things were undone with the button, for the model to know

    def begin(self, deeds: Iterable[Deed]) -> None:
        """A new turn. `deeds`: all that was done up to now."""
        self.seen, self.before = set(deeds), set(deeds)
        self.deed, self.came = None, ""
        self.tell(None, "")

    def clear(self) -> None:
        """Another talk: nothing was done."""
        self.by_hand = []
        self.begin(())

    def look(self, deeds: tuple[Deed, ...]) -> None:
        """What there is done now: a new one comes in sight, and one that was undone by voice goes."""
        new = next((deed for deed in reversed(deeds) if deed.undo and deed not in self.seen), None)
        if new or self.deed and not self.came and self.deed not in deeds:
            self.seen.update(deeds)
            self.deed, self.came = new, ""
            self.tell(new, "")

    def more(self, deeds: Iterable[Deed]) -> bool:
        """Whether something was done, or undone, in this turn."""
        return set(deeds) != self.before

    def take_back(self, desk: Desk) -> bool:
        """Its button, once. It may take a while, so it is done apart, and seen as anything that is being done."""
        deed = self.deed
        if deed is None or self.came:
            return False
        self.came = "undoing"

        def work() -> None:
            """From a thread of its own."""
            post(self.taken_back, deed, desk.take_back(deed))
        threading.Thread(target=work, daemon=True).start()
        return True

    def taken_back(self, deed: Deed, came: str) -> None:
        """What came of it is seen in its place, if it is still there."""
        if came == "undone" and deed in self.seen:
            self.by_hand.append(deed.name)
        if deed is self.deed:
            self.came = came
            self.tell(deed, came)
        self.changed()

    def told(self) -> list[str]:
        """What was undone with the button and the model does not know, once."""
        names, self.by_hand = self.by_hand, []
        return names
