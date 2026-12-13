"""What the key, Esc, a sentence and closing do in each moment: the first table of specs/willow/states.md, whole.

Those of Claude Code's cards ("their_…", "dictat…") are not reached until it has a voice here (T19a on)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    """What is done (a method of the talk, or "" for nothing) and the moment that comes."""

    do: str
    then: str


REST = ("listening", "paused", "muted")        # nothing under way: with nobody speaking, it closes by itself
# Esc is Willow's here whatever window has the keyboard; at any other moment, of the window in front. Never at a card of
# Claude Code that came by itself
TAKES_ESC = ("listening", "asking", "dictating", "dictated")
CLOSE = Step("close", "closed")
STOP = {"key": Step("stop", "listening"), "esc": Step("stop", "paused"), "close": CLOSE}

# moment → what happens → what is done. What is not here does nothing; with no "sentence", it is deaf
TABLE: dict[str, dict[str, Step]] = {
    "closed": {"key": Step("open", "listening")},
    "listening": {"key": Step("", "listening"), "esc": CLOSE, "sentence": Step("", "writing"), "close": CLOSE},
    "talking": {"key": Step("send", "writing"), "esc": Step("drop", "listening"), "sentence": Step("", "writing"),
                "close": CLOSE},               # listening, and the person is speaking
    "paused": {"key": Step("", "listening"), "esc": CLOSE, "close": CLOSE},
    "muted": {"key": Step("", "muted"), "esc": CLOSE, "close": CLOSE},
    "writing": STOP,                           # writing down what was said
    "thinking": STOP,
    "looking": STOP,                           # a tool that only looks
    "doing": {"key": Step("", "doing"), "esc": Step("", "doing"), "close": CLOSE},   # a tool that changes something
    "speaking": {"key": Step("stop", "listening"), "esc": Step("hush", "paused"), "close": CLOSE},
    "asking": {"key": Step("answer_card", "asking"), "esc": Step("refuse", "thinking"), "sentence": Step("answer_card", "asking"),
               "close": CLOSE},                # its own card
    "their_question": {"key": Step("answer_them", "their_question"), "esc": Step("leave_them", "closed"),
                       "sentence": Step("answer_them", "their_question"), "close": Step("leave_them", "closed")},
    "their_end": {"key": Step("dictate", "dictating"), "esc": Step("leave_them", "closed"), "close": Step("leave_them", "closed")},
    "dictating": {"key": Step("write_last", "dictated"), "esc": Step("drop", "their_end"), "close": Step("drop", "closed")},
    "dictated": {"key": Step("send_them", "closed"), "esc": Step("drop", "their_end"), "close": Step("drop", "closed")},
}


def next(moment: str, event: str, muted: bool = False) -> Step:
    """What "key", "esc", "sentence" or "close" do now. Muted, where it would listen it says so instead."""
    step = TABLE[moment].get(event, Step("", moment))
    return Step(step.do, "muted") if muted and step.then == "listening" else step
