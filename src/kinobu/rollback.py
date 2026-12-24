"""`kinobu rollback`: back to the Kinobu from before the last update (specs/rollback/). The newer version only
hands over; the older one sets the computer up again its own way (`update --restore`)."""

import os

from kinobu import NAME, VERSION
from kinobu.errors import E_NO_VERSION, KinobuError
from kinobu.paths import Paths, installed_prefix
from kinobu.selfupdate import as_tuple
from kinobu.system import System
from kinobu.ui.term import Ui

ROLLBACK_FROM = "0.5.0"                  # the first version that can be gone back to
LOOKS_FROM = "0.7.0"                     # and the first that looks at what it takes out then: the ones before go by its number alone
UNFINISHED = "unfinished"                # the second line of data/skipped while the older version works


def linked(system: System, paths: Paths) -> str:
    """The version the commands run: the one `current` points at, "" without one."""
    return system.files.read_link(paths.current).rpartition("/")[2]


def set_up(system: System, paths: Paths) -> str:
    """The version that last set this computer up: what its file says or, when a power cut left that empty, the link."""
    said = system.files.read_text(paths.system_version).strip()
    return said if as_tuple(said) else linked(system, paths) or said


def active(system: System, paths: Paths) -> str:
    """The version this computer is at. An update or a way back that was cut leaves the link and the version's
    file different: it is the newer of both."""
    return max(linked(system, paths), set_up(system, paths), key=as_tuple)


def runs_active(system: System, paths: Paths) -> bool:
    """True when this code is the active installed version."""
    return installed_prefix() == paths.prefix and linked(system, paths) == VERSION


def skipped(system: System, paths: Paths) -> str:
    """The version the person went back from, "" when there is none."""
    return system.files.read_text(paths.skipped).partition("\n")[0].strip()


def pending(system: System, paths: Paths) -> bool:
    """True when going back was cut after switch(): this version is the active one and has not finished."""
    lines = system.files.read_text(paths.skipped).splitlines()
    return (runs_active(system, paths) and active(system, paths) == VERSION and lines[:1] != [VERSION]
            and UNFINISHED in lines[1:])


def target(system: System, paths: Paths) -> str:
    """The version to go back to, "" when there is none: the newest one before the active one. When this code is
    an older installed version (the newer one does not start, or a way back was cut), that one."""
    now = active(system, paths)
    if installed_prefix() == paths.prefix and as_tuple(VERSION) < as_tuple(now):
        return VERSION
    older = [n for n in system.files.listdir(paths.versions) if () < as_tuple(n) < as_tuple(now)]
    return max(older, key=as_tuple, default="")


def by_number(system: System, paths: Paths) -> str:
    """The version from before this one, when it is one that takes out all that has a number above its own; "" if not. With
    ROLLBACK_FROM at LOOKS_FROM this goes, and what the list does with it (`Ledger.number`)."""
    older = max((n for n in system.files.listdir(paths.versions) if () < as_tuple(n) < as_tuple(VERSION)), key=as_tuple, default="")
    return older if as_tuple(older) < as_tuple(LOOKS_FROM) else ""


def way_back(system: System, paths: Paths) -> str:
    """The version `kinobu rollback` would bring after this run failed, "" when it could not."""
    to = target(system, paths) if active(system, paths) == VERSION else ""
    return to if as_tuple(to) >= as_tuple(ROLLBACK_FROM) else ""


def check_target(to: str) -> None:
    """Stop when there is no version to go back to, or it would not know how."""
    if not to:
        raise KinobuError(E_NO_VERSION, f"There is no earlier {NAME} on this computer to go back to.",
                          f"{NAME} keeps the version from before the last update")
    if as_tuple(to) < as_tuple(ROLLBACK_FROM):
        raise KinobuError(E_NO_VERSION, f"{NAME} {to} does not know how to come back.",
                          f"kinobu remove takes {NAME} out")


def show(ui: Ui, now: str, to: str) -> None:
    """What comes back, what goes and what stays."""
    ui.section(f"Going back from {NAME} {now} to {to}")
    ui.fact("Comes back", f"{NAME}, its apps, its shortcuts and its part in your agents, as they were in {to}")
    ui.fact("Goes", f"what only {now} had added")
    ui.fact("Stays", "your look, your files, your programs, and Ubuntu and the apps in the version they have now")
    ui.write()
    ui.note(f"kinobu update will not bring {now} again unless you say so.")
    ui.write()


def switch(system: System, paths: Paths, now: str, to: str, execv=os.execv) -> None:
    """Make the older version the active one and let it carry on. In this order, a cut at any point is finished
    by running `kinobu rollback` again."""
    system.proc.sudo_start()
    system.files.put_lasting(paths.skipped, f"{now}\n{UNFINISHED}\n", 0o644, user=False)
    system.files.link(f"versions/{to}", paths.current)
    system.files.put_lasting(paths.system_version, to + "\n", 0o644, user=False)
    system.files.cleanup()
    execv("/bin/sh", ["sh", str(paths.versions / to / "kinobu"), "update", "--restore"])
