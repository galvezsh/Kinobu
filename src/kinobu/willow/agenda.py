"""Willow's hands on the calendar: GNOME's own ones, those of this computer and those of the person's accounts, through
Evolution Data Server. What is written goes to the account that they have in GNOME, so that it reaches their phone (D22)."""

import re
import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import gi
from gi.repository import Gio, GLib

from kinobu.willow import ical, settings
from kinobu.willow.settings import t
from kinobu.willow.tools import DO, LOOK, Done, Plan, Refused, Tool, from_outside, plain, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

CONNECT = 5                                    # seconds that an account has to say that it is there
AT_ONCE = 2**32 - 1                            # no wait: what GNOME has kept of it will do, to look
LONGEST = 20                                   # seconds for one thing of a calendar
MOST = 40                                      # appointments told at once
FARTHEST = timedelta(days=3660)                # a year misheard is not written
SPAN = timedelta(days=800)                     # the longest time that is looked at
MOVED = timedelta(days=60)                     # how far from its place one time of a repeated one is looked for
REMINDER = 5                                   # minutes that a reminder of today takes
HOUR = 60                                      # minutes of an appointment whose length nobody said
DAY = 24 * 60


def now() -> datetime:
    """This computer's time."""
    return datetime.now()


@dataclass(frozen=True)
class Calendar:
    """One of GNOME's calendars."""

    uid: str
    name: str
    account: str                               # whose it is, or "" if it is of no account
    here: bool                                 # it is kept only on this computer
    shown: bool = True                         # it is on in GNOME Calendar

    def called(self) -> str:
        """As the model is told."""
        return f'"{self.name}", only on this computer' if self.here else f'"{self.name}"{f" of {self.account}" if self.account else ""}'


@dataclass(frozen=True)
class Time:
    """One time of an appointment: a repeated one has many."""

    calendar: Calendar
    uid: str
    rid: str                                   # which of them it is, or "" if it is not repeated
    start: datetime
    end: datetime
    all_day: bool
    text: str                                  # iCalendar


class Calendars:
    """GNOME's calendars, as they are now. All of it waits, so never in the window's thread."""

    def __init__(self):
        """Who has calendars. `Refused` without its library, which an update of Kinobu brings."""
        try:
            for name, version in (("ECal", "2.0"), ("EDataServer", "1.2"), ("ICalGLib", "3.0")):
                gi.require_version(name, version)
            from gi.repository import ECal, EDataServer, ICalGLib
        except (ValueError, ImportError) as why:
            raise Refused("What reads the calendar is not installed: 'kinobu update' brings it. Nothing was done.") from why
        self.ecal, self.ical = ECal, ICalGLib
        self.connected = EDataServer.SourceConnectionStatus.CONNECTED
        self.clients: dict[str, object] = {}
        try:
            self.registry = EDataServer.SourceRegistry.new_sync(None)
        except GLib.Error as why:
            raise Refused("GNOME's calendars do not answer. Nothing was done.") from why
        self.sources = {source.get_uid(): source for source in self.registry.list_sources("Calendar")
                        if self.registry.check_enabled(source)}

    def all(self) -> list[Calendar]:
        """Every one that is on, in GNOME's order."""
        found = []
        for uid, source in self.sources.items():
            account = self.registry.find_extension(source, "Collection")
            calendar = source.get_extension("Calendar")
            found.append(Calendar(uid, source.get_display_name(), account.get_display_name() if account else "",
                                  calendar.get_backend_name() == "local", calendar.get_selected()))
        return found

    @contextmanager
    def within(self) -> Iterator[Gio.Cancellable]:
        """What a server does not answer in time is left."""
        stop = Gio.Cancellable()
        timer = threading.Timer(LONGEST, stop.cancel)
        timer.daemon = True
        timer.start()
        try:
            yield stop
        finally:
            timer.cancel()

    def client(self, calendar: Calendar, wait: int = AT_ONCE) -> object:
        """Its connection, kept while this lasts. GLib.Error if it cannot be."""
        if calendar.uid not in self.clients:
            with self.within() as stop:
                client = self.ecal.Client.connect_sync(self.sources[calendar.uid], self.ecal.ClientSourceType.EVENTS, wait, stop)
            if here := self.ical.Timezone.get_builtin_timezone(zone()):      # where a whole day begins
                client.set_default_timezone(here)
            self.clients[calendar.uid] = client
        return self.clients[calendar.uid]

    def writes(self, calendar: Calendar) -> bool:
        """Whether something can be written in it (birthdays and what somebody else shares cannot)."""
        return not self.client(calendar, CONNECT).is_readonly()

    def reached(self, calendar: Calendar) -> bool:
        """False while its account does not answer, or is signed out. GNOME takes what is written then, as if nothing
        was wrong, and keeps it only on this computer. What it says is kept up to date by the window's loop."""
        return calendar.here or self.sources[calendar.uid].get_connection_status() == self.connected

    def add(self, calendar: Calendar, text: str) -> None:
        """A new appointment."""
        with self.within() as stop:
            self.client(calendar).create_object_sync(self.ical.Component.new_from_string(text),
                                                     self.ecal.OperationFlags.DISABLE_ITIP_MESSAGE, stop)

    def texts(self, calendar: Calendar, uid: str) -> list[str]:
        """An appointment and its times that were changed apart; empty if it is not there."""
        try:
            with self.within() as stop:
                _ok, found = self.client(calendar).get_objects_for_uid_sync(uid, stop)
        except GLib.Error as why:
            if why.matches(self.ecal.Client.error_quark(), self.ecal.ClientError.OBJECT_NOT_FOUND):
                return []
            raise
        return [one.get_icalcomponent().as_ical_string() for one in found]

    def remove(self, calendar: Calendar, uid: str) -> None:
        """The whole of it goes."""
        with self.within() as stop:
            self.client(calendar).remove_object_sync(uid, None, self.ecal.ObjModType.ALL,
                                                     self.ecal.OperationFlags.DISABLE_ITIP_MESSAGE, stop)

    def between(self, calendar: Calendar, start: datetime, end: datetime) -> list[Time]:
        """What there is in that time, the repeated ones opened out, each time where it was moved to. Not with
        `generate_instances_sync`, which gives a time that was moved where it was before (facts.md)."""
        found: list[Time] = []

        def local(at: object) -> datetime:
            """An hour of its own zone, in this computer's. A day is the same one everywhere."""
            if at.is_date():
                return datetime(at.get_year(), at.get_month(), at.get_day())
            return datetime.fromtimestamp(at.as_timet_with_zone(at.get_timezone()))

        def came(comp: object, first: object, last: object, *_: object) -> bool:
            """One of them."""
            rid = comp.get_recurrenceid()
            found.append(Time(calendar, comp.get_uid(), rid.as_ical_string() if rid and not rid.is_null_time() else "",
                              local(first), local(last), first.is_date(), comp.as_ical_string()))
            return True
        wide = start - MOVED, end + MOVED      # a time moved out of the range would be given inside, in its old place
        about = " ".join(f'(make-time "{ical.utc(at)}")' for at in wide)
        with self.within() as stop:
            client = self.client(calendar)
            _ok, comps = client.get_object_list_sync(f"(occur-in-time-range? {about})", stop)
            for comp in {comp.get_uid(): comp for comp in comps}.values():       # each gives its times apart too
                client.generate_instances_for_object_sync(comp, *(int(at.timestamp()) for at in wide), stop, came)
        # GNOME gives the day after a whole one too
        return [time for time in found if time.start < end and (time.end > start or time.start >= start)]


# --- Days and hours ------------------------------------------------------------------------------------
def moment(text: str) -> tuple[datetime, bool]:
    """A day or an hour as the model writes it, and whether it is only a day. An hour that the change of hour jumps
    over is the one after it."""
    try:
        whole = bool(re.fullmatch(r"\d{4}-\d\d-\d\d", text.strip()))
        at = datetime.fromisoformat(text.strip())
        return (at if whole else datetime.fromtimestamp(at.timestamp()).replace(second=0, microsecond=0)), whole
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


def zone() -> str:
    """This computer's, by its name; "" if it has none."""
    name = GLib.TimeZone.new_local().get_identifier() or ""
    return name if re.fullmatch(r"[A-Za-z]+(/[A-Za-z0-9_+-]+)+", name) else ""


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
def chosen(book: Calendars, here: bool = False) -> Calendar:
    """Where what is new goes: the one of Settings; if not, that of the account the person has in GNOME (the one called
    as the account, or its first; of several accounts, the first that can be written); with none, this computer's."""
    every = book.all()
    own = sorted((one for one in every if one.here), key=lambda one: one.uid != "system-calendar")
    theirs = sorted((one for one in every if one.account), key=lambda one: (one.account, one.name != one.account))
    picked = settings.load()["calendar"]
    first = [one for one in every if one.uid == picked]
    for calendar in own if here else (*first, *theirs, *own):
        try:
            if book.writes(calendar):
                return calendar
        except GLib.Error as why:
            raise untaken(calendar) from why
    raise Refused("There is no calendar that can be written. Nothing was done.")


def untaken(calendar: Calendar) -> Refused:
    """It could not be written there."""
    if calendar.here:
        return Refused("This computer's calendar did not take it. It is not written.")
    return Refused(f"The calendar {calendar.called()} did not take it: the account may be signed out (Settings, Online Accounts) or "
                   "there is no network. It is not written. Say so, and offer to write it in this computer's calendar, which "
                   "the phone does not see: if the person wants it, the same again with here: true.")


# --- The tools -----------------------------------------------------------------------------------------
def line(time: Time) -> str:
    """One appointment, in one line for the model."""
    text = time.text
    return " · ".join(filter(None, (
        lasts(time.start, time.end, time.all_day), ical.words(text, "SUMMARY")[:120] or "(no title)",
        time.rid and "repeated", ical.guests(text) and "with guests", ical.words(text, "LOCATION")[:80],
        f'calendar {time.calendar.called()}')))


def look(book: Calendars, start: datetime, end: datetime, words: str = "") -> tuple[list[Time], list[str]]:
    """What there is in that time in what GNOME Calendar shows, in order, and the calendars that may have more: those that
    did not answer, or whose account is not there."""
    found, silent = [], []
    target = settings.load()["calendar"]
    for calendar in book.all():
        if calendar.shown or calendar.uid == target:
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


def calendar(_desk: "Desk", start: str = "", end: str = "", words: str = "") -> Plan:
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
        lines = [line(time) for time in found[:MOST]]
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
    back: list[str] = []
    with suppress(GLib.Error):
        back = book.texts(calendar, uid)
        if back and not book.reached(calendar):      # its account went meanwhile
            book.remove(calendar, uid)
            back = []
    if not back:
        raise untaken(calendar)
    return back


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
            book.remove(calendar, uid)
        except GLib.Error as why:
            raise Refused("The calendar did not let it be taken out. It is still there.") from why
        except KeyError:
            raise Refused("That calendar is no longer there. Nothing was touched.") from None
        return f'Taken out of the calendar {calendar.called()}.'
    return undo


def new(title: str, start: datetime, end: datetime, all_day: bool = False, repeated: str = "", notice: int | None = 0,
        place: str = "", here: bool = False, short: bool = False, more: str = "") -> Plan:
    """Something new in the calendar: an appointment, or a reminder. `more`: what else the model has to say."""
    title = " ".join(title.split())[:200]
    if not title:
        raise Refused("It needs its words. Nothing was done.")
    uid = str(uuid.uuid4())
    if notice and start - timedelta(minutes=notice - (ical.MORNING if all_day else 0)) <= now():
        notice, more = 0, f"{more} That notice would be already past, so it comes at its time."

    def run(_choice: str) -> Done:
        """Writes it in its calendar."""
        book = Calendars()
        target = chosen(book, here)
        wrote = write(book, target, ical.new(uid, title, start, end, all_day, zone(), repeated, notice, place))
        tells = "with no notice" if notice is None else \
            f"its notice: {spoken(start + timedelta(minutes=(ical.MORNING if all_day else 0) - notice))}"
        return Done(f'Written in the calendar {target.called()}: {lasts(start, end, all_day)}; {tells}.{more} Say the day of '
                    "the week, the date, the hour and which calendar.", taking_out(target, uid, wrote))
    return Plan(run, what=title, detail=seen(start, end, all_day, notice, short), day=(f"{start:%b}".rstrip("."), str(start.day)))


def calendar_add(_desk: "Desk", title: str, start: str, minutes: int = 0, all_day: bool = False, repeats: str = "",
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
    repeated, more = "", ""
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
        if repeats == "monthly" and first.day > 28:
            more += f" The months with no day {first.day} have none: say so."
    return new(title, first, last, all_day, repeated, None if notice < 0 else notice, place, here, more=more)


def remind(_desk: "Desk", text: str, when: str = "", minutes: int = 0, here: bool = False) -> Plan:
    """A notice at its time. In some minutes, or today, it is of this computer; later, an appointment as any other."""
    if bool(when) == bool(minutes):
        raise Refused("A reminder needs when, or in how many minutes: one of the two. Nothing was done.")
    if minutes:
        if not 1 <= minutes <= DAY:
            raise Refused("minutes goes from 1 to 1440; later than that, use when. Nothing was done.")
        start = later(now(), minutes)
        if start.second or start.microsecond:  # the notices look at the minute
            start = start.replace(second=0, microsecond=0) + timedelta(minutes=1)
        return new(text, start, later(start, REMINDER), here=True, short=True)
    start, whole = moment(when)
    to_come(start, whole)
    if whole:
        return new(text, start, ical.last(start, 1), all_day=True, here=here or start.date() == now().date())
    if start.date() == now().date():
        return new(text, start, later(start, REMINDER), here=True, short=True)
    return new(text, start, later(start, HOUR), here=here)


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
    Tool("remind", "Remind the person of something, with their words for it (text: call the bank): in some minutes (minutes, 1 to 1440), "
         f"or at an hour of any day (when). {HOURS} {HERE}",
         takes(("text",), text=WORDS, when=WORDS, minutes=NUMBER, here=YES), DO, remind),
)
