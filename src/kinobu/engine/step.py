"""Steps, blocks and the context every step gets."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from kinobu.check import Hardware
from kinobu.paths import Paths
from kinobu.system import System
from kinobu.ui.term import Ui

INSTALL, UPDATE, USER, USER_UPDATE = "install", "update", "user", "user-update"
REMOVE, REMOVE_USER = "remove", "remove-user"
RESTORE = "restore"                      # `kinobu rollback`: an update without Ubuntu, the apps and the agents


@dataclass(frozen=True)
class Change:
    """What a check found different: one line for the user (in `plan` and after the change)."""

    text: str


@dataclass
class Ctx:
    """Everything a step gets: where things go, the machine, the screen and the choices of this run."""

    paths: Paths
    sys: System
    ui: Ui
    mode: str = INSTALL
    plan: bool = False
    chosen: set[str] = field(default_factory=set)
    hw: Hardware = field(default_factory=Hardware)
    blocks: tuple[str, ...] = ()
    kept: tuple[str, ...] = ()               # a removal: the person's own themes, pictures and sounds that stay

    @property
    def user_mode(self) -> bool:
        """True in `kinobu user` runs: only the user's own folder is touched."""
        return self.mode in (USER, USER_UPDATE, REMOVE_USER)

    @property
    def updating(self) -> bool:
        """True when this run brings an existing setup up to date."""
        return self.mode in (UPDATE, USER_UPDATE, RESTORE)

    def left_out(self, kind: str, name: object) -> bool:
        """True when the person took out what Kinobu had put, and it has to stay so: in an update. An install puts it back: it is
        the way to have all of Kinobu's again."""
        return self.updating and self.sys.ledger.undone(kind, name)

    @property
    def first(self) -> bool:
        """True when this user has not been set up yet: what is only a beginning is theirs from then on."""
        return not self.sys.files.is_file(self.paths.user_version)

    def planned(self, block: str) -> bool:
        """True when a block runs in this run."""
        return block in self.blocks

    def is_chosen(self, software: str) -> bool:
        """True when the user picked this software in the menus."""
        return software in self.chosen


@dataclass
class Step:
    """One desired thing: check (never changes anything) → apply → check again."""

    id: str
    title: str                                   # shown when already as wanted
    check: Callable[[Ctx], Change | None]
    apply: Callable[[Ctx], None]
    done: str = ""                               # shown after the change (default: the change's text)
    optional: bool = False                       # a failure is a warning; the run goes on
    failed: str = ""                             # what could not be done, when an optional step fails ("X could not be installed")
    hint: str = ""                               # what to do then
    always: bool = False                         # an action, not a state: no check after it
    root: bool = False                           # needs administrator rights: skipped in user runs
    program: str = ""                            # the program it belongs to (catalogue.py): it goes with it


@dataclass(frozen=True)
class Heading:
    """A line that starts a group of steps (→ in the run)."""

    text: str


@dataclass(frozen=True)
class Note:
    """A detail for the user (·)."""

    text: str


Item = Step | Heading | Note


@dataclass(frozen=True)
class Block:
    """A part of the setup; steps() is a generator, so later steps see what earlier ones did."""

    name: str
    title: str
    desc: str
    steps: Callable[[Ctx], Iterable[Item]]
    update_desc: str = ""
    extra: bool = False                          # nothing after it needs it: what fails in it is a warning, and the run goes on

    def describe(self, ctx: Ctx) -> str:
        """What the block does in this run."""
        return self.update_desc if ctx.updating and self.update_desc else self.desc


def already(_: Ctx) -> Change | None:
    """A check for actions with no state to compare: never done."""
    return None
