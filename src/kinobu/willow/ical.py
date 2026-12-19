"""The text of an appointment (iCalendar, RFC 5545): written, and read. No library in it, so it is tested alone.

Hours are datetimes of this computer with no zone; in the text each one goes with its own (`TZID`)."""

import re
from datetime import UTC, datetime, timedelta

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


def own(text: str) -> list[tuple[str, str, str]]:
    """Its lines, whole: (name, what goes with it, value). Not those of its notices."""
    found, inside = [], 0
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        m = re.match(r'([A-Za-z0-9-]+)((?:;(?:[^":;]|"[^"]*")*)*):(.*)', line)
        if not m:
            continue
        name = m.group(1).upper()
        inside += (name == "BEGIN") - (name == "END")
        if inside == 1 and name not in ("BEGIN", "END"):
            found.append((name, m.group(2), m.group(3)))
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
