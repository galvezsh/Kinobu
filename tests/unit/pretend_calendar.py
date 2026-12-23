"""Pretend calendars in place of GNOME's (kinobu.willow.calendars.Calendars): the same orders over a dict."""

from dataclasses import replace
from datetime import datetime, timedelta

from gi.repository import Gio, GLib

from kinobu.willow import ical
from kinobu.willow.calendars import Calendar, Time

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

    def writes(self, calendar: Calendar, _wait: int = 0) -> bool:
        """Not the birthdays."""
        self.fails(calendar)
        return calendar.uid not in self.closed

    def lost(self, calendar: Calendar, text: str) -> bool:
        """All the zones are explained."""
        self.fails(calendar)
        return False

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

    def change(self, calendar: Calendar, text: str, one: bool = False) -> None:
        """The whole of it, or one of its times, which is kept apart."""
        self.fails(calendar)
        texts = self.kept[calendar.uid][ical.value(text, "UID")]
        rid = ical.value(text, "RECURRENCE-ID") if one else ""
        texts[:] = ical.first([*(old for old in texts if ical.value(old, "RECURRENCE-ID") != rid), text])
        if calendar.uid in self.deaf:
            texts[:] = [old.replace("T100000", "T000000") for old in texts]

    def remove(self, calendar: Calendar, uid: str, rid: str = "", back: bool = False) -> None:
        """It goes, or one of its times does."""
        self.fails(calendar)
        texts = self.kept[calendar.uid][uid]
        if not rid:
            del self.kept[calendar.uid][uid]
            return
        texts[:] = [old for old in texts if ical.value(old, "RECURRENCE-ID") != rid]
        if not back:
            texts[0] = texts[0].replace("RRULE", f"EXDATE;TZID=Europe/Madrid:{rid}\r\nRRULE", 1)

    def between(self, calendar: Calendar, start: datetime, end: datetime) -> list[Time]:
        """Opens out those of each week."""
        self.fails(calendar)
        found = []
        for uid, texts in self.kept[calendar.uid].items():
            (first, whole), (last, _day) = read(texts[0], "DTSTART"), read(texts[0], "DTEND")
            apart = {ical.value(text, "RECURRENCE-ID"): text for text in texts[1:]}
            gone = [said for name, _with, said in ical.own(texts[0]) if name == "EXDATE"]
            for week in range(60 if ical.value(texts[0], "RRULE") else 1):
                at, to, text = first + timedelta(weeks=week), last + timedelta(weeks=week), texts[0]
                rid = f"{at:%Y%m%d}" if whole else f"{at:%Y%m%dT%H%M%S}"
                if rid in gone:
                    continue
                if rid in apart:
                    text = apart[rid]
                    at, to = read(text, "DTSTART")[0], read(text, "DTEND")[0]
                elif ical.value(text, "RRULE"):
                    # As GNOME gives each one: with its own hours
                    text = ical.shifted(text, timedelta(weeks=week)).replace("RRULE", f"RECURRENCE-ID;TZID=Europe/Madrid:{rid}\r\nRRULE")
                if at < end and to > start:
                    found.append(Time(calendar, uid, rid if ical.value(texts[0], "RRULE") else "", at, to, whole, text))
        return found
