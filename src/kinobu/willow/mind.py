"""Claude Code with the tools of this talk: what it is asked, what it does, and what it has to be told before the next order."""

import time
from collections.abc import Callable
from datetime import datetime

from kinobu.willow import (
    agenda,
    claude,
    computer,
    file_changes,
    files,
    loop,
    mail,
    memory,
    projects,
    settings,
    settings_tools,
    shell,
    startup_tools,
    tools,
    web,
    windows,
)
from kinobu.willow.claude import Talk
from kinobu.willow.desk import Ask, Desk, Work
from kinobu.willow.languages import spoken
from kinobu.willow.prompt import gender_note, language_note
from kinobu.willow.server import Calls
from kinobu.willow.tools import DO

# All that Willow can do, and what its window says while it looks
TOOLS = (*settings_tools.TOOLS, *startup_tools.TOOLS, *agenda.TOOLS, *computer.TOOLS, *projects.TOOLS, *memory.TOOLS, *web.TOOLS, *files.TOOLS, *file_changes.TOOLS,
         *mail.TOOLS, *windows.TOOLS, *tools.TOOLS)
LOOKING = {"web_ask": "using_web", "computer": "using_computer", "screen": "looking", "guide": "looking",
           "key_find": "looking", "windows": "looking", "selected": "looking",
           "startup": "looking", "files_find": "looking", "file_read": "looking", "calendar": "using_calendar"}


class Mind:
    """One talk's Claude Code, its desk and the server that brings its calls; another one of the three with each talk (`renew`). All in the
    window's thread."""

    def __init__(self, config: dict, ask: Ask, changed: Callable[[], object], said: Callable[[claude.Event], object]):
        """`config`: the talk's own, as it is at each moment. `ask`: the desk's card. `changed`: a tool begins or ends, or something was
        done. `said`: what Claude Code says of the order that it has now."""
        self.config, self.ask, self.changed, self.said = config, ask, changed, said
        self.door: shell.Door | None = None    # GNOME's, when there is one
        self.answering = False                 # it has an order
        self.turn = 0                          # which one: what comes late, of one that was left, is of nobody
        self.known: dict[str, tuple[float, int]] = {}      # what is gone of the plan, as the agents before this one knew it
        self.agent: Talk | None = None
        self.renew()

    def renew(self) -> None:
        """Nothing said, nothing read and nothing to undo."""
        if self.agent:
            self.close()
        claude.spent.begin()
        self.desk = Desk(self.ask, ())         # `start` gives it its tools
        self.desk.changed = lambda: loop.post(self.changed)
        self.desk.door = self.door
        self.calls = Calls(self.desk)
        self.start()

    def start(self) -> None:
        """Another Claude Code, with the same tools and undos. What it says comes to the window's thread."""
        def tell(event: claude.Event) -> None:
            """From its own thread."""
            loop.post(self.on_event, (agent, self.turn), event)
        if self.agent:
            self.known.update(self.agent.account.limits)
        self.desk.offer(tools.for_mode(TOOLS, self.config["mode"]))      # its instructions are of the mode of now: its tools too
        agent = self.agent = Talk(self.config, self.calls.config, tell)
        self.desk.think = agent.think
        # What it knows of the settings, of the language and of the time
        self.voice, self.manner, self.language, self.timed = self.config["voice"], self.config["persona"], settings.LANG, loop.now()

    def meet(self, door: shell.Door) -> None:
        """GNOME's door is there."""
        self.door = self.desk.door = door

    def on_event(self, whose: tuple[Talk, int], event: claude.Event) -> None:
        """What it says. Of an order that was left, or of another agent, nothing."""
        if whose == (self.agent, self.turn) and self.answering:
            self.said(event)

    def wake(self) -> None:
        """It has to be there for an order: if it ended, or could not go on, another one."""
        if not self.agent.ready():
            self.agent.stop()
            self.start()

    def begin(self, text: str) -> str:
        """The order that is answered from now on. Its language."""
        self.desk.sentence, self.desk.leaving = text, False
        self.desk.language = spoken(text, self.desk.language)
        return self.desk.language

    def send(self, text: str, undone: list[str]) -> bool:
        """What the person said, after what it has to know and was not told. False if it cannot be. `undone`: the tools whose things
        they have undone with the button."""
        return self.agent.send(self.with_notes(text, undone))

    def with_notes(self, text: str, undone: list[str]) -> str:
        """The order as it goes."""
        notes = []
        if gender_note(self.config["voice"]) != gender_note(self.voice):
            notes.append(f"the voice changed; from now on speak of yourself in the {gender_note(self.config['voice'])} form")
            self.voice = self.config["voice"]
        if self.config["persona"] != self.manner:
            self.manner = self.config["persona"]
            notes.append(f"the person asks you to talk like this from now on, which wins over your manner: {self.manner}"
                         if self.manner else "the person no longer asks for another manner of talking: go back to your own")
        if (lang := spoken(text, self.language)) != self.language:
            self.language = lang
            notes.append(language_note(lang))
        if undone:                             # only the tools' names: the rest may have words of others
            notes.append(f"the person has undone with a button what you did with {', '.join(undone)}")
        if loop.now() - self.timed >= 60:      # its instructions have the time, of when it started
            notes.append(f"it is {datetime.now():%A %d %B, %H:%M}")
            self.timed = loop.now()
        return f"(Note from the app: {'; '.join(notes)}.)\n{text}" if notes else text

    def work(self, changes: bool = False) -> Work | None:
        """What a tool is doing now; `changes`: only one that changes something, which is not stopped halfway.
        One that only looks and was left behind does not count."""
        for work in tuple(self.desk.working):
            if work.level >= DO or not changes and not work.cancelled.is_set():
                return work
        return None

    def does(self) -> str:
        """The same in a word (states.Now)."""
        if self.work(changes=True):
            return "changes"
        work = self.work()
        return "" if not self.answering else "looks" if work and work.name in LOOKING else "answers"

    def interrupt(self) -> None:
        """The order that it has is left there."""
        if self.answering:
            self.answering = False
            self.agent.interrupt()             # from here on it says nothing of that order; what it had said is on its way
            self.turn += 1

    def left(self) -> dict[str, tuple[float, int]]:
        """What has gone of each part of the plan (0 to 1), and until when: what this agent knows, or one before it. With a
        key, nothing."""
        known = {**self.known, **self.agent.account.limits} if self.agent.account.payer() == "plan" else {}
        return {name: (gone, until) for name, (gone, until) in known.items() if until > time.time()}

    def close(self) -> None:
        """Nothing is left of it."""
        self.agent.stop()
        self.calls.close()
