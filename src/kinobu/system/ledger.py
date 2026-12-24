"""The list of what Kinobu added or changed on the computer (specs/installed/): one for the computer, root's
and readable by everyone, and one for each user. The rest of system/ writes it down as it works."""

import json
import signal
import threading
from collections.abc import Callable, Collection, Iterable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from kinobu.errors import KinobuError
from kinobu.paths import Paths

if TYPE_CHECKING:
    from kinobu.system.files import Files

FORMAT = 1
SYSTEM, USER = "system", "user"
FIRST_TIME = ("was", "there", "made", "created", "unset")     # what was before Kinobu: only the first record says it
OUT = "out"                                                   # what somebody else took out: "kind:name" of what it was
# What each list may hold. Any program of the person's can write in theirs, and a run with administrator rights does
# what the lists say: nothing in it that is of the whole computer counts
KINDS = {
    SYSTEM: {"file", "tree", "link", "apt", "snap", "driver", "gone", "group", "tool", "unit", OUT},
    USER: {"file", "tree", "link", "block", "json", "setting", "extension", "choice", "tool", "unit", OUT},
}
SCOPES = {SYSTEM: ("system", "global"), USER: ("user",)}      # of the units in each
FOR_ALL = ("ollama",)                                         # the tools that are for the whole computer
BROUGHT = ("apt", "snap", "tool", "extension")                # programs themselves; the rest of a program is what it lives on
SHAPES = {**dict.fromkeys(("version", "date", "program", "made", "sha256", "target", "begin", "end"), str),
          **dict.fromkeys(("sure", "there", "created", "unset", "look"), bool), "keys": dict, "added": list, "taken": list}


@dataclass
class Item:
    """One thing Kinobu added or changed; an item is found by its kind and its name."""

    kind: str
    name: str
    version: str = ""                    # the Kinobu that first added it
    date: str = ""                       # that day; "" when the list was rebuilt
    sure: bool = True                    # False: it may have been there before Kinobu
    program: str = ""                    # the program it belongs to
    data: dict = field(default_factory=dict)      # what its kind needs besides (flat in the JSON)

    def taken_out(self) -> "Item":
        """What the list keeps of it once somebody else has taken it out."""
        return replace(self, kind=OUT, name=f"{self.kind}:{self.name}")

    def before(self) -> "Item":
        """What it was before somebody took it out."""
        kind, _, name = self.name.partition(":")
        return replace(self, kind=kind, name=name)

    def to_json(self) -> dict:
        """The item as it is written."""
        return {"kind": self.kind, "name": self.name, "version": self.version, "date": self.date, "sure": self.sure,
                "program": self.program, **self.data}

    @classmethod
    def from_json(cls, raw: dict) -> "Item":
        """An item read from the list; kinds and data this version does not know are kept as they are."""
        known = {key: raw[key] for key in ("version", "date", "sure", "program") if key in raw}
        data = {key: value for key, value in raw.items() if key not in ("kind", "name", *known)}
        return cls(raw["kind"], raw["name"], **known, data=data)


def belongs(item: Item, part: str) -> bool:
    """True for what a list may hold; a kind that this version does not know is a newer one's, and it is kept."""
    if item.kind not in KINDS[SYSTEM] | KINDS[USER]:
        return True
    if item.kind not in KINDS[part] or any(not isinstance(value, SHAPES.get(key, object))
                                           for key, value in item.to_json().items()):
        return False
    match item.kind:
        case "unit":
            scope, _, unit = item.name.partition(":")
            return scope in SCOPES[part] and bool(unit) and not unit.startswith("-")
        case "tool":
            return (item.name in FOR_ALL) == (part == SYSTEM)
        case "block":
            return bool(item.data.get("begin") and item.data.get("end"))
        case "group":
            return ":" in item.name.strip("-:")
    return True


@contextmanager
def uncut() -> Iterator[None]:
    """While the list is written, a Ctrl+C or the end of the session waits: the second one of an impatient hand would lose
    what was done. They are only noted, because another thread may take what this one does not, and also held, for the commands
    that write it."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    came: list[int] = []
    handlers: dict[int, object] = {}
    held = signal.pthread_sigmask(signal.SIG_BLOCK, (signal.SIGINT, signal.SIGHUP, signal.SIGTERM))
    try:
        for number in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            if signal.getsignal(number) not in (signal.SIG_IGN, None):
                handlers[number] = signal.signal(number, lambda number, _frame: came.append(number))
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, held)
        for number, handler in handlers.items():
            signal.signal(number, handler)
        if came:
            signal.raise_signal(came[0])


def merge(entry: dict, before: list, after: list) -> None:
    """Note in entry["added"] and entry["taken"] what a write to a list shared with the user did: only
    Kinobu's own additions and removals, whatever the user changed between two writes."""
    new = [item for item in after if item not in before]
    lost = [item for item in before if item not in after]
    added, taken = entry.get("added", []), entry.get("taken", [])
    entry["added"] = once([i for i in added if i not in lost] + [i for i in new if i not in taken])
    entry["taken"] = once([i for i in taken if i not in new] + [i for i in lost if i not in added])


def once(items: Iterable) -> list:
    """The items without repeats, in order (they may be JSON objects)."""
    out: list = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


def parse(text: str) -> tuple[list[Item], str] | None:
    """The items of a list's text and the run that is writing it (Ledger.begin), None when this version cannot read it."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("items"), list):
        return None
    if not all(isinstance(i, dict) and isinstance(i.get("kind"), str) and isinstance(i.get("name"), str)
               for i in data["items"]):
        return None
    return [Item.from_json(i) for i in data["items"]], str(data.get("running", ""))


class Ledger:
    """Both lists. Closed (nothing is written down) until open()."""

    def __init__(self, files: "Files") -> None:
        """The file layer it reads and writes with."""
        self.files = files
        self.program = ""                                # the running step's program (the Runner sets it)
        self.paths: Paths | None = None
        self.version = ""
        self.older, self.first = "", False               # see `number`
        self.writing = False
        self.lists: dict[str, dict[tuple[str, str], Item]] = {SYSTEM: {}, USER: {}}
        self.saved: dict[str, str | None] = {SYSTEM: None, USER: None}     # the text of each file
        self.broken: set[str] = set()                                      # a file that could not be read
        self.running = ""                                                  # this run, while it works
        self.cut: dict[str, str] = {}                                      # a run that did not end, by the part it was writing
        self.forgotten: set[str] = set()
        self.silent = False

    def open(self, paths: Paths, version: str, writing: bool) -> set[str]:
        """Read both lists; the parts ("system", "user") whose list is missing or cannot be read."""
        self.paths, self.version, self.writing, self.running = paths, version, writing, ""
        self.forgotten.clear()
        self.broken.clear()
        self.cut.clear()
        missing = set()
        for part in (SYSTEM, USER):
            self.lists[part], self.saved[part] = {}, None
            path = self.file(part)
            if not self.files.is_file(path):
                missing.add(part)
                continue
            text = self.files.read_text(path)
            found = parse(text)
            if found is None:
                missing.add(part)
                self.broken.add(part)
                continue
            items, running = found
            self.lists[part] = {(i.kind, i.name): i for i in items if belongs(i, part)}
            self.saved[part] = text
            if running:
                self.cut[part] = running
        return missing

    def begin(self, run: str) -> None:
        """A run starts: the lists say so on the disk until end(). One that dies in between (a power cut) may have done
        something that is in no list, and the next one looks for it (adopt.py)."""
        self.running = run
        self.save()

    def end(self) -> None:
        """The run ended by itself, well or not: what it did is in the lists. If that cannot be written, the next one looks."""
        self.running = ""
        with suppress(OSError, KinobuError):
            self.save()

    def file(self, part: str) -> Path:
        """Where a part's list is."""
        return self.paths.system_list if part == SYSTEM else self.paths.user_list

    def keeps(self, path: str | Path) -> bool:
        """True when a change to this path is written down: not inside Kinobu's own folders, which go whole."""
        return self.paths is not None and not self.paths.own(path)

    def record(self, kind: str, name: str, *, user: bool, program: str = "", **data) -> Item | None:
        """Write a thing down. One that is there already keeps its version, its date, its program and
        what was before Kinobu; the rest of its data is the new one. The program is the running step's unless one
        is given. None while the list is closed or quiet."""
        if self.paths is None or self.silent:
            return None
        items = self.lists[USER if user else SYSTEM]
        out = items.pop((OUT, f"{kind}:{name}"), None)
        item = items.get((kind, name))
        if item is None:
            whose = program or self.program
            version = out.version if out else self.number(kind, whose, user)
            item = Item(kind, name, version, date.today().isoformat(), program=whose, data=dict(data))
            items[(kind, name)] = item
        else:
            item.data.update({k: v for k, v in data.items() if k not in FIRST_TIME or k not in item.data})
        return item

    def number(self, kind: str, program: str, user: bool) -> str:
        """The version that a new thing is written down with: this one. With an `older` one to go back to, that takes out all that has a
        number above its own (rollback.by_number), it is that one's for what the person would lose: what a program lives on (its source,
        its door, its service), and the whole part of a user who begins with this version."""
        return self.older if self.older and (user and self.first or program and kind not in BROUGHT) else self.version

    @contextmanager
    def quiet(self) -> Iterator[None]:
        """While something is put back as it was: nothing is written down."""
        self.silent = True
        try:
            yield
        finally:
            self.silent = False

    def part(self, item: Item) -> str:
        """The list an item is in."""
        return USER if (item.kind, item.name) in self.lists[USER] else SYSTEM

    @contextmanager
    def announced(self, kind: str, names: Iterable[str], *, user: bool, arrived: Callable[[str], bool],
                  program: Callable[[str], str] = lambda name: "", **data) -> Iterator[None]:
        """Around a command that brings these: they are written down, on the disk, before it starts, because a run cut
        halfway must know them; the ones that are not there after all go."""
        new = [self.record(kind, name, user=user, program=program(name), **data) for name in names]
        self.save()
        try:
            yield
        finally:
            for item in new:
                if item is not None and not arrived(item.name):
                    self.drop(item)

    def find(self, kind: str, name: str) -> Item | None:
        """An item of either list."""
        return self.lists[SYSTEM].get((kind, name)) or self.lists[USER].get((kind, name))

    def items(self, *kinds: str) -> list[Item]:
        """The items of these kinds (all when none is named), the computer's first, in the order they came."""
        return [i for part in (SYSTEM, USER) for i in self.lists[part].values() if not kinds or i.kind in kinds]

    def drop(self, item: Item) -> None:
        """Take an item off."""
        for items in self.lists.values():
            if items.get((item.kind, item.name)) is item:
                del items[(item.kind, item.name)]

    def prune(self, gone: Callable[[Item], bool], ended: Collection[str] = ()) -> None:
        """Take off what is no longer on the computer. It was not Kinobu, which takes it off as it does it: the list keeps that
        somebody took it out, until it is there again. After a run that was cut nobody knows who it was, and what had `ended` (its
        names) nobody took out."""
        for item in self.items():
            if gone(item):
                part = self.part(item)
                self.drop(item)
                if item.kind != OUT and part not in self.cut and item.name not in ended:
                    out = item.taken_out()
                    self.lists[part][(OUT, out.name)] = out

    def undone(self, kind: str, name: object) -> bool:
        """True when somebody took this out, or changed it, after Kinobu did it."""
        return self.find(OUT, f"{kind}:{name}") is not None

    def forget(self, part: str) -> None:
        """Delete a part's list and write it no more."""
        self.forgotten.add(part)
        self.lists[part], self.saved[part] = {}, None
        if self.writing and self.paths is not None:
            (self.files.remove if part == SYSTEM else self.files.remove_user)(self.file(part))

    def text(self, part: str) -> str:
        """A part's list as it is written: one item per line."""
        lines = ",\n  ".join(json.dumps(i.to_json(), ensure_ascii=False) for i in self.lists[part].values())
        running = f'"running": {json.dumps(self.running)}, ' if self.running else ""
        return f'{{"format": {FORMAT}, {running}"items": [{chr(10) + "  " + lines + chr(10) if lines else ""}]}}\n'

    def save(self) -> None:
        """Write what changed (the computer's list only in runs that write the system). A list that could
        not be read is kept next to the new one."""
        if self.paths is None or not self.writing:
            return
        with uncut():
            for part in (SYSTEM, USER):
                text = self.text(part)
                empty = not self.lists[part] and self.saved[part] is None and part not in self.broken and not self.running
                if part in self.forgotten or empty or text == self.saved[part] or (part == SYSTEM and not self.files.system_writes):
                    continue
                if part in self.broken:
                    self.files.set_aside(self.file(part), f"{self.file(part)}.broken", user=part == USER)
                    self.broken.discard(part)
                self.files.put_lasting(self.file(part), text, 0o644 if part == SYSTEM else 0o600, user=part == USER)
                self.saved[part] = text
