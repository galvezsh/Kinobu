"""What Willow remembers of the person from one talk to the next: only what they ask it to, in a text file of theirs, a line
each, that they can read and change by hand."""

import re
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from gi.repository import GLib

from kinobu import unseen, whole
from kinobu.willow.files import launch
from kinobu.willow.settings import t, words
from kinobu.willow.tools import ASK, DO, Done, Plan, Refused, Tool, has_word, plain, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

PLACE = Path(GLib.get_user_config_dir()) / "kinobu" / "willow-memory.md"
MOST = 100                                     # lines; more would be read on every talk for nothing
LONGEST = 300                                  # characters of one
THAT = ("that", "que", "qu", "dass", "che")    # after it comes what is to be remembered
END = ","                                      # in what was heard, any sign that ends a piece of it
MARK = re.compile(r"\s*[-*•]\s+")              # what a line of a list begins with


def read() -> list[str]:
    """The file as it is, in lines; none if there is no file."""
    try:
        return PLACE.read_text(encoding="utf-8", errors="surrogateescape").splitlines()
    except FileNotFoundError:
        return []


def said(line: str) -> str:
    """What a line remembers, or "" if it is a title or a hole."""
    return "" if line.lstrip().startswith("#") else MARK.sub("", line, count=1).strip()


def lines() -> list[str]:
    """What it remembers, for the model."""
    try:
        kept = [unseen.without(said(line).encode(errors="surrogateescape").decode(errors="replace"))[:LONGEST] for line in read()]
    except OSError:
        return []
    return [line for line in kept if line][:MOST]


def write(text: list[str]) -> None:
    """The file, whole or as it was, that only the person can read. Where it is a link, what it leads to."""
    PLACE.resolve().parent.mkdir(parents=True, exist_ok=True)
    whole.write(str(PLACE), "".join(f"{line}\n" for line in text), private=True)


def show() -> None:
    """Opens the file for the person; made empty the first time."""
    if not PLACE.exists():
        write([])
    launch(PLACE.resolve().as_uri())


def theirs(desk: "Desk", text: str) -> bool:
    """True if it is the person who asks for it, in their words: their sentence says so, and every word was in it, or in their last two,
    in that order, but those that say nothing by themselves ("is", "my"). What a page or a file wants is never so, nor a "no" of the
    model's, nor one that it left out."""
    small, no, asks = ({plain(word) for some in words(name, desk.language) for word in some.split()} for name in ("small_words", "not_words", "remember_words"))
    if not has_word(desk.sentence, *words("remember_words", desk.language)):
        return False
    wanted = [plain(word) for word in re.findall(r"\w+", text)]
    for sentences in (desk.heard[-1:], desk.heard[-2:]):
        heard = [plain(word) or END for sentence in sentences for word in re.findall(r"\w+|[^\w\s'’-]", f"{sentence}.")]
        first = last = -1
        for word in wanted:
            if word not in small or word in no:        # "no" is a small word in Portuguese ("in the"), and a no in others
                if word not in heard[last + 1:]:
                    break
                last = heard.index(word, last + 1)
                first = last if first < 0 else first
        else:                                  # what they said of it, from its beginning to where it ends: "ich mag Kaffee nicht"
            while first > 0 and heard[first - 1] not in {*THAT, *asks}:
                first -= 1
            while last + 1 < len(heard) and heard[last + 1] != END:
                last += 1
            return no.isdisjoint(set(heard[max(first, 0):last + 1]) - set(wanted))
    return False


def changed(why: OSError) -> Refused:
    """It could not be written."""
    return Refused(f"The memory could not be written: {why.strerror}. Nothing was done.")


def keep(desk: "Desk", text: str) -> Plan:
    """One more line."""
    if any(plain(said(line)) == plain(text) for line in read()):
        return Plan(lambda _choice: Done("It was already kept."), level=DO, only_looks=True)

    def run(_choice: str) -> Done:
        """At the end. Full: it says so, with the file open."""
        now = read()
        if sum(bool(said(line)) for line in now) >= MOST:
            show()
            raise Refused(f"The memory is full: it has {MOST} lines. Its file is open, for the person to take some out. Nothing was kept.")
        try:
            write([*now, f"- {text}"])
        except OSError as error:
            raise changed(error) from error
        return Done("It is kept, for this talk and the next ones.", lambda: without(text))
    return plan(desk, "remember", text, run)


def without(text: str) -> str:
    """The undo of keeping: that line goes, wherever it is now."""
    now = read()
    if (line := f"- {text}") not in now:
        raise Refused("That line was changed by hand since. Nothing was touched.")
    now.remove(line)
    try:
        write(now)
    except OSError as error:
        raise changed(error) from error
    return "It is no longer kept."


def forget(desk: "Desk", text: str) -> Plan:
    """The line that is meant goes."""
    now = read()
    wanted = [plain(word) for word in re.findall(r"\w+", text) if len(word) > 2]
    tests = (lambda line: plain(said(line)) == plain(text), lambda line: all(word in plain(said(line)) for word in wanted))
    found = next((some for fits in tests if wanted and (some := [line for line in now if said(line) and fits(line)])), [])
    if len(found) != 1:
        there = "\n".join(some for line in found or now if (some := said(line))) or "(nothing)"
        raise Refused(("More than one line is that one" if found else "Nothing like that is kept") + f". There is:\n{there}\nNothing was done.")
    line = found[0]

    def run(_choice: str) -> Done:
        """Only that one."""
        there = read()
        if line not in there:
            raise Refused("That line was changed by hand meanwhile. Nothing was done.")
        place = there.index(line)
        try:
            write(there[:place] + there[place + 1:])
        except OSError as error:
            raise changed(error) from error

        def undo() -> str:
            """Where it was."""
            since = read()
            try:
                write([*since[:place], line, *since[place:]])
            except OSError as error:
                raise changed(error) from error
            return "It is kept again."
        return Done("It is forgotten.", undo)
    return plan(desk, "forget", said(line), run)


def plan(desk: "Desk", what: str, text: str, run: Callable[[str], Done]) -> Plan:
    """With no card if it is what the person said; with the exact line on one if not."""
    title = t(f"what_{what}").format(text=text)
    if theirs(desk, text):
        return Plan(run, title)
    return Plan(run, t(f"ask_{what}"), (text,), level=ASK, what=title, can_undo=True)


def remember(desk: "Desk", do: str, text: str) -> Plan:
    """Keeps a line, or takes one out."""
    text = MARK.sub("", " ".join(text.split()), count=1).lstrip("# ")
    if not text or len(text) > LONGEST:
        raise Refused(f"What is kept is one short sentence, {LONGEST} characters at most. Nothing was done.")
    try:
        return (keep if do == "keep" else forget)(desk, text)
    except OSError as error:
        raise Refused(f"The memory could not be read: {error.strerror}. Nothing was done.") from error


TOOLS = (
    Tool("remember", "Keep something about the person for the next talks, or forget it, only when they ask you to. text: one short "
         "sentence with the very words that they said. Not for something to be done at some time: that is remind.",
         takes(("do", "text"), do={"type": "string", "enum": ["keep", "forget"]}, text={"type": "string"}), DO, remember),
)
