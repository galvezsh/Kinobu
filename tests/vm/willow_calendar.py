"""Willow's calendar against a pretend account of GNOME's and this computer's own, in the test VM: never elsewhere, for it
writes in the calendars that there are. Usage: willow.sh calendar | willow.sh notices MINUTES (see it)"""

import os
import subprocess
import sys
import threading
import time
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
    return desk.call(tool, args, threading.Event())


def ok(what: str, good: object, said: str = "") -> None:
    """One line."""
    global failed
    failed += not good
    print(f"{'ok  ' if good else 'FAIL'} {what}" + ("" if good else f"\n     {said}"), flush=True)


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
    seen = call("calendar", start=day(0), end=day(39))
    ok("a repeated one, each of its times", seen.count("Piano") == 6, f"{said}\n{seen}")
    said = call("calendar_add", title="Trip", start=day(5), all_day=True, minutes=3 * 1440)
    ok("whole days", "all day · Trip" in call("calendar", start=day(7)) and "Trip" not in call("calendar", start=day(8)), said)
    ok("undone, one by one", all("Taken out" in call("undo") for _ in range(3)) and "SUMMARY" not in files(), "\n".join(line for line in files().splitlines() if "SUMMARY" in line))
    said = call("calendar_add", title="Mine", start=day(6, "12:00"), here=True)
    ok("in this computer's", "only on this computer" in said and "Mine" not in files(), said)
    subprocess.run("systemctl --user stop rad", shell=True, check=True)
    try:
        said = call("calendar_add", title="Lost", start=day(6, "12:00"))
        seen = call("calendar", start=day(6))
        ok("no server: said, and not written", "here: true" in said and "Lost" not in seen, said)
        ok("the rest is read all the same", "Mine" in seen, seen)
    finally:
        subprocess.run(SERVER, shell=True, check=True)
        time.sleep(3)
    ok("undone with everything else in its place", "Taken out" in call("undo"))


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
        print("All of it passed" if not failed else f"{failed} failed")
        sys.exit(bool(failed))
