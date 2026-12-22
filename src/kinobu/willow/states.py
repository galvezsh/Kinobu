"""The moment that Willow is in, worked out of what is going on, and what the key, Esc, Delete, a sentence and closing do in each one: the
first table of specs/willow/states.md, whole."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Now:
    """What is going on. Several things can be at a time (it speaks while Claude Code goes on writing), but each part says only one, so
    that two that contradict each other cannot be written."""

    seen: Literal["open", "away", "closed"] = "open"               # its window; "away": locked or asleep, nobody sees it
    words: Literal["", "said", "sent", "written"] = ""             # the person's: being said; on their way from the microphone; Handy has them
    mic: Literal["on", "off", "muted", "none"] = "on"              # "off": it waits for the key; "none": it cannot hear
    card: bool = False                                             # its question is in the window
    speaks: bool = False
    does: Literal["", "answers", "looks", "changes"] = ""          # Claude Code: nothing; the answer; a tool that only looks; one that changes something


def moment(now: Now) -> str:
    """The row of the table. What weighs more goes first: this is the only place that says it."""
    if now.seen == "closed":
        return "closed"
    if now.card:
        return "asking"
    if now.does == "changes":
        return "doing"
    if now.words in ("sent", "written"):
        return "writing"
    if now.speaks:
        return "speaking"
    if now.does:
        return "looking" if now.does == "looks" else "thinking"
    if now.seen == "away" or now.mic in ("off", "none"):
        return "paused"
    return "muted" if now.mic == "muted" else "listening"


@dataclass(frozen=True)
class Step:
    """What is done (a method of the talk, or "" for nothing) and the moment that comes."""

    do: str
    then: str


REST = ("listening", "paused", "muted")        # nothing under way: with nobody speaking, it closes by itself
# Esc always closes: what was under way is left there. The cross, "close", lets it end and tell
CLOSE, GIVE_UP = Step("close", "closed"), Step("give_up", "closed")
STOP = {"key": Step("stop", "listening"), "esc": GIVE_UP, "close": CLOSE}

# moment → what happens → what is done. What is not here does nothing; with no "sentence", it is deaf
TABLE: dict[str, dict[str, Step]] = {
    "closed": {"key": Step("open", "listening")},
    "listening": {"key": Step("", "listening"), "esc": CLOSE, "erase": Step("drop", "listening"), "sentence": Step("", "writing"),
                  "close": CLOSE},
    "talking": {"key": Step("send", "writing"), "esc": CLOSE, "erase": Step("drop", "listening"), "sentence": Step("", "writing"),
                "close": CLOSE},               # listening, and the person is speaking, or there is a noise
    "paused": {"key": Step("", "listening"), "esc": CLOSE, "close": CLOSE},
    "muted": {"key": Step("", "muted"), "esc": CLOSE, "close": CLOSE},
    "writing": STOP,                           # writing down what was said
    "thinking": STOP,
    "looking": STOP,                           # a tool that only looks
    "doing": {"key": Step("", "doing"), "esc": CLOSE, "close": CLOSE},   # a tool that changes something: it is not left halfway
    "speaking": STOP,
    "asking": {"key": Step("answer_card", "asking"), "esc": GIVE_UP, "erase": Step("drop", "asking"), "sentence": Step("answer_card", "asking"),
               "close": CLOSE},                # its own card
}

TAKES_ESC = tuple(moment for moment in TABLE if moment != "closed")    # Esc is Willow's, whatever window has the keyboard
STOPS = tuple(moment for moment, steps in TABLE.items() if steps.get("key", Step("", "")).do == "stop")    # the button to stop is there


def next(moment: str, event: str, muted: bool = False) -> Step:
    """What "key", "esc", "erase", "sentence" or "close" do now ("erase", only with words in sight). Muted, where it would listen it
    says so instead."""
    step = TABLE[moment].get(event, Step("", moment))
    return Step(step.do, "muted") if muted and step.then == "listening" else step
