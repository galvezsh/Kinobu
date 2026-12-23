"""Willow and GNOME's own calendars, not the pretend ones of the other tests: in a session, a home and a bus of nobody's, with the
two services that keep them and no other, so that no account of anybody's can be reached."""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from kinobu.paths import ROOT

from . import PRIVATE

SERVICES = {"org.gnome.evolution.dataserver.Calendar8": "/usr/libexec/evolution-calendar-factory",
            "org.gnome.evolution.dataserver.Sources5": "/usr/libexec/evolution-source-registry"}
BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:dir={place}</listen><servicedir>{place}</servicedir><policy context="default">
<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>"""
# As Outlook writes its zones: with names of its own, explained beside
OUTLOOK = "".join(f"BEGIN:VTIMEZONE\r\nTZID:{name}\r\nBEGIN:STANDARD\r\nDTSTART:16010101T030000\r\nTZOFFSETFROM:{summer}\r\nTZOFFSETTO:{winter}\r\n"
                  f"RRULE:FREQ=YEARLY;BYDAY={back}\r\nEND:STANDARD\r\nBEGIN:DAYLIGHT\r\nDTSTART:16010101T020000\r\nTZOFFSETFROM:{winter}\r\n"
                  f"TZOFFSETTO:{summer}\r\nRRULE:FREQ=YEARLY;BYDAY={on}\r\nEND:DAYLIGHT\r\nEND:VTIMEZONE\r\n" for name, winter, summer, back, on in (
                      ("Romance Standard Time", "+0100", "+0200", "-1SU;BYMONTH=10", "-1SU;BYMONTH=3"),
                      ("Eastern Standard Time", "-0500", "-0400", "1SU;BYMONTH=11", "2SU;BYMONTH=3")))


def in_private(*names: str, services: dict[str, str] = SERVICES) -> subprocess.CompletedProcess:
    """These tests of this file, in that session."""
    with tempfile.TemporaryDirectory(prefix="kinobu-test-") as home:
        place = Path(home, "run")
        place.mkdir(mode=0o700)
        for name, program in services.items():
            (place / f"{name}.service").write_text(f"[D-BUS Service]\nName={name}\nExec={program}\n")
        (place / "bus.conf").write_text(BUS.format(place=place))
        env = {"PATH": "/usr/bin:/bin", "HOME": home, "XDG_RUNTIME_DIR": str(place), "LANG": "C.UTF-8", "TZ": "Europe/Madrid", "TMPDIR": home,
               "GSETTINGS_BACKEND": "memory", PRIVATE: "1", "PYTHONPATH": f"{ROOT}/src",
               **{f"XDG_{one}_HOME": f"{home}/.{one.lower()}" for one in ("CONFIG", "DATA", "STATE", "CACHE")}}
        return subprocess.run(["dbus-run-session", f"--config-file={place}/bus.conf", "--", sys.executable, "-m", "unittest",
                               *(f"tests.unit.test_willow_calendars.{name}" for name in names)],
                              env=env, cwd=ROOT, capture_output=True, text=True, check=False, timeout=120)


@unittest.skipUnless(shutil.which("dbus-run-session") and all(map(os.path.exists, SERVICES.values())), "needs GNOME's calendars")
class TestInPrivate(unittest.TestCase):
    """The tests below, there."""

    def test_calendars(self):
        """All of them."""
        done = in_private("Real")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("skipped", done.stderr)

    def test_nobody(self):
        """No calendars at all: said, and nothing is done."""
        done = in_private("Nobody", services={})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


@unittest.skipUnless(os.environ.get(PRIVATE), "in a session of its own: TestInPrivate")
class Nobody(unittest.TestCase):
    """Without the services that keep them."""

    def test_nobody(self):
        """It does not wait for them, nor take it for an empty calendar."""
        from kinobu.willow import agenda, calendars
        with self.assertRaisesRegex(agenda.Refused, "do not answer"):
            calendars.Calendars()
        self.assertEqual(agenda.places(), [])


@unittest.skipUnless(os.environ.get(PRIVATE), "in a session of its own: TestInPrivate")
class Real(unittest.TestCase):
    """This computer's calendar, as GNOME keeps it."""

    @classmethod
    def setUpClass(cls):
        """What GNOME says of a calendar comes by the window's loop, which is not here."""
        from gi.repository import GLib
        cls.loop = GLib.MainLoop()
        threading.Thread(target=cls.loop.run, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """It ends with them."""
        cls.loop.quit()

    def setUp(self):
        """Empty, and a desk that says yes."""
        from kinobu.willow import agenda, calendars, ical, tools
        from kinobu.willow.desk import Desk
        self.ical, self.cards = ical, []
        self.book = calendars.Calendars()
        self.here = next(one for one in self.book.all() if one.here)
        for uid in {one.uid for one in self.between(0, 400)}:
            self.book.remove(self.here, uid)
        self.answer = "yes"
        self.desk = Desk(lambda plan, _cancelled: self.cards.append(plan) or self.answer, (*agenda.TOOLS, *tools.TOOLS))
        self.day = (datetime.now() + timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)

    def between(self, first, last):
        """What there is from so many days after today to so many."""
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        return self.book.between(self.here, today + timedelta(days=first), today + timedelta(days=last))

    def put(self, *events):
        """Appointments that came in a file: (uid, lines)."""
        client = self.book.client(self.here)
        text = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nMETHOD:PUBLISH\r\n" + OUTLOOK + "".join(
            f"BEGIN:VEVENT\r\nUID:{uid}\r\nDTSTAMP:20260101T000000Z\r\nSUMMARY:{uid}\r\n{lines}\r\nEND:VEVENT\r\n" for uid, lines in events) + "END:VCALENDAR\r\n"
        client.receive_objects_sync(self.book.ical.Component.new_from_string(text), self.book.ecal.OperationFlags.DISABLE_ITIP_MESSAGE, None)

    def call(self, tool, /, **args):
        """What the model is told."""
        said = self.desk.answer(tool, args, threading.Event()).text
        self.assertNotIn("fault", said)
        return said

    def seen(self, word):
        """The line of an appointment, as the model reads it."""
        return next(line for line in self.call("calendar", start=f"{self.day:%Y-%m-%d}").splitlines() if word in line)

    def test_hours(self):
        """All of them are at ten here, each one written in its way, and moved to three they are at three."""
        there = self.day.replace(hour=10).astimezone(self.zone("America/New_York"))
        at = lambda name, day, hour: f"DTSTART{name}:{day:%Y%m%d}T{hour:02}0000\r\nDTEND{name}:{day:%Y%m%d}T{hour + 1:02}0000"  # noqa: E731
        self.put(("cinema", at("", self.day, 10)), ("dentist", at(";TZID=Romance Standard Time", self.day, 10)),
                 ("call", at(";TZID=Eastern Standard Time", there, there.hour)), ("known", at(";TZID=America/New_York", there, there.hour)),
                 ("class", at(";TZID=Romance Standard Time", self.day, 10) + "\r\nRRULE:FREQ=WEEKLY;COUNT=3"),
                 ("universal", f"DTSTART:{self.ical.utc(self.day.replace(hour=10))}\r\nDTEND:{self.ical.utc(self.day.replace(hour=11))}"),
                 ("short", f"DTSTART;TZID=Romance Standard Time:{self.day:%Y%m%d}T100000\r\nDURATION:PT1H"))
        for name in ("cinema", "dentist", "call", "known", "class", "universal", "short"):
            with self.subTest(name):
                self.assertIn("10:00 to 11:00", self.seen(name))
                said = self.call("calendar_change", id=self.seen(name).split(" ")[0], do="move", start=f"{self.day:%Y-%m-%d}T15:00", which="this")
                self.assertIn("15:00 to 16:00", said)
                self.assertRegex(" ".join(map(str, self.cards[-1].lines)), "10:00 → .*15:00")
                self.assertIn("15:00 to 16:00", self.seen(name))
                self.assertIn("as it was", self.call("undo"))
                self.assertIn("10:00 to 11:00", self.seen(name))

    def test_unknown_zone(self):
        """GNOME shows it at that hour, and would write it at another one: it is told, and not changed."""
        self.put(("nowhere", f"DTSTART;TZID=Some Other Time:{self.day:%Y%m%d}T100000\r\nDTEND;TZID=Some Other Time:{self.day:%Y%m%d}T110000"))
        self.assertIn("10:00 to 11:00", self.seen("nowhere"))
        before = self.book.texts(self.here, "nowhere")
        for change in ({"do": "move", "start": f"{self.day:%Y-%m-%d}T15:00"}, {"do": "rename", "title": "x"}, {"do": "cancel"}):
            self.assertIn("does not explain", self.call("calendar_change", id=self.seen("nowhere").split(" ")[0], **change))
        self.assertEqual((self.book.texts(self.here, "nowhere"), self.cards), (before, []))

    def zone(self, name):
        """One of the world's."""
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)

    def test_repeated(self):
        """Written, one of its times moved to another day, another cancelled, all of them renamed; and each undone."""
        self.assertIn("Written", self.call("calendar_add", title="Piano", start=f"{self.day:%Y-%m-%d}T18:00", repeats="weekly", place="Main St"))
        times = lambda: [f"{(one.start - self.day).days} {one.start:%H}" for one in self.between(29, 60)]  # noqa: E731
        before = times()
        self.assertEqual(before, ["0 18", "7 18", "14 18", "21 18", "28 18"])
        second = self.desk.names.of("a", "x", self.between(36, 38)[0])
        self.call("calendar_change", id=second, do="move", start=f"{self.day + timedelta(days=8):%Y-%m-%d}T19:00", which="this")
        self.assertEqual(sorted(times()), ["0 18", "14 18", "21 18", "28 18", "8 19"])
        self.call("undo")
        self.assertEqual(times(), before)
        third = self.desk.names.of("a", "y", self.between(43, 45)[0])
        self.answer = "only_this"
        self.assertIn("Only that time", self.call("calendar_change", id=third, do="cancel"))
        self.assertEqual(times(), ["0 18", "7 18", "21 18", "28 18"])
        self.call("undo")
        self.assertEqual(times(), before)
        self.answer = "all_times"
        self.assertIn("All its times", self.call("calendar_change", id=third, do="rename", title="Violin"))
        self.assertEqual({self.ical.words(one.text, "SUMMARY") for one in self.between(29, 60)}, {"Violin"})
        self.call("undo")
        self.call("undo")
        self.assertEqual(times(), [])

    def test_whole_days(self):
        """A trip of three days is on each of them and not on the next; a birthday can be read and not written."""
        self.assertIn("Written", self.call("calendar_add", title="Trip", start=f"{self.day:%Y-%m-%d}", all_day=True, minutes=3 * 1440))
        self.assertEqual([len(self.between(day, day + 1)) for day in range(29, 35)], [0, 1, 1, 1, 0, 0])
        birthdays = next(one for one in self.book.all() if one.uid == "birthdays")
        self.assertFalse(self.book.writes(birthdays))
        self.assertTrue(self.book.reached(self.here))
        self.assertEqual(self.book.texts(self.here, "nobody"), [])


if __name__ == "__main__":
    unittest.main()
