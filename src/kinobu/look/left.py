"""What Kinobu left in GNOME's settings the last time that the look was put on. When it is put on again (an update, a pick in Seasons), a
setting with another value is the person's, who chose it in GNOME's own Settings: it stays, until they put another theme on."""

import json
from collections.abc import Collection
from contextlib import suppress
from pathlib import Path
from typing import Any

from kinobu import whole


class Left:
    """The settings of one look, written one by one, and what is kept of them in a file of the state folder."""

    def __init__(self, file: str, again: bool, picked: Collection[str | int] = ()) -> None:
        """`again`: the look that is in use, and not another one: only then is anything the person's. `picked`: what they have just
        chosen in Seasons goes over what they chose before in GNOME: the names of its settings, and the places in a list."""
        self.file, self.again, self.picked = file, again, set(picked)
        self.before: dict[str, Any] = {}       # nothing: a look of a Kinobu that did not write it down, and nothing is taken for theirs
        with suppress(OSError, ValueError):
            said = json.loads(Path(file).read_text(encoding="utf-8"))
            self.before = said if isinstance(said, dict) else {}
        self.now = dict(self.before)

    def theirs(self, place: Any, key: str, value: str, also: Collection[str] = ()) -> bool:
        """Whether a setting (`place`: its Gio.Settings) has something of the person's: neither what was left there nor what goes there now, nor
        what others put there by themselves (`also`)."""
        name, has = place.props.path + key, place.get_string(key)
        if not self.again or not self.before or key in self.picked or has == value or has in also:
            return False
        return has != self.before[name] if name in self.before else place.get_user_value(key) is not None

    def put(self, place: Any, key: str, value: str | None, also: Collection[str] = ()) -> str:
        """Leaves a value in a setting (None: GNOME's own), unless there is one of the person's. What it has at the end."""
        name, own = place.props.path + key, value is None
        value = place.get_default_value(key).get_string() if own else value
        if self.theirs(place, key, value, also):
            self.now.setdefault(name, value)
        else:
            place.reset(key) if own else place.set_string(key, value)
            self.now[name] = place.get_string(key)
        return place.get_string(key)

    def note(self, place: Any, key: str, value: str) -> None:
        """A setting that Kinobu's extension writes by itself: only what would go there without it."""
        self.now[place.props.path + key] = value

    def leave(self, place: Any, key: str) -> None:
        """A setting that has nothing to be put in it yet: what a new look finds there is not taken for the person's later."""
        if not self.again:
            self.now[place.props.path + key] = place.get_string(key)

    def take_back(self, place: Any, key: str) -> None:
        """What was left there by the look of before goes back to GNOME's own; anything else stays."""
        if self.before.get(place.props.path + key) == place.get_string(key):
            self.put(place, key, None)

    def each(self, name: str, there: list[str | list[str]], values: list[str]) -> list[str | list[str]]:
        """The same with a list, place by place ("": nothing to put there; two texts: one by day and another by night, which only the person
        puts): what it has to have."""
        left = self.before.get(name) if self.again else None
        left, now, notes = left if isinstance(left, list) else [], [], []
        for i, value in enumerate(values):
            has, was = there[i] if i < len(there) else "", left[i] if i < len(left) else None
            theirs = was is not None and bool(has) and has not in (was, value) and i not in self.picked
            now.append(has if theirs or not value else value)
            notes.append(was if theirs else now[i])
        self.now[name] = notes
        return now

    def save(self) -> None:
        """Written down, once all of it is in its place."""
        whole.write(self.file, json.dumps(self.now, indent=0, sort_keys=True))
