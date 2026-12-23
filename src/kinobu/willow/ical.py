"""The text of an appointment (iCalendar, RFC 5545): written, and read. No library in it, so it is tested alone.

Hours are datetimes of this computer with no zone; in the text each one goes with its own (`TZID`)."""

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

MORNING = 9 * 60                               # minutes of the day when the notice of an all-day one comes
WEEK = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
RULES = {"daily": "FREQ=DAILY", "weekdays": f"FREQ=WEEKLY;BYDAY={','.join(WEEK[:5])}", "weekly": "FREQ=WEEKLY",
         "two_weeks": "FREQ=WEEKLY;INTERVAL=2", "monthly": "FREQ=MONTHLY", "yearly": "FREQ=YEARLY"}
# What a person would change of an appointment: the rest is the server's
OURS = ("SUMMARY", "DTSTART", "DTEND", "DURATION", "RRULE", "EXDATE", "LOCATION", "DESCRIPTION")


def utc(when: datetime) -> str:
    """An hour of this computer, in UTC."""
    return when.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def stamp(name: str, when: datetime, all_day: bool, zone: str) -> str:
    """A line with a day or an hour. With no known zone, in UTC."""
    if all_day:
        return f"{name};VALUE=DATE:{when:%Y%m%d}"
    return f"{name};TZID={zone}:{when:%Y%m%dT%H%M%S}" if zone else f"{name}:{utc(when)}"


def escaped(text: str) -> str:
    """Words of the person inside a line, which cannot begin another one."""
    return re.sub(r"([\\;,])", r"\\\1", " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", text).split()))


def plainly(value: str) -> str:
    """The words of a line, as they are read."""
    return " ".join(re.sub(r"\\(.)", lambda m: " " if m.group(1) in "nN" else m.group(1), value).split())


def rule(repeats: str, until: datetime | None, all_day: bool) -> str:
    """How it is repeated; `until`: its last day, included."""
    if not until:
        return RULES[repeats]
    return f"{RULES[repeats]};UNTIL={f'{until:%Y%m%d}' if all_day else utc(until.replace(hour=23, minute=59, second=59))}"


def notice_line(notice: int, all_day: bool) -> str:
    """Minutes before its hour, or before nine in the morning of its day."""
    after = (MORNING if all_day else 0) - notice
    return f"TRIGGER;RELATED=START:{'-' if after < 0 else ''}PT{abs(after)}M"


def new(uid: str, title: str, start: datetime, end: datetime, all_day: bool = False, zone: str = "", repeated: str = "",
        notice: int | None = 0, place: str = "") -> str:
    """A whole appointment. `repeated`: what `rule` gives; `notice`: minutes before, or None for no notice."""
    words = escaped(title)
    lines = ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{utc(datetime.now())}", stamp("DTSTART", start, all_day, zone),
             stamp("DTEND", end, all_day, zone), f"SUMMARY:{words}"]
    if place:
        lines.append(f"LOCATION:{escaped(place)}")
    if repeated:
        lines.append(f"RRULE:{repeated}")
    if notice is not None:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{words}", notice_line(notice, all_day), "END:VALARM"]
    return "\r\n".join((*lines, "END:VEVENT", ""))


def lines(text: str) -> list[str]:
    """Its lines, whole. Only those that end as its rules say: what is pasted from a page may have other signs of a new line inside."""
    return re.split(r"\r?\n", re.sub(r"\r?\n[ \t]", "", text).rstrip("\r\n"))


def edited(text: str, change: Callable[[str, str, str], str | None]) -> str:
    """The same text with each of its own lines as `change(name, what goes with it, value)` gives it, and without those
    that come back as None. Its notices stay as they are."""
    kept, inside = [], 0
    for line in lines(text):
        m = re.match(r'([A-Za-z0-9-]+)((?:;(?:[^":;]|"[^"]*")*)*):(.*)', line)
        name = m.group(1).upper() if m else ""
        inside += (name == "BEGIN") - (name == "END")
        new = change(name, m.group(2), m.group(3)) if inside == 1 and name not in ("", "BEGIN", "END") else line
        if new is not None:
            kept.append(new)
    return "\r\n".join((*kept, ""))


def own(text: str) -> list[tuple[str, str, str]]:
    """Its lines, whole: (name, what goes with it, value). Not those of its notices."""
    found: list[tuple[str, str, str]] = []
    edited(text, lambda *line: found.append(line))
    return found


def value(text: str, name: str) -> str:
    """What the first line of that name says, or ""."""
    return next((said for one, _with, said in own(text) if one == name), "")


def words(text: str, name: str) -> str:
    """The same, as a person reads it."""
    return plainly(value(text, name))


def guests(text: str) -> bool:
    """True if there is anybody else in it: then it is theirs too."""
    return any(name in ("ATTENDEE", "ORGANIZER") for name, _with, _said in own(text))


def gist(texts: list[str]) -> list[list[tuple[str, str]]]:
    """What a person would change of an appointment and of its times apart, to see if somebody did. How each server
    writes a zone, or an empty line, is not a change."""
    return sorted(sorted((name, plainly(said)) for name, _with, said in own(text) if name in OURS and said) for text in texts)


def last(start: datetime, days: int) -> datetime:
    """The day after the last one of something that takes whole days."""
    return start + timedelta(days=days)


def zone_name(text: str, name: str) -> str:
    """The name of the zone that goes with an hour of it, as it is written, or ""."""
    given = next((given for one, given, _said in own(text) if one == name), "")
    m = re.search(r';TZID=(?:"([^"]*)"|([^;]*))', given)
    return (m.group(1) or m.group(2) or "") if m else ""


# --- An appointment that changes: whatever is not changed stays as it was written, its zone above all ------------------
def zone_of(given: str) -> ZoneInfo | None:
    """The zone that goes with an hour, if it is one of those that are known by their place. Evolution writes a path
    before it; others have names of their own."""
    m = re.search(r'TZID="?[^";]*?([A-Z][A-Za-z_]+(?:/[A-Za-z0-9_+-]+)+)(?=[";]|$)', given)
    try:
        return ZoneInfo(m.group(1)) if m else None
    except (OSError, ValueError, KeyError):    # KeyError: it is written as one, and there is no such place
        return None


def again(name: str, given: str, said: str, at: datetime, was: datetime) -> str:
    """A line with another hour, in the zone that it had. `at` and `was`: the new one and the old one in this computer's.
    In a zone that nobody knows, it is moved as much as it is here."""
    if "T" not in said:
        return f"{name}{given}:{at:%Y%m%d}"
    if said.endswith("Z"):
        return f"{name}{given}:{utc(at)}"
    there = zone_of(given)
    hour = at.astimezone(there) if there else datetime.fromisoformat(said) + (at - was)
    return f"{name}{given}:{hour:%Y%m%dT%H%M%S}"


def moved(text: str, was: tuple[datetime, datetime], to: tuple[datetime, datetime]) -> str:
    """With another beginning and another end. One that says how long it is, instead of its end, keeps it."""
    hours = {"DTSTART": (to[0], was[0]), "DTEND": (to[1], was[1])}
    return edited(text, lambda name, given, said: again(name, given, said, *hours[name]) if name in hours else f"{name}{given}:{said}")


def shifted(text: str, by: timedelta) -> str:
    """A repeated one with all its times moved as much: its first one, those that were taken out, and its last day."""
    def after(one: str) -> str:
        """A day or an hour, later."""
        at = datetime.fromisoformat(one.removesuffix("Z")) + by
        return f"{at:%Y%m%dT%H%M%S}{'Z' * one.endswith('Z')}" if "T" in one else f"{at:%Y%m%d}"

    def change(name: str, given: str, said: str) -> str:
        """Each line with days in it."""
        if name in ("DTSTART", "DTEND", "EXDATE", "RDATE"):
            said = ",".join("/".join(after(part) if re.match(r"\d", part) else part for part in one.split("/")) for one in said.split(","))
        elif name == "RRULE":
            said = re.sub(r"(?<=UNTIL=)[0-9TZ]+", lambda m: after(m.group()), said)
        return f"{name}{given}:{said}"
    return edited(text, change)


def renamed(text: str, title: str) -> str:
    """With another title."""
    if not any(name == "SUMMARY" for name, _given, _said in own(text)):      # it had none
        text = re.sub(r"(?m)^BEGIN:VEVENT\r?$", "BEGIN:VEVENT\r\nSUMMARY:", text, count=1)
    return edited(text, lambda name, given, said: f"SUMMARY:{escaped(title)}" if name == "SUMMARY" else f"{name}{given}:{said}")


def apart(text: str) -> str:
    """One time of a repeated one, to be changed without the others: it keeps which one it was, in the zone of its hour."""
    given = next((given for name, given, _said in own(text) if name == "DTSTART"), "")
    there = zone_of(given)

    def change(name: str, with_it: str, said: str) -> str | None:
        """It is not repeated by itself."""
        if name in ("RRULE", "RDATE", "EXDATE", "EXRULE"):
            return None
        if name == "RECURRENCE-ID" and said.endswith("Z") and there:
            return f"{name}{given}:{datetime.fromisoformat(said).astimezone(there):%Y%m%dT%H%M%S}"
        return f"{name}{with_it}:{said}"
    return edited(text, change)


def repeated(texts: list[str]) -> bool:
    """True if it has more than one time."""
    return len(texts) > 1 or any(name in ("RRULE", "RDATE") for text in texts for name, _given, _said in own(text))


def first(texts: list[str]) -> list[str]:
    """The same, with the appointment itself before its times apart."""
    return sorted(texts, key=lambda text: bool(value(text, "RECURRENCE-ID")))
