"""The web, apart: pages are read by a helper with no files, no tools and nothing of the talk but one question. It
gives back a short answer, and the talk has no way of its own to send anything to an address."""

import re
import unicodedata
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from kinobu.willow import claude, prompt
from kinobu.willow.settings import t
from kinobu.willow.tools import ASK, LOOK, Done, Plan, Refused, Tool, from_outside, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

READERS = ("WebSearch", "WebFetch")            # all that the helper has
MODEL = "haiku"
LONGEST = 1500                                 # characters of an answer
LONGEST_QUESTION = 400                         # of the model's own: it has to fit on a card, to be read before the yes
HOME_NAMES = ("arpa", "home", "internal", "lan", "local", "localdomain", "localhost")
SIGNS = "¿¡?!.,;:()[]{}<>«»\"'“”‘’…*_"         # what may touch an address in a sentence


# --- Addresses ---------------------------------------------------------------------------------------
def site(address: str) -> str:
    """Whose page it is, as it must be shown. Only `https`, whole, and with nothing that hides where it goes."""
    try:
        parts = urlsplit(address)
        if (parts.scheme == "https" and parts.hostname and parts.username is None and parts.port in (None, 443)
                and not re.search(r"[\\<>\"]", address) and not any(unicodedata.category(sign)[0] in "CZ" for sign in address)):
            # In ASCII: a letter of another alphabet that looks like ours is seen ("xn--…")
            return parts.hostname.encode("idna").decode()
    except ValueError:
        pass
    raise Refused("Only a whole https:// address will do. Nothing was done.")


def public(host: str) -> bool:
    """False for a number, or for a name that is only of the person's own network (the router, a printer)."""
    _rest, dot, last = host.rpartition(".")
    return bool(dot and re.match("[a-z]", last)) and last not in HOME_NAMES


def found(result: object) -> set[str]:
    """The pages that a search of Claude Code's found: its own list, never what is written in a text."""
    pages = set()
    for group in (result.get("results") or ()) if isinstance(result, dict) else ():
        for link in (group.get("content") or ()) if isinstance(group, dict) else ():
            try:
                if public(urlsplit(link["url"]).hostname or ""):
                    pages.add(bare(link["url"]))
            except (AttributeError, KeyError, TypeError, ValueError):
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
        if tool != "WebFetch":
            return tool == "WebSearch"
        address = str(inputs.get("url"))
        return bare(address) in self.known or self.clean and free(address)

    def saw(self, result: object) -> None:
        """Keeps what a search found. From the first thing that comes back on, what it writes is not only its own."""
        if result is not None:
            self.clean = False
            self.known |= found(result)


def web_ask(desk: "Desk", as_said: bool = False, question: str = "", address: str = "") -> Plan:
    """One question to the web. With something private read in the talk, words that are not the person's are seen on
    a card and wait for a click; an address that they did not say asks as in `open`."""
    text = desk.sentence.strip() if as_said else " ".join(question.split())
    own = as_said or not text
    if len(text) > LONGEST_QUESTION and not own:
        raise Refused(f"The question is too long: {LONGEST_QUESTION} characters at most. Nothing was asked.")
    if not own and any(unicodedata.category(sign)[0] == "C" for sign in text):
        raise Refused("The question has signs that are not seen. Nothing was asked.")
    if address:
        site(address)                          # says why, if it is not whole
        if not free(address):
            raise Refused("That address is not one of the web. Nothing was asked.")
    elif not text:
        raise Refused("There is nothing to ask: as_said, or a question. Nothing was asked.")

    asks = desk.private and not own or address and (desk.private or desk.outside) and not said(desk.sentence, address)
    clean = as_said or not (desk.private or desk.outside)

    def run(_choice: str) -> Done:
        """Asks it, and waits."""
        pages = Pages(address, clean)
        answer = claude.ask_once(prompt.web(), "\n".join(filter(None, (text, address and f"Read this page: {address}"))),
                                 READERS, MODEL, pages.may, pages.saw)
        if not answer:
            raise Refused("The web did not answer: the network may be down. Say so, and make nothing up.")
        return Done(from_outside("web", answer if len(answer) <= LONGEST else f"{answer[:LONGEST]}…"), outside=True)
    return Plan(run, t("ask_web"), tuple(filter(None, (text, address))), level=ASK if asks else None,
                voice_yes=False if desk.private else None, what=t("what_web"))


TOOLS = (
    Tool("web_ask", "Ask the internet: the weather, news, prices, opening hours, anything that changes or that you do not know "
         "for sure. Use as_said: true, and nothing else, whenever what the person has just said can be searched as they said it. "
         "question: your own words, only when that is not enough. address: the whole https:// address of a page to read.",
         takes(as_said={"type": "boolean"}, question={"type": "string"}, address={"type": "string"}), LOOK, web_ask),
)
