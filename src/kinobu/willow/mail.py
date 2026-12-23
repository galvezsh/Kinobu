"""A mail begun in the person's own mail app: they read it and press Send. Nothing here can send, find nor read one."""

import re
import time
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote

from gi.repository import Gio, GLib

from kinobu.willow import memory
from kinobu.willow.settings import t
from kinobu.willow.tools import ASK, DO, Done, Plan, Refused, Tool, plain, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

LONGEST = 8000                                 # characters of its text
ADDRESS = re.compile(r"[^\s@,;:?&=<>()\[\]\"\\%/]+@[\w-]+(\.[\w-]+)+")
GEARY, PLACE = "org.gnome.Geary", "/org/gnome/Geary"
SLOWEST = 8.0                                  # seconds that Geary is waited for
BETWEEN = 2                                    # words that may go between two pieces of an address that is said aloud


def link(to: str, subject: str, text: str) -> str:
    """The address of a mail begun (RFC 6068): the three things and no more, with every sign of theirs written so that
    it cannot add another one ("bcc", a file)."""
    lines = re.sub(r"\r\n|\r|\n", "\r\n", text)
    return f"mailto:{quote(to, safe='@')}?subject={quote(subject, safe='')}&body={quote(lines, safe='')}"


def pieces(text: str) -> list[str]:
    """Its words, to be compared."""
    return [plain(word) for word in re.findall(r"[^\W_]+", text)]


def together(parts: list[str], given: list[str]) -> bool:
    """Whether these were said one after the other, with no more than "punto", "arroba" or "guion bajo" between them."""
    def spelt(word: str, place: int) -> int:
        """Where the words that make this one end, from that place on, or 0: Handy joins and parts them as it likes."""
        joined = ""
        while joined != word and word.startswith(joined) and place < len(given):
            joined, place = joined + given[place], place + 1
        return place if joined == word else 0
    places = set(range(len(given)))
    for part in parts:
        ends = {spelt(part, place) for place in places} - {0}
        places = {end + more for end in ends for more in range(BETWEEN + 1)}
    return bool(places)


def known(desk: "Desk", to: str) -> bool:
    """Whether the address is of the person's: they said it whole ("ana punto vega arroba…"), or it is so in one of the things that
    Willow remembers. One that the model or a page made up is not, nor one made of pieces ("luis", and somebody else's site)."""
    name, _at, site = to.partition("@")
    parts = pieces(name)
    return bool(parts) and any(together([*begins, *pieces(site)], pieces(text)) for begins in (parts, ["".join(parts)])
                               for text in (" ".join(desk.heard), *memory.lines()))


def theirs() -> Gio.AppInfo:
    """The person's mail app, if it would keep what is written in it."""
    app = Gio.AppInfo.get_default_for_type("x-scheme-handler/mailto", False)
    if app is None:
        raise Refused("There is no mail app on this computer. Nothing was opened. Offer to keep the text in a note.")
    # Its accounts are "account_…", and "goa_…" those of GNOME's Settings
    if app.get_id() == f"{GEARY}.desktop" and not any(Path(GLib.get_user_config_dir()).glob("geary/*/geary.ini")):
        raise Refused("Their mail app, Geary, has no account yet, and would lose the text. Nothing was opened: the account is "
                      "added in Geary itself. Offer to keep the text in a note.")
    return app


def web_page(app: Gio.AppInfo) -> bool:
    """True if it is a browser: the mail is a page, which gets the text as it opens."""
    return any(app.get_id() == one.get_id() for one in Gio.AppInfo.get_all_for_type("x-scheme-handler/https"))


def wake() -> None:
    """Geary loses a mail that it is asked for while it starts (facts.md): it is started first, without its window, and
    waited for. Open already, or behind, as Kinobu leaves it, there is nothing to wait for."""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def ask(name: str, path: str, method: str, args: GLib.Variant | None = None) -> object:
        """One answer of the bus or of Geary."""
        return bus.call_sync(name, path, *method.rsplit(".", 1), args, None, Gio.DBusCallFlags.NONE, int(SLOWEST * 1000), None).unpack()[0]
    if ask("org.freedesktop.DBus", "/", "org.freedesktop.DBus.NameHasOwner", GLib.Variant("(s)", (GEARY,))):
        return
    began = time.monotonic()
    ask("org.freedesktop.DBus", "/", "org.freedesktop.DBus.StartServiceByName", GLib.Variant("(su)", (GEARY, 0)))
    # Its parts are there a moment before its accounts, which nothing tells of: as long again, for a slow computer
    while 'name="plugin"' not in ask(GEARY, PLACE, "org.freedesktop.DBus.Introspectable.Introspect") and time.monotonic() - began < SLOWEST:
        time.sleep(0.05)
    time.sleep(max(1.0, time.monotonic() - began))


def mail_new(desk: "Desk", subject: str, text: str, to: str = "") -> Plan:
    """The address, the subject and the text, in their place."""
    to, subject = to.strip(), " ".join(subject.split())
    if to and not ADDRESS.fullmatch(to):
        raise Refused("to is one e-mail address, or nothing. Nothing was opened.")
    if not text.strip() or len(text) > LONGEST:
        raise Refused(f"The text of a mail has from 1 to {LONGEST} characters. Nothing was opened.")
    app, made_up = theirs(), bool(to) and not known(desk, to)
    if made_up:
        to = ""

    def run(_choice: str) -> Done:
        """Geary is asked through D-Bus, so nothing of it is in the list of processes. Another app may get it in its command
        line, as from any link: there is no other way for all of them."""
        try:
            if app.get_id() == f"{GEARY}.desktop":
                wake()
            app.launch_uris([link(to, subject, text)], None)
        except GLib.Error as error:
            raise Refused(f"The mail app could not be opened: {error.message}") from error
        said = "It is open in their mail app. Nothing has been sent: the person reads it and presses Send."
        if made_up:
            said += " The address is empty, because the person has not said it: tell them to write it there."
        elif not to:
            said += " It has no address: tell them to write it there."
        return Done(said)
    named = f"{t('did_mail')}: {subject or to}".removesuffix(": ")
    if web_page(app) and (desk.private or desk.outside):       # as with any address (computer.address)
        return Plan(run, t("ask_mail").format(app=app.get_name()), tuple(one for one in (to, subject, text) if one), level=ASK,
                    voice_yes=False if desk.private else None, what=named)
    return Plan(run, named, (text,))


WORDS = {"type": "string"}
TOOLS = (
    Tool("mail_new", "Begin a mail in the person's own mail app, for them to read and send: you cannot send one, nor find or read "
         "those they have (say so; do not open the app unless they ask for it). to: one address, only if the person said it or asked "
         "you to remember it, never a guess; without it, leave it out and the person writes it there. subject: a few words. text: the "
         "whole mail, as the person would write it.",
         takes(("subject", "text"), to=WORDS, subject=WORDS, text=WORDS), DO, mail_new),
)
