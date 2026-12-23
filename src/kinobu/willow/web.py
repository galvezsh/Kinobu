"""The web, apart: pages are read by a helper with no files, no tools and nothing of the talk but one question. It
gives back a short answer, and the talk has no way of its own to send anything to an address."""

import re
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from kinobu import unseen
from kinobu.willow import claude, prompt
from kinobu.willow.settings import t
from kinobu.willow.tools import ASK, LOOK, Done, Plan, Refused, Tool, from_outside, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

READERS = (claude.SEARCH, claude.FETCH)        # all that the helper has
MODEL = "haiku"
LONGEST = 1500                                 # characters of an answer
LONGEST_QUESTION = 400                         # of the model's own: it has to fit on a card, to be read before the yes
TOO_LONG = f"That address is too long to be read before a yes: {LONGEST_QUESTION} characters at most, unless the person says it. Nothing was done."
HOME_NAMES = ("arpa", "home", "internal", "lan", "local", "localdomain", "localhost")
SIGNS = "¿¡?!.,;:()[]{}<>«»\"'“”‘’…*_"         # what may touch an address in a sentence


# --- Addresses ---------------------------------------------------------------------------------------
def site(address: str) -> str:
    """Whose page it is, as it must be shown: in ASCII, where a letter of another alphabet that looks like ours is seen ("xn--…"). Only
    `https`, whole, and with nothing that hides where it goes."""
    try:
        parts = urlsplit(address)
        name = parts.hostname or ""
        host = name.encode("idna").decode()
        if (parts.scheme == "https" and parts.username is None and parts.port in (None, 443) and re.fullmatch(r"[a-z0-9._:-]+", host)
                and (name.isascii() or host.encode().decode("idna") == name)       # else it is of those that a browser reads in another way ("ß")
                and not re.search(r"[\s\\<>\"]", address) and not unseen.SPOKEN.search(address)):
            return host
    except ValueError:
        pass
    raise Refused("Only a whole https:// address will do. Nothing was done.")


def plainly(address: str) -> str:
    """The address with its site in ASCII too: to be shown and to be opened, so that it goes to the site that was read."""
    host, parts = site(address), urlsplit(address)
    return address if host == parts.hostname else address.replace(parts.netloc, host, 1)


def public(host: str) -> bool:
    """False for a number, or for a name that is only of the person's own network (the router, a printer)."""
    _rest, dot, last = host.rpartition(".")
    return bool(dot and re.match("[a-z]", last)) and last not in HOME_NAMES


def found(result: object) -> set[str]:
    """The pages that a search found, those of the web."""
    pages = set()
    for address in claude.links(result):
        try:
            if public(urlsplit(address).hostname or ""):
                pages.add(bare(address))
        except ValueError:
            continue
    return pages


def free(address: str) -> bool:
    """True for a whole address of the web."""
    try:
        return public(site(address))
    except Refused:
        return False


def bare(address: str) -> str:
    """An address to compare: without its scheme nor a last bar, the site in small letters."""
    rest = re.sub("^https?://", "", address, flags=re.I)
    host = re.match(r"[^/?#]*", rest).group()
    return (host.lower() + rest[len(host):]).removesuffix("/")


def said(sentence: str, address: str) -> bool:
    """True if the person said that very address, or only its site and it has nothing after it."""
    return any(bare(piece) == bare(address) for word in sentence.split() for piece in (word, word.strip(SIGNS)))


# --- The helper -----------------------------------------------------------------------------------------
class Pages:
    """Which pages the helper may open. The one it was given and those that a search found, always. One that it knows
    by itself, only while nothing has come back yet: later it may be a page that makes it write an address, with
    words of the person in it."""

    def __init__(self, given: str = "", clean: bool = False):
        """`given`: the page that was asked for. `clean`: nobody but the person can be behind the question."""
        self.known, self.clean = {bare(given)} if given else set(), clean

    def may(self, tool: str, inputs: dict) -> bool:
        """Looks at each call before it is done."""
        if tool != claude.FETCH:
            return tool == claude.SEARCH
        address = str(inputs.get("url"))
        return bare(address) in self.known or self.clean and free(address)

    def saw(self, result: object) -> None:
        """Keeps what a search found. From the first thing that comes back on, what it writes is not only its own."""
        self.clean = False
        self.known |= found(result)


def web_ask(desk: "Desk", as_said: bool = False, question: str = "", address: str = "") -> Plan:
    """One question to the web. With something private read in the talk, words that are not the person's are seen on
    a card and wait for a click; an address that they did not say asks as in `open`."""
    text = desk.sentence.strip() if as_said else " ".join(question.split())
    own = as_said or not text
    if len(text) > LONGEST_QUESTION and not own:
        raise Refused(f"The question is too long: {LONGEST_QUESTION} characters at most. Nothing was asked.")
    theirs = bool(address) and said(desk.sentence, address)
    if address:
        address = plainly(address)             # says why, if it is not whole
        if not free(address):
            raise Refused("That address is not one of the web. Nothing was asked.")
    elif not text:
        raise Refused("There is nothing to ask: as_said, or a question. Nothing was asked.")

    asks = desk.private and not own or address and (desk.private or desk.outside) and not theirs
    clean = as_said or not (desk.private or desk.outside)
    if asks and len(address) > LONGEST_QUESTION:
        raise Refused(TOO_LONG)

    def run(_choice: str) -> Done:
        """Asks it, and waits."""
        pages = Pages(address, clean)
        answer = claude.ask_once(prompt.web(), "\n".join(filter(None, (text, address and f"Read this page: {address}"))),
                                 READERS, MODEL, pages.may, pages.saw, desk.mine.cancelled)
        if not answer:
            raise Refused("The web did not answer: the network may be down. Say so, and make nothing up.")
        return Done(from_outside("web", answer if len(answer) <= LONGEST else f"{answer[:LONGEST]}…"), outside=True)
    return Plan(run, t("ask_web"), tuple(filter(None, (text, address))), level=ASK if asks else None,
                voice_yes=False if desk.private else None, what=t("what_web"))


TOOLS = (
    Tool("web_ask", "Ask the internet: the weather, news, prices, opening hours, anything that changes or that you do not know "
         "for sure. Use as_said: true, and nothing else, whenever what the person has just said can be searched as they said it: "
         "whoever searches knows the date and the person's city already (Will it rain tomorrow? is searched as it is). "
         "question: your own words, only when that is not enough. address: the whole https:// address of a page to read.",
         takes(as_said={"type": "boolean"}, question={"type": "string"}, address={"type": "string"}), LOOK, web_ask),
)
