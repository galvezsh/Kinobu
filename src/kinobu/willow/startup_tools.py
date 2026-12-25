"""Willow's hands on what opens at the login: the installed apps, and no command. The same files as Grove's page (apps/startup.py)."""

from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING

from gi.repository import GioUnix

from kinobu.apps import startup
from kinobu.apps.i18n import texts
from kinobu.willow import computer
from kinobu.willow.settings import LANG, t
from kinobu.willow.settings_tools import same
from kinobu.willow.tools import DO, Done, Plan, Refused, Tool, from_outside, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

SAID = texts("startup", LANG)              # the words of its page


def those(app: str) -> tuple[list[startup.Entry], GioUnix.DesktopAppInfo | None]:
    """The entries that open what is called so, and the installed app of that name, if there is one."""
    every, wanted = startup.entries(), startup.plain(app).strip()
    named = [one for one in every if wanted and startup.plain(one.name) == wanted]
    try:
        found = computer.find_app(app)
    except Refused:
        if named:
            return named, None
        raise
    apps = startup.installed()
    return [one for one in every if one in named or (its := startup.app_of(one, apps)) and its.get_id() == found.get_id()], found


def looked() -> Plan:
    """What opens, and what is off. Their names are of whoever wrote the files."""
    def run(_choice: str) -> Done:
        """One in each line."""
        lines = [f"{one.name}: " + ("it does not open: not installed or not well written" if one.gone() or one.broken() else
                                    "off" if not one.on else f"opens {one.command.wait} seconds after the login" if one.command.wait else "opens at the login")
                 for one in startup.entries()]
        return Done(from_outside("startup apps", "\n".join(lines)) if lines else "Nothing of the person's opens at the login.", outside=bool(lines))
    return Plan(run, SAID["yours"], only_looks=True)


def at_login(_desk: "Desk", do: str, app: str = "", wait: int | None = None) -> Plan:
    """An app that opens at the login, one that does no longer, or which ones do."""
    if do == "what":
        return looked()
    if wait is not None and not 0 <= wait <= startup.LONGEST:
        raise Refused(f"It waits {startup.LONGEST} seconds at most. Nothing was done.")
    there, found = those(app)
    there = [one for one in there if not one.broken()]
    name = found.get_name() if found else there[0].name if there else app
    if do == "off" and not any(one.on for one in there):
        raise Refused(f"{name} does not open at the login. Nothing was done. If it still does, it does so by itself: look in its own settings.")
    if do == "open" and not there and not found:
        raise Refused("Only an installed app can be put here. A command, the person writes it in Grove (settings_open, startup).")
    # One is enough to open it: the one that is on, or the first; all of them, to stop it
    chosen = [one for one in there if one.on] if do == "off" else ([one for one in there if one.on] or there)[:1]
    seconds = wait if wait is not None else chosen[0].command.wait if chosen else 0

    def run(_choice: str) -> Done:
        """Written, looked at again, and how to put it back."""
        before = [one.kept() for one in chosen]
        try:
            for one in chosen:
                if do == "open" and one.command.wait != seconds:
                    one.runs(replace(one.command, wait=seconds))
                if one.on != (do == "open"):
                    one.turn(do == "open")
            if not chosen:
                made = startup.add_app(found, seconds)
                before = [startup.Taken(made.path, "", b"")]
        except OSError as error:
            for one in before:                                 # of two, the one that was written
                with suppress(OSError):
                    one.over()
            raise Refused(f"It could not be saved: {error.strerror or error}. Nothing was done.") from error
        now = lambda: [one.path.read_bytes() if one.path.exists() else b"" for one in before]  # noqa: E731
        after = now()

        def undo() -> str:
            """Unless somebody has changed one of them since."""
            same(now, after)
            for one in before:
                one.over()
            return f"{name}: as it was before."
        return Done(f"{name} opens {f'{seconds} seconds after' if seconds else 'at'} the login." if do == "open" else f"{name} no longer opens at the login.", undo)
    detail = SAID["off" if do == "off" else "on" if not seconds else "after_one" if seconds == 1 else "after"].format(n=seconds)
    return Plan(run, f"{t('did_startup')}: {name}", detail=detail)


TOOLS = (
    Tool("startup", "The apps that open by themselves when the person logs in (turns the computer on): open one from now on, turn one off, or what there is. "
         f"wait: the seconds that it waits first, 0 to {startup.LONGEST}, only if it is said. It opens nothing now.",
         takes(("do",), do={"type": "string", "enum": ["open", "off", "what"]}, app={"type": "string"}, wait={"type": "integer"}), DO, at_login),
)
