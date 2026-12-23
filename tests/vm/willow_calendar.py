"""Willow's calendar against a pretend account of GNOME's and this computer's own, in the test VM: never elsewhere, for it
writes in the calendars that there are. Usage: willow.sh calendar | willow.sh notices MINUTES (see it)"""

import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta

sys.path.insert(0, os.path.expanduser("~/kinobu/src"))
from gi.repository import GLib  # noqa: E402

from kinobu.willow import agenda, tools  # noqa: E402
from kinobu.willow.desk import Desk  # noqa: E402

SERVER = "systemd-run --user --quiet --unit=rad radicale --config ~/rad/conf"
answers: list[str] = []
desk = Desk(lambda plan, _cancelled: answers.pop(0) if answers else "yes", (*agenda.TOOLS, *tools.TOOLS))
failed = 0


def call(tool: str, /, **args: object) -> str:
    """What the model would be told."""
    return desk.answer(tool, args, threading.Event()).text


def ok(what: str, good: object, said: str = "") -> None:
    """One line."""
    global failed
    failed += not good
    print(f"{'ok  ' if good else 'FAIL'} {what}" + ("" if good else f"\n     {said}"), flush=True)


def seen(start: str) -> str:
    """That day as the model reads it, without which week it is in, which depends on today."""
    return re.sub(r" · (last week|this week|next week|the week after next)(?= · )", "", call("calendar", start=start))


def day(after: int, hour: str = "") -> str:
    """A day from today, as the model writes it."""
    return f"{datetime.now() + timedelta(days=after):%Y-%m-%d}" + (f"T{hour}" if hour else "")


def files() -> str:
    """What the server has."""
    return subprocess.run("cat ~/rad/data/collection-root/ana/*/*.ics 2>/dev/null", check=False, shell=True, capture_output=True, text=True).stdout


def clean() -> None:
    """Nothing left of another time."""
    book, today = agenda.Calendars(), datetime.now()
    for calendar in book.all():
        if calendar.here or calendar.account:
            for uid in {one.uid for one in book.between(calendar, today - timedelta(days=9), today + timedelta(days=90))}:
                book.remove(calendar, uid)


def calendar() -> None:
    """Made, read, undone; with the server gone."""
    clean()
    said = call("calendar_add", title="Dentist, ñ", start=day(9, "10:00"), place="Main St, 3")
    ok("an appointment in the account, with its zone", said.startswith("Written") and "of ana@example.org" in said and "BEGIN:VTIMEZONE" in files(), said)
    ok("it is read", "Dentist, ñ" in call("calendar", words="dentist"))
    said = call("calendar_add", title="Piano", start=day(3, "18:00"), repeats="weekly", until=day(40))
    listed = call("calendar", start=day(0), end=day(39))
    ok("a repeated one, each of its times", listed.count("Piano") == 6, f"{said}\n{listed}")
    said = call("calendar_add", title="Trip", start=day(5), all_day=True, minutes=3 * 1440)
    ok("whole days", "all day · Trip" in seen(day(7)) and "Trip" not in call("calendar", start=day(8)), said)
    ok("undone, one by one", all("Taken out" in call("undo") for _ in range(3)) and "SUMMARY" not in files(), "\n".join(line for line in files().splitlines() if "SUMMARY" in line))
    said = call("calendar_add", title="Mine", start=day(6, "12:00"), here=True)
    ok("in this computer's", "only on this computer" in said and "Mine" not in files(), said)
    subprocess.run("systemctl --user stop rad", shell=True, check=True)
    try:
        said = call("calendar_add", title="Lost", start=day(6, "12:00"))
        listed = call("calendar", start=day(6))
        ok("no server: said, and not written", "here: true" in said and "Lost" not in listed, said)
        ok("the rest is read all the same", "Mine" in listed, listed)
    finally:
        subprocess.run(SERVER, shell=True, check=True)
        time.sleep(3)
    ok("undone with everything else in its place", "Taken out" in call("undo"))


def changes() -> None:
    """Moved, renamed, cancelled, one time and all of them, in the account and here; each one undone."""
    def name(start: str, words: str) -> str:
        """Its id."""
        return next((line.split(" · ")[0] for line in call("calendar", start=start).splitlines() if words in line), "none")

    def days() -> list[str]:
        """Those of the piano."""
        book = agenda.Calendars()
        return [f"{one.start:%d %H:%M}" for where in book.all() for one in
                sorted(book.between(where, datetime.now(), datetime.now() + timedelta(days=40)), key=lambda one: one.start) if "Piano" in one.text]

    for here in (False, True):
        clean()
        where = "here" if here else "account"
        call("calendar_add", title="Dentist", start=day(9, "10:00"), here=here)
        call("calendar_add", title="Piano", start=day(3, "18:00"), repeats="weekly", until=day(30), here=here)
        before, piano = days(), day(10)
        trials: tuple[tuple[str, dict[str, object], Callable[[], bool]], ...] = (
                ("moved", {"id": name(day(9), "Dentist"), "do": "move", "start": day(12)}, lambda: "10:00 to 11:00 · Dentist" in seen(day(12))),
                ("renamed", {"id": name(day(9), "Dentist"), "do": "rename", "title": "Doctor, ñ"}, lambda: "Doctor, ñ" in call("calendar", start=day(9))),
                ("cancelled", {"id": name(day(9), "Dentist"), "do": "cancel"}, lambda: "Dentist" not in call("calendar", start=day(9))),
                ("one time moved", {"id": name(piano, "Piano"), "do": "move", "start": day(11, "19:00"), "which": "this"},
                 lambda before=before: days() == [before[0], f"{day(11)[-2:]} 19:00", *before[2:]]),
                ("one time renamed", {"id": name(piano, "Piano"), "do": "rename", "title": "Piano exam", "which": "this"},
                 lambda piano=piano: "Piano exam" in call("calendar", start=piano) and "· Piano ·" in call("calendar", start=day(17))),
                ("one time cancelled", {"id": name(piano, "Piano"), "do": "cancel", "which": "this"}, lambda before=before: days() == [before[0], *before[2:]]),
                ("all moved", {"id": name(piano, "Piano"), "do": "move", "start": day(11, "19:00"), "which": "all"},
                 lambda: days() == [f"{day(n)[-2:]} 19:00" for n in (4, 11, 18, 25)]),
                ("all cancelled", {"id": name(piano, "Piano"), "do": "cancel", "which": "all"}, lambda: not days()))
        for what, args, good in trials:
            said = call("calendar_change", **args)
            ok(f"{where}: {what}", good(), f"{said}\n{days()}")
            said = call("undo")
            ok(f"{where}: {what}, undone", "as it was" in said and days() == before and "10:00 to 11:00 · Dentist" in seen(day(9)),
               f"{said}\n{before}\n{days()}")
    clean()


def connected() -> None:
    """Waits for the account to answer."""
    end = time.monotonic() + 60
    while time.monotonic() < end:
        book = agenda.Calendars()
        theirs = [one for one in book.all() if one.account]
        if theirs and all(book.writes(one) and book.reached(one) for one in theirs):
            print("the account is there")
            return
        time.sleep(0.5)
    sys.exit("the account does not answer")


def notices(minutes: int) -> None:
    """One of each calendar, in so many minutes."""
    at = f"{datetime.now() + timedelta(minutes=minutes):%Y-%m-%dT%H:%M}"
    print(call("remind", text="Local notice", when=at))
    print(call("calendar_add", title="Account notice", start=at))


if __name__ == "__main__":
    # As in Willow: without a loop nobody tells what happens to an account
    threading.Thread(target=GLib.MainLoop().run, daemon=True).start()
    if sys.argv[1] == "connected":
        connected()
    elif sys.argv[1] == "notices":
        notices(int(sys.argv[2]))
    else:
        calendar()
        changes()
        print("All of it passed" if not failed else f"{failed} failed")
        sys.exit(bool(failed))
