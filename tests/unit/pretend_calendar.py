"""Pretend calendars in place of GNOME's (kinobu.willow.agenda.Calendars): the same orders over a dict."""

from dataclasses import replace
from datetime import datetime, timedelta

from gi.repository import Gio, GLib

from kinobu.willow import ical
from kinobu.willow.agenda import Calendar, Time

HERE = Calendar("system-calendar", "Personal", "", True)
BIRTHDAYS = Calendar("birthdays", "Birthdays", "", False)
WORK, FAMILY = Calendar("w", "work", "ana@example.org", False), Calendar("f", "family", "ana@example.org", False)
OTHER = Calendar("o", "luis@example.net", "luis@example.net", False)


def read(text: str, name: str) -> tuple[datetime, bool]:
    """A day or an hour of an appointment written by Willow, and whether it is a day."""
    said = ical.value(text, name)
    if said.endswith("Z"):
        return datetime.fromisoformat(said).astimezone().replace(tzinfo=None), False
    return datetime.fromisoformat(said), "T" not in said


class Book:
    """What there is in each calendar. `broken`: those that do not answer; `deaf`: those that say yes and keep nothing;
    `far`: those whose account is not there, and GNOME does not say it when they are written."""

    def __init__(self, *calendars: Calendar):
        """Nothing written."""
        self.calendars = {one.uid: one for one in (BIRTHDAYS, *calendars, HERE)}
        self.kept: dict[str, dict[str, list[str]]] = {uid: {} for uid in self.calendars}
        self.closed, self.broken, self.deaf, self.far = {"birthdays"}, set(), set(), set()

    def __call__(self) -> "Book":
        """As if it was made again."""
        return self

    def fails(self, calendar: Calendar) -> None:
        """One that does not answer, or is gone."""
        _there = self.calendars[calendar.uid]
        if calendar.uid in self.broken:
            raise GLib.Error.new_literal(Gio.io_error_quark(), "no", Gio.IOErrorEnum.TIMED_OUT)

    def all(self) -> list[Calendar]:
        """Every one."""
        return list(self.calendars.values())

    def hide(self, calendar: Calendar) -> None:
        """It is off in GNOME Calendar."""
        self.calendars[calendar.uid] = replace(calendar, shown=False)

    def writes(self, calendar: Calendar) -> bool:
        """Not the birthdays."""
        self.fails(calendar)
        return calendar.uid not in self.closed

    def reached(self, calendar: Calendar) -> bool:
        """With its account."""
        return calendar.uid not in self.far

    def add(self, calendar: Calendar, text: str) -> None:
        """Kept, as a server does: with lines of its own."""
        self.fails(calendar)
        if calendar.uid not in self.deaf:
            self.kept[calendar.uid][ical.value(text, "UID")] = [text.removesuffix("END:VEVENT\r\n") + "SEQUENCE:1\r\nEND:VEVENT\r\n"]

    def texts(self, calendar: Calendar, uid: str) -> list[str]:
        """What there is of it."""
        self.fails(calendar)
        return list(self.kept[calendar.uid].get(uid, ()))

    def remove(self, calendar: Calendar, uid: str) -> None:
        """It goes."""
        self.fails(calendar)
        del self.kept[calendar.uid][uid]

    def between(self, calendar: Calendar, start: datetime, end: datetime) -> list[Time]:
        """Opens out those of each week."""
        self.fails(calendar)
        found = []
        for uid, texts in self.kept[calendar.uid].items():
            (first, whole), (last, _day) = read(texts[0], "DTSTART"), read(texts[0], "DTEND")
            for week in range(60 if ical.value(texts[0], "RRULE") else 1):
                at, to = first + timedelta(weeks=week), last + timedelta(weeks=week)
                if at < end and to > start:
                    rid = f"{at:%Y%m%dT%H%M%S}" if ical.value(texts[0], "RRULE") else ""
                    found.append(Time(calendar, uid, rid, at, to, whole, texts[0]))
        return found
