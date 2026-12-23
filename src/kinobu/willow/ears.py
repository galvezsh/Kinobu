"""What the person says, from the microphone to its text: whether it can be heard at all, and where the sentence that is under way is."""

from collections.abc import Callable
from typing import Literal

from kinobu.willow.hear import Listener, Sentence, installed, remove

MISSES = 3                                     # looks, each 0.5 s, with no microphone before it is said: PipeWire may be back


class Ears:
    """One sentence at a time. All of it in the window's thread. When they are open is not known here: `hears` says it."""

    def __init__(self, folder: str, hears: Callable[[], bool], touched: Callable[[], object], words: Callable[[str], object],
                 ended: Callable[[], object], whole: Callable[..., object]):
        """`touched`: somebody is speaking. `words`: what they have said so far. `ended`: they have stopped, or there is nothing in what the
        microphone was told to send; then it has to be told to `write`. `whole`: the text; "" without words, None if it could not be written
        down, by Handy or for what goes after it: "no_room"."""
        self.folder, self.hears, self.touched, self.said, self.ended, self.whole = folder, hears, touched, words, ended, whole
        self.listener: Listener | None = None
        self.sentence: Sentence | None = None  # what is being said, or written down
        self.at: Literal["", "sent", "written"] = ""       # "sent": on its way from the microphone; "written": whole, and Handy has it
        self.misses = 0                        # how many looks in a row found no microphone, or it went away by itself
        self.deaf = ""                         # why it cannot hear: "no_microphone" or "no_handy"

    @property
    def words(self) -> str:
        """Where what they say is (states.Now)."""
        return self.at or ("said" if self.sentence else "")

    @property
    def text(self) -> str:
        """What they have said so far, as it is in sight."""
        return self.sentence.text if self.sentence else ""

    @property
    def talking(self) -> bool:
        """Whether somebody is speaking, or there is a noise."""
        return self.listener is not None and self.listener.talking

    def level(self) -> float:
        """How loud they are."""
        return self.listener.level

    # ---- the microphone ----------------------------------------------------------------------
    def open(self, here: bool) -> None:
        """Another microphone, deaf until it is told. With nobody there (`here`) it is not even opened."""
        self.listener = Listener(self.on_piece, self.on_end, self.folder)
        if here:
            self.listener.start()

    def listen(self, on: bool, after: bool) -> None:
        """Whether it hears; `after`: only what begins from now on."""
        if self.listener:
            self.listener.listen(on, after=after)

    def shut(self) -> None:
        """The microphone is let go: GNOME shows it in use while it is open, though it is deaf."""
        if self.listener:
            self.listener.stop()
        self.unsent()

    def close(self) -> None:
        """And there is none. What Handy has already is written down all the same."""
        self.shut()
        self.listener = None

    def look(self, muted: bool | None, here: bool) -> bool:
        """What the system says of the microphone, from time to time (None: there is none), and why it cannot hear, if it cannot. True if
        it went away by itself, unplugged or with PipeWire started again: there is another one, and what was being said is not sent in part."""
        lost, unwritten = self.listener.lost, self.listener.unwritten
        self.misses = self.misses + 1 if lost and not unwritten or muted is None else 0
        if lost:
            self.shut()
            self.open(here)
        self.deaf = "no_handy" if not installed() else "no_microphone" if self.misses > MISSES else ""
        if unwritten:
            self.whole(None, "no_room")
        return lost

    # ---- the sentence ------------------------------------------------------------------------
    def on_piece(self, path: str) -> None:
        """What was said up to a pause: it is written down while they go on."""
        if self.at != "sent" and not self.hears():
            remove(path)
            return
        self.touched()
        if not self.sentence:
            self.sentence = Sentence(self.said, self.on_whole)
        self.sentence.add(path)

    def on_end(self, spoke: bool) -> None:
        """The microphone has given all of it."""
        if self.at == "sent" or self.hears():
            self.at = "written" if spoke and self.sentence else ""
            self.ended()

    def write(self, exact: bool) -> None:
        """What was said, if there is something, has no more pieces. `exact`: it is written down again whole."""
        if self.at == "written":
            self.sentence.end(exact=exact)

    def on_whole(self, text: str | None) -> None:
        """It is written."""
        self.at = ""
        self.whole(text)

    def send(self) -> None:
        """What was said so far goes, with no silence after it."""
        self.at = "sent"
        self.listener.send()

    def unsent(self) -> None:
        """What the microphone had not given yet does not come."""
        if self.at == "sent":
            self.at = ""

    def drop(self) -> None:
        """What was being said goes nowhere, and it goes on listening."""
        if self.listener:
            self.listener.drop()

    def forget(self) -> bool:
        """What was said so far is of nobody. True if there was something of it in sight."""
        sentence, self.sentence = self.sentence, None
        if sentence:
            sentence.leave()
        return bool(sentence and sentence.text)
