"""Willow's hands on the calendar. What is written goes to the account that the person has in GNOME, so that it reaches
their phone (D22)."""

import re
import uuid
from collections.abc import Callable
from contextlib import suppress
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from gi.repository import GLib

from kinobu.willow import ical, settings
from kinobu.willow.calendars import AT_ONCE, CONNECT, Calendar, Calendars, Time, zone
from kinobu.willow.settings import t
from kinobu.willow.tools import ASK, DO, LOOK, Done, Plan, Refused, Tool, from_outside, plain, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

MOST = 40                                      # appointments told at once
FARTHEST = timedelta(days=3660)                # a year misheard is not written
SPAN = timedelta(days=800)                     # the longest time that is looked at
REMINDER = 5                                   # minutes that a reminder of today takes
HOUR = 60                                      # minutes of an appointment whose length nobody said
DAY = 24 * 60


def now() -> datetime:
    """This computer's time."""
    return datetime.now()


# --- Days and hours ------------------------------------------------------------------------------------
def moment(text: str) -> tuple[datetime, bool]:
    """A day or an hour as the model writes it, and whether it is only a day. An hour that the change of hour jumps
    over is the one after it."""
    with suppress(ValueError):                 # as "20270131" too: taken for an hour, it would be midnight
        return datetime.combine(date.fromisoformat(text.strip()), datetime.min.time()), True
    try:
        return datetime.fromtimestamp(datetime.fromisoformat(text.strip()).timestamp()).replace(second=0, microsecond=0), False
    except (ValueError, OverflowError, OSError):
        raise Refused(f"{text[:40]!a} is not a date: write it as 2027-01-31, or 2027-01-31T10:00. Nothing was done.") from None


def to_come(start: datetime, whole: bool) -> None:
    """Refused if it is past, or too far to be true. It says the day, for the model to mend it."""
    today = now()
    if (start.date() < today.date()) if whole else start <= today:
        raise Refused(f"{spoken(start, whole)} is already past: now it is {spoken(today)}. Nothing was done: work out the "
                      "next one, and say its day.")
    if start - today > FARTHEST:
        raise Refused(f"{spoken(start, whole)} is too far away. Nothing was done: ask the person which day.")


def spoken(at: datetime, whole: bool = False) -> str:
    """A moment for the model to say: the day of the week too."""
    return f"{at:%A %d %B %Y}" if whole else f"{at:%A %d %B %Y, %H:%M}"


def later(start: datetime, minutes: int) -> datetime:
    """So many minutes after, also over a change of hour."""
    return datetime.fromtimestamp(start.timestamp() + minutes * 60)


def lasts(start: datetime, end: datetime, all_day: bool) -> str:
    """When it is, for the model."""
    if all_day:
        days = (end - start).days
        return f"{spoken(start, True)}, all day" if days < 2 else f"from {spoken(start, True)} to {spoken(end - timedelta(days=1), True)}, all day"
    return f"{spoken(start)} to {f'{end:%H:%M}' if end - start < timedelta(days=1) else spoken(end)}"


def seen(start: datetime, end: datetime, all_day: bool, notice: int | None, short: bool = False) -> str:
    """When it is and when its notice comes, as its card says it. `short`: a reminder, which has no end."""
    day = f"{start:%A}".capitalize()
    days = (end - start).days
    if all_day:
        text = t("event_day").format(day=day) if days < 2 else t("event_days").format(day=day, days=days)
    else:
        text = t("event_at" if short else "event_hours").format(day=day, start=f"{start:%H:%M}", end=f"{end:%H:%M}")
    if notice is None:
        return text
    at = start + timedelta(minutes=(ical.MORNING if all_day else 0) - notice)
    if not notice and not all_day:
        when = t("notice_at")
    elif not all_day and notice <= 2 * HOUR:
        when = t("notice_before").format(minutes=notice)
    else:
        when = t("notice_time").format(day=f"{at:%A}", time=f"{at:%H:%M}")
    return f"{text} · {when}"


# --- Which calendar ------------------------------------------------------------------------------------
def in_order(book: Calendars) -> tuple[list[Calendar], list[Calendar]]:
    """Those of the accounts that the person has in GNOME, and this computer's: the first that can be written is the one
    that Willow takes by itself."""
    every = book.all()
    return (sorted((one for one in every if one.account), key=lambda one: (one.account, one.name != one.account)),
            sorted((one for one in every if one.here), key=lambda one: one.uid != "system-calendar"))


def places() -> list[Calendar]:
    """Those that can be written, in that order, for Settings; none if GNOME does not say. One whose account does not answer
    is there only if it is the one chosen. It waits for them."""
    try:
        book = Calendars()
    except Refused:
        return []
    picked, found = settings.load()["calendar"], []
    for calendar in (one for part in in_order(book) for one in part):
        try:
            if book.writes(calendar):
                found.append(calendar)
        except GLib.Error:
            if calendar.uid == picked:
                found.append(calendar)
    return found


def chosen(book: Calendars, here: bool = False, wait: int = CONNECT) -> Calendar:
    """Where what is new goes: the one of Settings; if not, that of the account the person has in GNOME (the one called
    as the account, or its first; of several accounts, the first that can be written); with none, this computer's."""
    theirs, own = in_order(book)
    picked = settings.load()["calendar"]
    first = [one for one in book.all() if one.uid == picked]
    for calendar in own if here else (*first, *theirs, *own):
        try:
            if book.writes(calendar, wait):
                return calendar
        except GLib.Error as why:
            raise untaken(calendar) from why
    raise Refused("There is no calendar that can be written. Nothing was done.")


def untaken(calendar: Calendar, left: bool = False) -> Refused:
    """It could not be written there. `left`: it may be in what this computer keeps of that calendar."""
    if calendar.here:
        return Refused(f"This computer's calendar did not take it. {'It may be written all the same: look.' if left else 'It is not written.'}")
    part = "It is not in the account, but a copy may be left on this computer, which GNOME may send later" if left else "It is not written"
    return Refused(f"The calendar {calendar.called()} did not take it: the account may be signed out (Settings, Online Accounts) or "
                   f"there is no network. {part}. Say so, and offer to write it in this computer's calendar, which "
                   "the phone does not see: if the person wants it, the same again with here: true.")


# --- The tools -----------------------------------------------------------------------------------------
def named(desk: "Desk", time: Time) -> str:
    """The short name that the model uses for it."""
    return desk.names.of("a", (time.calendar.uid, time.uid, time.rid), time)


def week(day: datetime) -> str:
    """Which week it is in, for the near ones: the quick model counts them badly."""
    weeks = ((day.date() - timedelta(days=day.weekday())) - (now().date() - timedelta(days=now().weekday()))).days // 7
    return {-1: "last week", 0: "this week", 1: "next week", 2: "the week after next"}.get(weeks, "")


def line(desk: "Desk", time: Time) -> str:
    """One appointment, in one line for the model."""
    text = time.text
    return " · ".join(filter(None, (
        named(desk, time), lasts(time.start, time.end, time.all_day), week(time.start), ical.words(text, "SUMMARY")[:120] or "(no title)",
        time.rid and "repeated", ical.guests(text) and "with guests", ical.words(text, "LOCATION")[:80],
        f'calendar {time.calendar.called()}')))


def look(book: Calendars, start: datetime, end: datetime, words: str = "") -> tuple[list[Time], list[str]]:
    """What there is in that time in what GNOME Calendar shows, in order, and the calendars that may have more: those that
    did not answer, or whose account is not there."""
    found, silent = [], []
    targets = {settings.load()["calendar"]}
    for here in (False, True):                 # where it writes is looked at too (the reminders of today, always here), also if
        with suppress(Refused):                # GNOME Calendar does not show it. What GNOME has kept will do, to look
            targets.add(chosen(book, here, AT_ONCE).uid)
    for calendar in book.all():
        if calendar.shown or calendar.uid in targets:
            try:
                found += book.between(calendar, start, end)
                there = not calendar.account or book.reached(calendar)
            except GLib.Error:
                there = False
            if not there:
                silent.append(calendar.name)
    found.sort(key=lambda time: (time.start, time.end))
    if wanted := [plain(word) for word in re.findall(r"\w+", words)]:
        hay = [(time, plain(" ".join(ical.words(time.text, name) for name in ("SUMMARY", "LOCATION", "DESCRIPTION")))) for time in found]
        found = ([time for time, text in hay if all(word in text for word in wanted)]
                 or [time for time, text in hay if any(len(word) > 3 and word in text for word in wanted)])
    return found, silent


def calendar(desk: "Desk", start: str = "", end: str = "", words: str = "") -> Plan:
    """The appointments of some days, or those that have some words."""
    today = now()
    first, whole = moment(start) if start else (today, False)
    if end:
        last, whole = moment(end)
        last += timedelta(days=1) if whole else timedelta()
    elif start:
        last = first.replace(hour=0, minute=0) + timedelta(days=1)
    else:
        last = today.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=365 if words else 8)
    if not timedelta() < last - first <= SPAN:
        raise Refused("The end goes after the start, two years at most. Nothing was looked at.")

    def run(_choice: str) -> Done:
        """Looks in all of them."""
        found, silent = look(Calendars(), first, last, words)
        lines = [line(desk, time) for time in found[:MOST]]
        if len(found) > MOST:
            lines.append(f"(and {len(found) - MOST} more: ask for fewer days)")
        text = from_outside("calendar", "\n".join(lines)) if lines else \
            f"Nothing{' with those words' if words else ''} from {spoken(first)} to {spoken(last)}."
        if silent:
            text += "\nThese are not connected to their account now, so what is new there may be missing: " + from_outside(
                "calendars", ", ".join(silent))
        return Done(text, private=True, outside=True)
    return Plan(run)


def write(book: Calendars, calendar: Calendar, text: str) -> list[str]:
    """Writes it, and reads it back: what is there now. `Refused` if it is not, or only this computer has it."""
    uid = ical.value(text, "UID")
    if not book.reached(calendar):
        raise untaken(calendar)
    with suppress(GLib.Error):                 # it may have been written, though the answer did not come
        book.add(calendar, text)
    left = True                                # it is not known, until it is looked at
    with suppress(GLib.Error):
        back = book.texts(calendar, uid)
        if back and book.reached(calendar):
            return back
        if back:                               # its account went meanwhile
            book.remove(calendar, uid)
        left = False
    raise untaken(calendar, left)


def taking_out(calendar: Calendar, uid: str, wrote: list[str]) -> Callable[[], str]:
    """The undo of something new: it goes, unless somebody changed it."""
    def undo() -> str:
        """Looks first."""
        book = Calendars()
        try:
            there = book.texts(calendar, uid)
            if not there:
                raise Refused("That is no longer in the calendar. Nothing was touched.")
            if ical.gist(there) != ical.gist(wrote):
                raise Refused("That appointment has changed since. Nothing was touched.")
            if not book.reached(calendar):     # GNOME would take it out only here, and the phone would still have it
                raise Refused(f"The calendar {calendar.called()} is not connected. Nothing was touched.")
            book.remove(calendar, uid)
        except GLib.Error as why:
            raise Refused("The calendar did not let it be taken out. It is still there.") from why
        except KeyError:
            raise Refused("That calendar is no longer there. Nothing was touched.") from None
        return f'Taken out of the calendar {calendar.called()}.'
    return undo


def new(desk: "Desk", title: str, start: datetime, end: datetime, all_day: bool = False, repeated: str = "", notice: int | None = 0,
        place: str = "", here: bool = False, short: bool = False, more: str = "", often: str = "") -> Plan:
    """Something new in the calendar: an appointment, or a reminder. `more`: what else the model has to say; `often`: how it is
    repeated, for its card."""
    title, place = " ".join(title.split())[:200], " ".join(place.split())[:200]
    if not title:
        raise Refused("It needs its words. Nothing was done.")
    uid = str(uuid.uuid4())
    at_its_time = start + timedelta(minutes=ical.MORNING if all_day else 0)
    late = notice is not None and at_its_time - timedelta(minutes=notice) <= now()
    if late and repeated:                      # the next ones have theirs
        more += " The notice of this first time is already past: they come from the next one on. Say so."
    elif late and at_its_time <= now():        # one of today that takes the whole day
        notice, more = None, f"{more} It has no notice: that of a whole day comes at 9:00, which is already past. Say so."
    elif late:
        notice, more = 0, f"{more} That notice would be already past, so it comes at its time."

    def run(_choice: str) -> Done:
        """Writes it in its calendar."""
        book = Calendars()
        target = chosen(book, here)
        wrote = write(book, target, ical.new(uid, title, start, end, all_day, zone(), repeated, notice, place))
        tells = "with no notice" if notice is None else "with its notice" if late and repeated else \
            f"its notice: {spoken(start + timedelta(minutes=(ical.MORNING if all_day else 0) - notice))}"
        name = named(desk, Time(target, uid, "", start, end, all_day, wrote[0]))
        return Done(f'Written in the calendar {target.called()}, id {name}: {lasts(start, end, all_day)}; {tells}.{more} Say the day of '
                    "the week, the date, the hour and which calendar.", taking_out(target, uid, wrote),
                    detail=" · ".join(filter(None, (often, place, "" if target.here else target.name[:60]))))
    return Plan(run, what=title, detail=seen(start, end, all_day, notice, short), day=(f"{start:%b}".rstrip("."), str(start.day)))


def calendar_add(desk: "Desk", title: str, start: str, minutes: int = 0, all_day: bool = False, repeats: str = "",
                 until: str = "", notice: int = 0, place: str = "", here: bool = False) -> Plan:
    """A new appointment."""
    first, whole = moment(start)
    if whole and not all_day:
        raise Refused("It has a day and no hour. Nothing was done: all_day: true, or ask at what time.")
    if all_day:
        first = first.replace(hour=0, minute=0)
    to_come(first, all_day)
    if not 0 <= minutes <= 60 * DAY or not -1 <= notice <= 60 * DAY:
        raise Refused("minutes and notice go from 0 to 86400 (60 days). Nothing was done.")
    last = ical.last(first, max(1, -(-minutes // DAY))) if all_day else later(first, minutes or HOUR)
    repeated, more, often = "", "", ""
    if until and not repeats:
        raise Refused("until is the last day of something repeated: repeats is missing. Nothing was done.")
    if repeats:
        end = moment(until)[0] if until else None
        if end and end.date() < first.date():
            raise Refused(f"until ({spoken(end, True)}) is before it begins. Nothing was done.")
        if repeats == "weekdays" and first.weekday() > 4:
            raise Refused(f"{spoken(first, True)} is not from Monday to Friday. Nothing was done: begin on one that is.")
        repeated = ical.rule(repeats, end, all_day)
        more = f" Repeated: {repeats.replace('_', ' ')}{f', until {spoken(end, True)}' if end else ', with no end'}."
        often = t(f"repeats_{repeats}") + (f" ({t('repeats_until').format(day=end.day, month=f'{end:%B}', year=end.year)})" if end else "")
        if repeats == "monthly" and first.day > 28:
            more += f" The months with no day {first.day} have none: say so."
    return new(desk, title, first, last, all_day, repeated, None if notice < 0 else notice, place, here, more=more, often=often)


def remind(desk: "Desk", text: str, when: str = "", minutes: int = 0, here: bool = False) -> Plan:
    """A notice at its time. In some minutes, or today, it is of this computer; later, an appointment as any other."""
    if bool(when) == bool(minutes):
        raise Refused("A reminder needs when, or in how many minutes: one of the two. Nothing was done.")
    if minutes:
        if not 1 <= minutes <= DAY:
            raise Refused("minutes goes from 1 to 1440; later than that, use when. Nothing was done.")
        start = later(now(), minutes)
        if start.second or start.microsecond:  # the notices look at the minute
            start = start.replace(second=0, microsecond=0) + timedelta(minutes=1)
        return new(desk, text, start, later(start, REMINDER), here=True, short=True)
    start, whole = moment(when)
    to_come(start, whole)
    if whole:
        if start + timedelta(minutes=ical.MORNING) <= now():
            raise Refused("A reminder of today with no hour comes at 9:00, which is already past. Nothing was done: ask at what time.")
        return new(desk, text, start, ical.last(start, 1), all_day=True, here=here or start.date() == now().date())
    if start.date() == now().date():
        return new(desk, text, start, later(start, REMINDER), here=True, short=True)
    return new(desk, text, start, later(start, HOUR), here=here)


# --- What is there already -------------------------------------------------------------------------------
def found(desk: "Desk", book: Calendars, name: str) -> tuple[Time, list[str]]:
    """An appointment by its short name, as it is now, and its texts. `Refused` if it is not for Willow to change."""
    time = desk.names.thing(name, Time)
    if time is None:
        raise Refused(f"There is no appointment {name[:20]!a}: look at the calendar, and use the id that it gives. Nothing was done.")
    if time.calendar.uid not in {one.uid for one in book.all()}:
        raise Refused("That calendar is no longer there. Nothing was done.")
    try:
        texts = book.texts(time.calendar, time.uid)
        if not texts:
            raise Refused("That is no longer in the calendar. Nothing was done.")
        if any(map(ical.guests, texts)):
            raise Refused("It has guests, so it is also theirs: Willow does not change it. Nothing was done. Say so; the person can "
                          "change it in GNOME Calendar.")
        if any(book.lost(time.calendar, text) for text in texts):
            raise Refused("Its hour is in a zone that its calendar does not explain, so a change would leave it at another hour. Nothing was "
                          "done. Say so; the person can change it in GNOME Calendar.")
        if not book.writes(time.calendar):
            raise Refused(f"Nobody can write in the calendar {time.calendar.called()} from here. Nothing was done.")
        if not book.reached(time.calendar):
            raise Refused(f"The calendar {time.calendar.called()} is not connected: its account may be signed out (Settings, Online "
                          "Accounts), or there is no network. Nothing was done.")
        if not time.rid and ical.repeated(texts):      # by the name that it got when it was written
            raise Refused("It is repeated: look at the calendar, and use the id of one of its times. Nothing was done.")
        # Where it was when it was read: somebody may have moved it since
        there = [one for one in book.between(time.calendar, time.start, max(time.end, time.start + timedelta(minutes=1)))
                 if (one.uid, one.rid, one.start, one.end) == (time.uid, time.rid, time.start, time.end)]
    except GLib.Error as why:
        raise Refused("The calendar does not answer. Nothing was done.") from why
    if not there:
        raise Refused("It has changed since it was read: look at the calendar again. Nothing was done.")
    return there[0], texts


def when(start: datetime, all_day: bool) -> str:
    """A moment, as a person is told."""
    return t("date").format(day=f"{start:%A}", number=start.day, month=f"{start:%B}") + ("" if all_day else f", {start:%H:%M}")


def going(time: Time, start: str) -> tuple[datetime, datetime]:
    """Where it goes. Only with a day, it keeps its hour; it lasts the same."""
    to, whole = moment(start)
    if time.all_day and not whole:
        raise Refused("It takes the whole day: give only the day. Nothing was done.")
    if whole and not time.all_day:
        to = later(datetime.combine(to.date(), time.start.time()), 0)
    to_come(to, time.all_day)
    if to == time.start:
        raise Refused(f"It is already on {spoken(to, time.all_day)}. Nothing was done.")
    if time.all_day:
        return to, to + (time.end - time.start)
    return to, later(to, round((time.end.timestamp() - time.start.timestamp()) / 60))


def series(texts: list[str], by: timedelta, days: bool) -> str:
    """All its times moved as much. `days`: to another day."""
    if len(texts) > 1:
        raise Refused("Some of its times were changed apart, so they are not moved all at once. Nothing was done: one at a time "
                      "(which: this), or in GNOME Calendar.")
    if days and "BY" in ical.value(texts[0], "RRULE"):
        raise Refused("It is repeated on certain days, so all of it does not go to another day from here. Nothing was done: only the "
                      "hour, one at a time (which: this), or in GNOME Calendar.")
    return ical.shifted(texts[0], by)


def put_back(book: Calendars, calendar: Calendar, uid: str, before: list[str]) -> None:
    """The texts of before, written again."""
    there = book.texts(calendar, uid)
    kept = [ical.value(text, "RECURRENCE-ID") for text in before]
    for text in there:
        if (rid := ical.value(text, "RECURRENCE-ID")) not in kept:
            book.remove(calendar, uid, rid, back=True)
    for text in before:
        if ical.value(text, "RECURRENCE-ID"):
            book.change(calendar, text, one=True)
        elif there:
            book.change(calendar, text)
        else:
            book.add(calendar, text)


def putting_back(calendar: Calendar, uid: str, before: list[str], after: list[str] | None) -> Callable[[], str]:
    """The undo of a change: the texts of before, unless somebody changed it since. `after`: None if nobody knows how it was left."""
    def undo() -> str:
        """Looks first."""
        book = Calendars()
        if calendar.uid not in {one.uid for one in book.all()}:
            raise Refused("That calendar is no longer there. Nothing was touched.")
        try:
            if after is not None and ical.gist(book.texts(calendar, uid)) != ical.gist(after):
                raise Refused("That appointment has changed since. Nothing was touched.")
            if not book.reached(calendar):
                raise Refused(f"The calendar {calendar.called()} is not connected. Nothing was touched.")
            put_back(book, calendar, uid, before)
            if ical.gist(book.texts(calendar, uid)) != ical.gist(before):
                raise Refused("It is not as it was: tell the person to look at it in GNOME Calendar.")
        except GLib.Error as why:
            raise Refused("The calendar did not take it. It may not be as it was: tell the person to look at it.") from why
        return "The appointment is as it was."
    return undo


def not_taken(book: Calendars, time: Time, before: list[str]) -> Done:
    """A change that the calendar did not take as it should: the texts of before are put back, and if they cannot be, it is
    said, with the undo for later. `Refused`: it is all as it was."""
    now_there: list[str] | None = None
    with suppress(GLib.Error, Refused):
        now_there = book.texts(time.calendar, time.uid)
        if ical.gist(now_there) != ical.gist(before) and book.reached(time.calendar):
            now_there = None                   # nobody knows, if this stops halfway
            put_back(book, time.calendar, time.uid, before)
            now_there = book.texts(time.calendar, time.uid)
    if now_there is not None and ical.gist(now_there) == ical.gist(before):
        raise Refused("The calendar did not take it, and it is as it was. Say so: the person can do it in GNOME Calendar.")
    return Done("It was NOT done as it should, and it could not be put back: the calendar changes what it is given, or stopped answering. The appointment "
                "may be changed, or half changed, on this computer, and not in the account. Tell the person to look at it, or to ask "
                "you to undo it when there is connection.", putting_back(time.calendar, time.uid, before, now_there),
                what=t("what_half").format(title=ical.words(time.text, "SUMMARY")[:80] or "?"))


def calendar_change(desk: "Desk", id: str, do: str, start: str = "", title: str = "", which: str = "unknown") -> Plan:
    """Moves, renames or cancels one, after asking. Of a repeated one, only that time or all: if nobody said it, the
    card has both."""
    book = Calendars()
    time, texts = found(desk, book, id)
    many = bool(time.rid)
    name, at = ical.words(time.text, "SUMMARY")[:80] or "?", when(time.start, time.all_day)
    title = " ".join(title.split())[:200]
    to = time.start, time.end
    if do == "move":
        to = going(time, start)
        say, lines = t("ask_move").format(title=name, when=when(to[0], time.all_day)), (at, f"→ {when(to[0], time.all_day)}")
    elif do == "rename":
        if not title or title == name:
            raise Refused("It needs another title. Nothing was done.")
        say, lines = t("ask_rename").format(title=name, new=title), (at, f"→ {title}")
    else:
        say, lines = t("ask_cancel").format(title=name, when=at), (at,)
    if many:
        lines += (t("all_times" if which == "all" else "only_this"),) if which != "unknown" else ()
        say += f" {t('ask_which')}" if which == "unknown" else ""
        if do == "move" and which == "all":    # said before the card, if it cannot be
            series(texts, to[0] - time.start, to[0].date() != time.start.date())

    def run(choice: str) -> Done:
        """Writes it, and looks that it is where it goes."""
        every = not many or (choice or {"all": "all_times"}.get(which, "only_this")) == "all_times"
        book = Calendars()
        try:
            if ical.gist(book.texts(time.calendar, time.uid)) != ical.gist(texts):
                raise Refused("It changed while the person was being asked. Nothing was done: look at the calendar again.")
        except GLib.Error as why:
            raise Refused("The calendar does not answer. Nothing was changed.") from why
        try:
            if do == "cancel":
                book.remove(time.calendar, time.uid, "" if every else time.rid)
            elif do == "rename":
                for text in texts if every else [ical.apart(time.text)]:
                    book.change(time.calendar, ical.renamed(text, title), one=bool(ical.value(text, "RECURRENCE-ID")))
            elif many and every:
                book.change(time.calendar, series(texts, to[0] - time.start, to[0].date() != time.start.date()))
            else:
                book.change(time.calendar, ical.moved(ical.apart(time.text) if many else time.text, (time.start, time.end), to), one=many)
            after = book.texts(time.calendar, time.uid)
            undo = putting_back(time.calendar, time.uid, texts, after)
            there = any((one.uid, one.start, one.end) == (time.uid, *to) and (do != "rename" or ical.words(one.text, "SUMMARY") == title)
                        for one in book.between(time.calendar, to[0], max(to[1], to[0] + timedelta(minutes=1))))
            if there == (do == "cancel") or not book.reached(time.calendar):
                return not_taken(book, time, texts)
        except GLib.Error:                     # the first of several texts may be written already
            return not_taken(book, time, texts)
        which_ones = "" if not many else " All its times." if every else " Only that time."
        now_is = {"move": f"Moved: now {lasts(*to, time.all_day)}.", "rename": "It has its new title.", "cancel": "Cancelled."}[do]
        return Done(f"{now_is}{which_ones} If it is moved, say the day of the week, the date and the hour.", undo)
    return Plan(run, say, lines, choices=("only_this", "all_times") if many and which == "unknown" else (),
                what=t(f"what_{do}").format(title=name), detail=when(to[0], time.all_day), can_undo=True,
                day=(f"{to[0]:%b}".rstrip("."), str(to[0].day)))


WORDS, NUMBER, YES = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
HERE = "here: true only when the person wants it in this computer's calendar and not in their account's."
HOURS = ("An hour said alone (at six) is the next one that comes between 7:00 and 23:00. Write days as 2027-01-31 and hours as "
         "2027-01-31T18:00.")
TOOLS = (
    Tool("calendar", "The person's appointments. start and end are days, both included, or hours; only start, that day; none, the next "
         "seven days. words: those with these words, in a year if no days are given.",
         takes(start=WORDS, end=WORDS, words=WORDS), LOOK, calendar),
    Tool("calendar_add", "Write an appointment in the calendar of the person's account, which reaches their phone. minutes: how long, if they "
         "said it (60 if not; all_day with several days, 1440 each). repeats, and until, its last day. notice: minutes before (0, at "
         f"its time, if they said nothing; -1, none). {HOURS} {HERE}",
         takes(("title", "start"), title=WORDS, start=WORDS, minutes=NUMBER, all_day=YES,
               repeats={"type": "string", "enum": list(ical.RULES)}, until=WORDS, notice=NUMBER, place=WORDS, here=YES), DO, calendar_add),
    Tool("calendar_change", "Move, rename or cancel an appointment, by the id that calendar gives; never one with guests. move: start, its new "
         "hour, or only the new day to keep its hour. rename: title. which: for a repeated one, this if the person "
         "named its day or its week (next week's class), all if they said all of them; if not, unknown.",
         takes(("id", "do"), id=WORDS, do={"type": "string", "enum": ["move", "rename", "cancel"]}, start=WORDS, title=WORDS,
               which={"type": "string", "enum": ["this", "all", "unknown"]}), ASK, calendar_change),
    Tool("remind", "Remind the person of something, with their words for it (text: call the bank): in some minutes (minutes, 1 to 1440), "
         f"or at an hour of any day (when). {HOURS} {HERE}",
         takes(("text",), text=WORDS, when=WORDS, minutes=NUMBER, here=YES), DO, remind),
)
