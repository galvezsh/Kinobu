"""GNOME's calendars, those of this computer and those of the person's accounts, through Evolution Data Server. The only
one that talks to it: its library is loaded here, when somebody looks, and nothing else needs it."""

import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timedelta

import gi
from gi.repository import Gio, GLib

from kinobu import unseen
from kinobu.willow import ical
from kinobu.willow.tools import Refused

CONNECT = 5                                    # seconds that an account has to say that it is there
AT_ONCE = 2**32 - 1                            # no wait: what GNOME has kept of it will do, to look
LONGEST = 20                                   # seconds for one thing of a calendar
MOVED = timedelta(days=60)                     # how far from its place one time of a repeated one is looked for


def zone() -> str:
    """This computer's, by its name; "" if it has none."""
    name = GLib.TimeZone.new_local().get_identifier() or ""
    return name if re.fullmatch(r"[A-Za-z]+(/[A-Za-z0-9_+-]+)+", name) else ""


@dataclass(frozen=True)
class Calendar:
    """One of GNOME's calendars."""

    uid: str
    name: str
    account: str                               # whose it is, or "" if it is of no account
    here: bool                                 # it is kept only on this computer
    shown: bool = True                         # it is on in GNOME Calendar

    def called(self) -> str:
        """As the model is told: one line, and not long, for whoever shares a calendar gives it its name."""
        name = " ".join(unseen.without(self.name).replace('"', "'").split())[:60]
        return f'"{name}", only on this computer' if self.here else f'"{name}"{f" of {self.account}" if self.account else ""}'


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
        every = self.registry.list_sources("Calendar")
        if not every:                          # there is always this computer's: nobody has answered
            raise Refused("GNOME's calendars do not answer. Nothing was done.")
        self.sources = {source.get_uid(): source for source in every if self.registry.check_enabled(source)}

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

    def writes(self, calendar: Calendar, wait: int = CONNECT) -> bool:
        """Whether something can be written in it (birthdays and what somebody else shares cannot)."""
        return not self.client(calendar, wait).is_readonly()

    def reached(self, calendar: Calendar) -> bool:
        """False while its account does not answer, or is signed out. GNOME takes what is written then, as if nothing
        was wrong, and keeps it only on this computer. What it says is kept up to date by the window's loop."""
        return calendar.here or self.sources[calendar.uid].get_connection_status() == self.connected

    def add(self, calendar: Calendar, text: str) -> None:
        """A new appointment."""
        with self.within() as stop:
            self.client(calendar).create_object_sync(self.ical.Component.new_from_string(text),
                                                     self.ecal.OperationFlags.DISABLE_ITIP_MESSAGE, stop)

    def change(self, calendar: Calendar, text: str, one: bool = False) -> None:
        """An appointment as it is now in this text; `one`: only the time that the text says."""
        with self.within() as stop:
            self.client(calendar).modify_object_sync(
                self.ical.Component.new_from_string(text), self.ecal.ObjModType.THIS if one else self.ecal.ObjModType.ALL,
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
        return ical.first([one.get_icalcomponent().as_ical_string() for one in found])

    def remove(self, calendar: Calendar, uid: str, rid: str = "", back: bool = False) -> None:
        """The whole of it goes, or only one of its times. `back`: only what was changed apart in that time."""
        kinds = self.ecal.ObjModType
        with self.within() as stop:
            self.client(calendar).remove_object_sync(uid, rid or None, kinds.ONLY_THIS if back else kinds.THIS if rid else kinds.ALL,
                                                     self.ecal.OperationFlags.DISABLE_ITIP_MESSAGE, stop)

    def zone(self, calendar: Calendar, text: str, line: str = "DTSTART") -> object | None:
        """The zone that an hour of an appointment says, as its calendar explains it: Outlook's have names of their own."""
        with suppress(GLib.Error), self.within() as stop:
            if name := ical.zone_name(text, line):
                return self.client(calendar).get_timezone_sync(name, stop)[1]
        return None

    def lost(self, calendar: Calendar, text: str) -> bool:
        """True if nobody explains its zone. GNOME shows it at that hour here, but would write it, changed, at that of UTC."""
        return bool(ical.zone_name(text, "DTSTART")) and not self.zone(calendar, text)

    def local(self, calendar: Calendar, at: object, text: str, line: str) -> datetime:
        """An hour of an appointment, in this computer's. A day is the same one everywhere. GNOME gives the zone of one that is not
        repeated only when it knows it by its place. With none (a ticket, a school's), it is that hour wherever one is."""
        if at.is_date():
            return datetime(at.get_year(), at.get_month(), at.get_day())
        there = at.get_timezone() or (None if at.is_utc() else self.zone(calendar, text, line) or self.zone(calendar, text))
        if there or at.is_utc():
            return datetime.fromtimestamp(at.as_timet_with_zone(there))
        return datetime(at.get_year(), at.get_month(), at.get_day(), at.get_hour(), at.get_minute(), at.get_second())

    def between(self, calendar: Calendar, start: datetime, end: datetime) -> list[Time]:
        """What there is in that time, the repeated ones opened out, each time where it was moved to. Not with
        `generate_instances_sync`, which gives a time that was moved where it was before (facts.md)."""
        found: list[Time] = []

        def came(comp: object, first: object, last: object, *_: object) -> bool:
            """One of them."""
            rid, text = comp.get_recurrenceid(), comp.as_ical_string()
            found.append(Time(calendar, comp.get_uid(), rid.as_ical_string() if rid and not rid.is_null_time() else "",
                              self.local(calendar, first, text, "DTSTART"), self.local(calendar, last, text, "DTEND"), first.is_date(), text))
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
