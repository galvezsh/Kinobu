"""Willow's hands on the windows and the text of the person: what is selected, what is copied, and writing in an app. All of
it through the door of Kinobu's extension (shell.Door), which `desk.door` is."""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from gi.repository import Gio

from kinobu.willow.languages import spoken
from kinobu.willow.settings import LANGUAGE_NAMES, t
from kinobu.willow.shell import Door, NoDoor, Secret
from kinobu.willow.tools import ASK, DO, LOOK, Done, Plan, Refused, Tool, from_outside, plain, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

MOST = 20_000                                  # characters of what is selected or copied
GLIMPSE = 200                                  # and those of what was copied that its card shows
SOON = 2.0                                     # seconds for a window to come in front
GOES = 3.0                                     # and for one to close, if it asks nothing
ONE_UNDO = 60                                  # seconds that Ctrl+Z is surely of what Willow wrote
NO_DOOR = ("The windows and the text of other apps cannot be reached: Kinobu's extension is not running in GNOME, or the screen is "
           "locked. ")


@dataclass(frozen=True)
class Read:
    """What was selected, and where."""

    text: str
    window: dict | None


@contextmanager
def reaching(desk: "Desk", after: str = "Nothing was done.") -> Iterator[Door]:
    """The door. `Refused` if it is not there. `after`: what is true then."""
    if desk.door is None:
        raise Refused(NO_DOOR + after)
    try:
        yield desk.door
    except Secret as why:
        raise Refused("What the person copied comes from their password manager, and you are never given it: say so. " + after) from why
    except NoDoor as why:
        raise Refused(NO_DOOR + after) from why


# --- Windows -------------------------------------------------------------------------------------------
def described(desk: "Desk", window: dict, all_of_them: dict) -> str:
    """One window, in one line for the model."""
    return " · ".join(filter(None, (
        desk.names.of("w", window["id"], window), window["name"] or "?", window["title"][:80], window["front"] and "in front",
        "minimized" if window["minimized"] else "full screen" if window["full"] else window["maximized"] and "maximized",
        not window["everywhere"] and window["workspace"] != all_of_them["workspace"] and f"in workspace {window['workspace'] + 1}",
        all_of_them["screens"] > 1 and f"screen {window['screen'] + 1}")))


def windows(desk: "Desk") -> Plan:
    """What is open."""
    def run(_choice: str) -> Done:
        """Asks GNOME."""
        with reaching(desk) as door:
            there = door.windows()
        if not there["windows"]:
            return Done("No window is open.")
        lines = "\n".join(described(desk, window, there) for window in there["windows"])
        return Done(f"{from_outside('windows', lines)}\nWorkspace {there['workspace'] + 1} of {there['workspaces']} is seen.", outside=True)
    return Plan(run)


def chosen(desk: "Desk", there: dict, which: str) -> dict:
    """The window that is meant: by its id, `front`, or the name of its app. `Refused` if it is none, or more than one."""
    known = desk.names.thing(which.strip(), dict)
    if known:
        if now := next((one for one in there["windows"] if one["id"] == known["id"]), None):
            return now
        raise Refused("That window is no longer there. Nothing was done.")
    wanted, browser = plain(which), Gio.AppInfo.get_default_for_type("x-scheme-handler/https", False)
    tests = (
        lambda one: wanted == "front" and one["front"],
        lambda one: wanted in (plain(one["name"]), plain(one["app"].removesuffix(".desktop").rsplit(".", 1)[-1])),
        lambda one: wanted == "terminal" and one["terminal"],
        lambda one: wanted in ("browser", "webbrowser") and browser and one["app"] == browser.get_id(),
        lambda one: wanted in plain(one["name"]),
        lambda one: wanted in plain(one["title"]),
    )
    for fits in tests if wanted else ():
        found = [one for one in there["windows"] if fits(one)]
        if len(found) == 1:
            return found[0]
        if found:
            raise Refused("More than one window is that one; use the id:\n" + from_outside(
                "windows", "\n".join(described(desk, one, there) for one in found)) + "\nNothing was done.", outside=True)
    raise Refused("There is no such window: look at them with windows. Nothing was done.")


def front(there: dict) -> dict | None:
    """The one in front, Willow aside."""
    return next((one for one in there["windows"] if one["front"]), None)


def window(desk: "Desk", window: str, do: str) -> Plan:
    """Moves one, or brings it. Several in the same order are undone together."""
    with reaching(desk) as door:
        there = door.windows()
    was, before = chosen(desk, there, window), front(there)

    def run(_choice: str) -> Done:
        """As its title bar does."""
        with reaching(desk) as door:
            if not door.act(was["id"], do):
                raise Refused("That cannot be done with that window: it does not change its size, or there is no other workspace or "
                              "screen on that side. Nothing was done.")
        return Done("Done.", undo, joins=True)

    def undo() -> str:
        """Where it was, with the size, the state and the workspace of before."""
        with reaching(desk, "Nothing was touched.") as door:
            if not door.put(was):
                raise Refused("That window is no longer there. Nothing was touched.")
            if do == "front" and before and before["id"] != was["id"]:
                door.act(before["id"], "front")
        return f"The window of {was['name'] or 'that app'} is as it was."
    return Plan(run, t(f"window_{do}").format(app=was["name"] or was["title"][:40] or "?"))


def window_close(desk: "Desk", window: str) -> Plan:
    """Closes one, with a click, for it cannot be undone (D24)."""
    with reaching(desk) as door:
        one = chosen(desk, door.windows(), window)
    title, app = one["title"][:80] or "?", one["name"] or "?"

    def run(_choice: str) -> Done:
        """As its button does: an app with something unsaved asks by itself."""
        with reaching(desk) as door:
            if not door.act(one["id"], "close"):
                raise Refused("That window is no longer there, or it has no way to be closed.")
            if soon(lambda: all(other["id"] != one["id"] for other in door.windows()["windows"]), GOES):
                return Done("It is closed.")
        return Done("It was told to close, and it is still open: it may be asking something, as what to do with what is not saved. "
                    "Tell the person to look at it.")
    return Plan(run, t("ask_close").format(title=title, app=app), what=t("what_close").format(title=title))


def soon(good: Callable[[], object], seconds: float) -> bool:
    """Waits until it is so, no longer than that."""
    end = time.monotonic() + seconds
    while not good():
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


# --- Text ----------------------------------------------------------------------------------------------
def same_language(text: str) -> str:
    """What the model is told of the language of a text to be written again: by its name when it is clear, or now and then it goes in the
    one that is spoken."""
    name = LANGUAGE_NAMES.get(spoken(text[:MOST], ""), "")
    return f"\n(This text is in {name}: what you write in its place is in {name} too, whatever you two speak.)" if name else \
        "\n(What you write in its place goes in the language of this text, whatever you two speak.)"


def selected(desk: "Desk", **inputs: str) -> Plan:
    """What the person has selected, or copied. Where it was selected is kept, for `write`."""
    copied = inputs.get("from") == "clipboard"

    def run(_choice: str) -> Done:
        """Asks GNOME."""
        with reaching(desk) as door:
            text = door.clipboard() if copied else door.selected()
            where = None if copied else front(door.windows())
        if not text.strip():
            return Done("There is no text in the clipboard: say so." if copied else
                        "Nothing is selected: say so, and that they select the text and ask again.")
        if not copied:
            desk.read = Read(text, where)
        more = f"\n(There are {len(text) - MOST} characters more.)" if len(text) > MOST else ""
        more += "" if copied else same_language(text)
        return Done(from_outside("copied text" if copied else "selected text", text[:MOST]) + more, private=True, outside=True)
    return Plan(run)


def into_clipboard(door: Door, text: str) -> int:
    """Text to the clipboard; the number that gives back what there was."""
    kept = door.keep()
    door.copy(text)
    return kept


def giving(desk: "Desk", text: str, kept: int) -> Callable[[], str]:
    """The undo of what was copied: the clipboard of before, unless the person copied something since."""
    def undo() -> str:
        """Looks first."""
        with reaching(desk, "Nothing was touched.") as door:
            if door.clipboard() != text:
                raise Refused("Something else was copied since. Nothing was touched.")
            if not door.give(kept):
                raise Refused("What there was is no longer kept. Nothing was touched.")
        return "The clipboard has what it had before."
    return undo


def copy(desk: "Desk", text: str) -> Plan:
    """To the clipboard, for the person to paste."""
    if not text.strip():
        raise Refused("There is no text to copy. Nothing was done.")

    def run(_choice: str) -> Done:
        """What there was is kept."""
        with reaching(desk) as door:
            kept = into_clipboard(door, text)
        return Done("It is copied: the person pastes it with Ctrl+V.", giving(desk, text, kept))
    line = " ".join(text.split())
    return Plan(run, t("did_copy"), (text,), detail=f"{line[:GLIMPSE]}… (+{len(line) - GLIMPSE})" if len(line) > GLIMPSE else line)


def write(desk: "Desk", text: str, where: str = "selected") -> Plan:
    """In the place of what `selected` read, in its own window, or where the cursor is. If that cannot be, to the clipboard."""
    if not text.strip():
        raise Refused("There is no text to write. Nothing was done.")
    read = desk.read if where == "selected" else None
    if where == "selected" and read is None:
        raise Refused("Nothing selected was read in this talk: call selected first, or, only if the person asked to write where "
                      "the cursor is, use where: cursor. Nothing was done.")
    if read and len(read.text) > MOST:         # what it did not see would go with the rest
        raise Refused(f"What is selected has more than the {MOST} characters that you read, so nothing is put in its place. Nothing was "
                      "done: the person can select a shorter part, or you can give the text with copy.")
    with reaching(desk) as door:
        there = door.windows()
    target = next((one for one in there["windows"] if read.window and one["id"] == read.window["id"]), None) if read else front(there)
    if target and target["terminal"]:
        raise Refused("Willow does not write in a terminal, where a line may be an order. Nothing was done: offer to copy it, with copy.")
    if not read and not target:
        raise Refused("No window is in front, so there is nowhere to write. Nothing was done: offer to copy it, with copy.")
    app = target["name"] or "?" if target else ""

    def copied(door: Door, why: str) -> Done:
        """It could not go where it had to."""
        kept = into_clipboard(door, text)
        return Done(f"It was NOT written: {why}. It is in the clipboard instead: tell the person, who can paste it with Ctrl+V.",
                    giving(desk, text, kept), what=t("did_copy"))

    def run(_choice: str) -> Done:
        """Looks again at where it goes: they may have gone on working while they were asked."""
        with reaching(desk) as door:
            if not target:
                return copied(door, "the window where it was selected is closed")
            number = target["id"]
            if read:
                if not front_now(door, number) and not (door.act(number, "front") and soon(lambda: front_now(door, number), SOON)):
                    return copied(door, "the window where it was selected is closed, or does not come in front")
                if door.selected() != read.text:
                    return copied(door, "what was selected has changed")
            if not door.type(number, text):
                return copied(door, "another window came in front, or there is nothing there that takes text")
            turn = door.windows()["turn"]
        desk.read = None
        return Done(f"It is written in {app}.", unwriting(desk, number, turn, read.text if read else ""))
    say = t("ask_replace" if read else "ask_write").format(app=app) if target else t("ask_copy")
    return Plan(run, say, (text,), what=t("what_write").format(app=app) if target else t("did_copy"), can_undo=True)


def front_now(door: Door, number: int) -> bool:
    """Whether it is that one."""
    there = front(door.windows())
    return bool(there) and there["id"] == number


def unwriting(desk: "Desk", number: int, turn: int, before: str) -> Callable[[], str]:
    """The undo of what was written: one Ctrl+Z, while it is sure that it takes back that and nothing else (the door also looks
    that nothing was typed after it, where the app tells GNOME). If not, the text of before goes to the clipboard."""
    end = time.monotonic() + ONE_UNDO

    def undo() -> str:
        """Looks first."""
        with reaching(desk, "Nothing was touched.") as door:
            there = door.windows()
            if time.monotonic() < end and there["turn"] == turn and front_now(door, number) and door.press(number, "undo"):
                return "Ctrl+Z was pressed there, so what was written is gone and the text of before is back."
            if not before:
                raise Refused("It is not sure any more that a Ctrl+Z would take back only that. Nothing was touched: the person can do "
                              "it there.")
            door.copy(before)
        return ("It was NOT taken out of the app, for something else may have been typed since. The text of before is in the "
                "clipboard: tell the person, who can paste it where it was.")
    return undo


WORDS = {"type": "string"}
WHICH = {"type": "string", "description": "its id in windows, the name of its app, browser, terminal, or front (the one in front)"}
TOOLS = (
    Tool("windows", "The windows that are open, with the id of each one.", takes(), LOOK, windows),
    Tool("window", "Bring a window to the front, put it in the left or right half of the screen, maximize it, minimize it, or take it to "
         "the next or previous workspace or to the other screen. One call for each window.",
         takes(("window", "do"), window=WHICH, do={"type": "string", "enum": [
             "front", "left", "right", "maximize", "minimize", "next_workspace", "previous_workspace", "other_screen"]}), DO, window),
    Tool("window_close", "Close a window.", takes(("window",), window=WHICH), ASK, window_close, voice_yes=False),
    Tool("selected", "The text that the person has selected in any app, or, with from: clipboard, what they copied. When they ask to "
         "change, translate or explain \"this\" and do not say what, it is what they have selected, and not your last answer.", takes(**{"from": {"type": "string", "enum": ["selection", "clipboard"]}}), LOOK, selected),
    Tool("write", "Write text in the person's app. After selected, it takes the place of what was selected: for correcting, translating "
         "or rewriting it, in its own language unless they ask for another. where: cursor, only if they ask to write something new "
         "where they are. The window shows the text and asks, so do not read it aloud.",
         takes(("text",), text=WORDS, where={"type": "string", "enum": ["selected", "cursor"]}), ASK, write),
    Tool("copy", "Put a text of yours in the clipboard, only when the person asks you to copy it. What they copied is read "
         "with selected.", takes(("text",), text=WORDS), DO, copy),
)
