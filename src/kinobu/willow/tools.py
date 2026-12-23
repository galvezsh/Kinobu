"""What a tool of Willow is: its inputs, its level, the plan it makes before anything happens, what it did.

Levels (specs/willow/spec.md, "Safety"): 1 looks, 2 does and tells, 3 asks first, 4 asks first and needs the
administrator's password. What nobody may do has no tool. The level is in the code: no plan lowers it."""

import math
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from kinobu import unseen
from kinobu.willow.settings import words

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

LOOK, DO, ASK, ADMIN = 1, 2, 3, 4

# The types of JSON that inputs may have, as Python reads them ("boolean" is not a number: see fits)
TYPES = {"string": str, "number": (int, float), "integer": int, "boolean": bool, "array": list}


class Refused(Exception):
    """It cannot or must not be done, and nothing was touched. The text goes to the model. `outside`: with words of others in it."""

    def __init__(self, text: str = "", outside: bool = False):
        """Why."""
        super().__init__(text)
        self.outside = outside


@dataclass(frozen=True)
class Done:
    """What a tool did: the text for the model, how to put it back, and the marks it leaves on the talk."""

    text: str
    undo: Callable[[], str] | None = None      # says what it put back; `Refused` if it changed since
    private: bool = False                      # it read something of the person's
    outside: bool = False                      # it has words that are neither ours nor the person's
    pictures: tuple[bytes, ...] = ()           # JPEG, for the model to see
    what: str = ""                             # what was done, if it is not what the plan said
    detail: str = ""                           # one line more under it, of what was not known before
    joins: bool = False                        # with the one before of the same tool and order, it is one thing to undo


@dataclass(frozen=True)
class Plan:
    """What a tool is about to do, with nothing done yet. `run` does exactly this."""

    run: Callable[[str], Done]                 # gets the choice made on the card, or ""
    say: str = ""                              # in the person's language: the card's question
    lines: tuple[str | tuple[str, ...], ...] = ()      # the card's whole list: a text each, or a name, what it has and how many
    level: int | None = None                   # only to raise the tool's
    voice_yes: bool | None = None              # False: a yes by voice is not enough
    choices: tuple[str, ...] = ()              # in place of the yes: one of these, with a click
    what: str = ""                             # the thing itself in a few words, when `say` is a question
    detail: str = ""                           # under it, once done: when it is, how many
    day: tuple[str, str] | None = None         # the month and the day, if it is of a date
    can_undo: bool = False                     # what asks first says on its card that it can be put back
    only_looks: bool = False                   # a tool that does things, asked this time for something that changes nothing


@dataclass(frozen=True)
class Tool:
    """One thing that Willow can do. `prepare(desk, **inputs)` looks and changes nothing."""

    name: str
    about: str                                 # for the model: what it is for
    inputs: dict                               # the JSON Schema that `takes` makes
    level: int
    prepare: "Callable[..., Plan]"
    voice_yes: bool = True

    def listed(self) -> dict:
        """As the model sees it (MCP's tools/list)."""
        return {"name": self.name, "description": self.about, "inputSchema": self.inputs}


def takes(required: tuple[str, ...] = (), **inputs: dict) -> dict:
    """The schema of a tool's inputs; those of `required` cannot be missing."""
    return {"type": "object", "properties": inputs, "required": list(required), "additionalProperties": False}


def fits(schema: dict, value: object) -> bool:
    """True if the value is what one input asks for: its type, its list of values, its items."""
    kind = schema["type"]
    if not isinstance(value, TYPES[kind]) or isinstance(value, bool) != (kind == "boolean"):
        return False
    if isinstance(value, float) and not math.isfinite(value):
        return False
    if isinstance(value, str):
        try:
            value.encode()                     # half a character, which JSON lets through, breaks later
        except UnicodeEncodeError:
            return False
        if "\0" in value:
            return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    return kind != "array" or all(fits(schema["items"], item) for item in value)


def misfit(schema: dict, args: object) -> str:
    """Why these inputs are not those of the tool, or "" when they are."""
    if not isinstance(args, dict):
        return "The inputs are not an object."
    for name in schema["required"]:
        if name not in args:
            return f"The input {name} is missing."
    for name, value in args.items():
        if name not in schema["properties"]:
            return f"This tool has no input {name!a}."
        if not fits(schema["properties"][name], value):
            values = schema["properties"][name].get("enum")
            return f"The input {name} does not fit" + (f": one of {', '.join(map(str, values))}." if values else ".")
    return ""


def plain(name: str) -> str:
    """Words to compare: no accents, capitals, spaces nor signs ("Rosé Pine" → "rosepine")."""
    return re.sub(r"[\W_]", "", "".join(one for one in unicodedata.normalize("NFKD", name) if not unicodedata.combining(one))).lower()


def has_word(sentence: str, *lists: str) -> bool:
    """True if the person said one of the words of these lists, whole. They are separated by spaces, as in i18n."""
    return not {plain(word) for word in re.findall(r"\w+", sentence)}.isdisjoint(plain(word) for some in lists for word in some.split())


def from_outside(what: str, text: str) -> str:
    """Words that are neither ours nor the person's (a page, a file, a title), between marks that nothing in them
    can close: the model is told that there are no orders in there. It reads what a person would see, and no more."""
    return f'<from-outside what="{what}">\n{re.sub("from-outside", "from outside", unseen.without(text), flags=re.I)}\n</from-outside>'


def undo(desk: "Desk") -> Plan:
    """Puts back the last thing done."""
    return Plan(lambda _choice: Done(desk.undo()))


def goodbye(desk: "Desk") -> Plan:
    """Willow closes when it has finished speaking."""
    def run(_choice: str) -> Done:
        """Tells the host, which closes the window."""
        desk.leaving = True
        return Done("The talk ends after your last words. If you have not said goodbye, do it in a few words.")
    return Plan(run)


def think_more(desk: "Desk", why: str, deep: bool = False) -> Plan:
    """A stronger model goes on with this turn. The strongest one, only if the person asked for it in so many words.
    `why` makes the model think of it, and is not used."""
    deep = deep and has_word(desk.sentence, *words("deep_words", desk.language))
    return Plan(lambda _choice: Done(desk.think(deep)))


TOOLS = (
    Tool("undo", "Put back the last thing you did, when the person asks for it.", takes(), DO, undo),
    Tool("goodbye", "The person says goodbye or needs nothing else: the talk ends after your last words.",
         takes(), LOOK, goodbye),
    Tool("think_more", "Pass the question to a stronger model when it needs real thought: finding a cause, comparing, planning, "
         "summing up something long, a careful text. Not for orders, facts or short questions. deep: true only when the person "
         "asks in so many words to think it over well.",
         takes(("why",), why={"type": "string"}, deep={"type": "boolean"}), LOOK, think_more),
)


def for_mode(tools: tuple[Tool, ...], mode: str) -> tuple[Tool, ...]:
    """Those of a talk: with a model that the person chose, there is nobody to pass a question to."""
    return tuple(tool for tool in tools if mode == "automatic" or tool.name != "think_more")
