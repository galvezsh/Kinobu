"""The list of what Kinobu added or changed on the computer (specs/installed/): one for the computer, root's
and readable by everyone, and one for each user. The rest of system/ writes it down as it works."""

import json
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from kinobu.paths import Paths

if TYPE_CHECKING:
    from kinobu.system.files import Files

FORMAT = 1
SYSTEM, USER = "system", "user"
FIRST_TIME = ("was", "there", "made", "created", "unset")     # what was before Kinobu: only the first record says it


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


def parse(text: str) -> list[Item] | None:
    """The items of a list's text, None when it is not one this version can read."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("items"), list):
        return None
    if not all(isinstance(i, dict) and isinstance(i.get("kind"), str) and isinstance(i.get("name"), str)
               for i in data["items"]):
        return None
    return [Item.from_json(i) for i in data["items"]]


class Ledger:
    """Both lists. Closed (nothing is written down) until open()."""

    def __init__(self, files: "Files") -> None:
        """The file layer it reads and writes with."""
        self.files = files
        self.program = ""                                # the running step's program (the Runner sets it)
        self.paths: Paths | None = None
        self.version = ""
        self.writing = False
        self.lists: dict[str, dict[tuple[str, str], Item]] = {SYSTEM: {}, USER: {}}
        self.saved: dict[str, str | None] = {SYSTEM: None, USER: None}     # the text of each file
        self.broken: dict[str, str] = {}                                   # a file that could not be read
        self.forgotten: set[str] = set()
        self.silent = False

    def open(self, paths: Paths, version: str, writing: bool) -> set[str]:
        """Read both lists; the parts ("system", "user") whose list is missing or cannot be read."""
        self.paths, self.version, self.writing = paths, version, writing
        self.forgotten.clear()
        missing = set()
        for part in (SYSTEM, USER):
            self.lists[part], self.saved[part] = {}, None
            self.broken.pop(part, None)
            path = self.file(part)
            if not self.files.is_file(path):
                missing.add(part)
                continue
            text = self.files.read_text(path)
            items = parse(text)
            if items is None:
                missing.add(part)
                self.broken[part] = text
                continue
            self.lists[part] = {(i.kind, i.name): i for i in items}
            self.saved[part] = text
        return missing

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
        item = items.get((kind, name))
        if item is None:
            item = Item(kind, name, self.version, date.today().isoformat(), program=program or self.program,
                        data=dict(data))
            items[(kind, name)] = item
        else:
            item.data.update({k: v for k, v in data.items() if k not in FIRST_TIME or k not in item.data})
        return item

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

    def prune(self, gone: Callable[[Item], bool]) -> None:
        """Take off what is no longer on the computer."""
        for item in self.items():
            if gone(item):
                self.drop(item)

    def forget(self, part: str) -> None:
        """Delete a part's list and write it no more."""
        self.forgotten.add(part)
        self.lists[part], self.saved[part] = {}, None
        if self.writing and self.paths is not None:
            (self.files.remove if part == SYSTEM else self.files.remove_user)(self.file(part))

    def text(self, part: str) -> str:
        """A part's list as it is written: one item per line."""
        lines = ",\n  ".join(json.dumps(i.to_json(), ensure_ascii=False) for i in self.lists[part].values())
        return f'{{"format": {FORMAT}, "items": [{chr(10) + "  " + lines + chr(10) if lines else ""}]}}\n'

    def save(self) -> None:
        """Write what changed (the computer's list only in runs that write the system). A list that could
        not be read is kept next to the new one."""
        if self.paths is None or not self.writing:
            return
        for part in (SYSTEM, USER):
            text = self.text(part)
            empty = not self.lists[part] and self.saved[part] is None and part not in self.broken
            if part in self.forgotten or empty or text == self.saved[part] or (part == SYSTEM and not self.files.system_writes):
                continue
            mode = 0o644 if part == SYSTEM else 0o600
            if part in self.broken:
                self.files.put_lasting(f"{self.file(part)}.broken", self.broken.pop(part), mode, user=part == USER)
            self.files.put_lasting(self.file(part), text, mode, user=part == USER)
            self.saved[part] = text
