"""The run: one at a time (lock), a log, blocks in order, each step check → apply → check again."""

import contextlib
import errno
import fcntl
import os
import traceback
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from kinobu import NAME, VERSION
from kinobu.engine.step import REMOVE, REMOVE_USER, Block, Ctx, Heading, Note, Step
from kinobu.errors import E_FILE, E_LOCK, KinobuError, VerifyError
from kinobu.paths import Paths


class Lock:
    """An exclusive lock on a file, held until released (or the process ends, or becomes another version of Kinobu)."""

    def __init__(self, path: Path) -> None:
        """The lock file's path."""
        self.path = path
        self.fd: int | None = None

    def open(self) -> int:
        """The lock's file, made when it is missing. It is in a folder of everybody's: one that another person made is opened
        without O_CREAT, or the kernel refuses it (fs.protected_regular), and a link there is nobody's to follow."""
        try:
            return os.open(self.path, os.O_RDWR | os.O_NOFOLLOW)
        except FileNotFoundError:
            fd = os.open(self.path, os.O_RDWR | os.O_NOFOLLOW | os.O_CREAT, 0o666)
            os.fchmod(fd, 0o666)                       # for the next person, whatever this one's umask
            return fd

    def acquire(self) -> None:
        """Take the lock or stop with E-LOCK when another run holds it."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = None
        try:
            fd = self.open()
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if fd is not None:
                os.close(fd)
            if not isinstance(e, BlockingIOError):
                raise KinobuError(E_LOCK, f"{self.path} cannot be used: {e.strerror}", f"sudo rm {self.path}") from e
            raise KinobuError(E_LOCK, f"{NAME} is already running (another window or another user).",
                              "wait for it to finish, then try again") from None
        self.fd = fd

    def release(self) -> None:
        """Let the lock go."""
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self) -> "Lock":
        """Hold it for as long as the `with`."""
        self.acquire()
        return self

    def __exit__(self, *_error) -> None:
        """And let it go."""
        self.release()


def only_one(paths: Paths, everybody: bool) -> contextlib.ExitStack:
    """One run at a time: of this person always, for what is theirs, and of the whole computer when it is set up for everybody."""
    with contextlib.ExitStack() as held:
        for path in (paths.user_lock, paths.lock) if everybody else (paths.user_lock,):
            held.enter_context(Lock(path))
        return held.pop_all()


def unforeseen(where: str, error: Exception) -> KinobuError:
    """An error that nobody thought of, as one of Kinobu's: what the person sees is never a traceback."""
    if isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.EDQUOT):
        return KinobuError(E_FILE, "The disk is full", "free some space and run it again")
    return KinobuError(E_FILE, f"{where}: {type(error).__name__}: {error}", "the log has the details")


class Runner:
    """Runs blocks against a context and counts what it planned and changed."""

    def __init__(self, ctx: Ctx, blocks: Sequence[Block]) -> None:
        """The context and the blocks of this run, in order."""
        self.ctx = ctx
        self.blocks = list(blocks)
        self.planned = 0
        self.changed = 0
        self.applied: list[tuple[str, bool]] = []    # (step id, always) of every change applied
        self.current_block = ""

    def start_log(self) -> Path:
        """Create the run's log in the user's state folder and point the ui at it."""
        state = self.ctx.sys.files.p(self.ctx.paths.state)
        state.mkdir(parents=True, exist_ok=True)
        log = state / f"{datetime.now():%Y%m%d-%H%M%S}.log"
        self.ctx.ui.log_path = log
        self.ctx.ui.log(f"{NAME} {VERSION} · {datetime.now():%c} · mode: {self.ctx.mode}"
                        f"{' (plan)' if self.ctx.plan else ''} · blocks: {' '.join(b.name for b in self.blocks)}"
                        f" · software: {' '.join(sorted(self.ctx.chosen)) or 'none'}")
        return log

    def run(self) -> None:
        """Every block in order; an error from a mandatory step goes up to the caller."""
        total = len(self.blocks)
        for index, block in enumerate(self.blocks, 1):
            self.current_block = block.title
            self.ctx.ui.current_step = ""
            self.ctx.ui.block_header(index, total, block.title, block.describe(self.ctx))
            try:
                for item in block.steps(self.ctx):
                    self.item(item)
            except KinobuError:
                raise
            except Exception as e:  # noqa: BLE001 - between two steps, while the block looks at the computer
                self.ctx.ui.log(traceback.format_exc())
                raise unforeseen(block.title, e) from e
        self.current_block = ""

    def item(self, item: Step | Heading | Note) -> None:
        """Print a heading or a note, or run a step."""
        ui = self.ctx.ui
        if isinstance(item, Heading):
            ui.step(item.text)
        elif isinstance(item, Note):
            ui.info(item.text)
        else:
            self.step(item)

    def settle(self) -> None:
        """What a step did is in the list, and its temporary files go."""
        self.ctx.sys.ledger.program = ""
        self.ctx.sys.ledger.save()
        self.ctx.sys.files.cleanup()

    def step(self, step: Step) -> None:
        """check → (plan line | apply → check again); optional steps turn failures into warnings."""
        ctx, ui = self.ctx, self.ctx.ui
        if step.root and not ctx.sys.system_writes:
            return
        try:
            change = step.check(ctx)
            if change is None:
                ui.ok(step.title)
                return
            if ctx.plan:
                if step.always and ctx.mode not in (REMOVE, REMOVE_USER):     # runs every time, whatever the computer's state
                    ui.info(f"On every run: {change.text}")
                else:
                    ui.plan(change.text)
                    self.planned += 1
                return
            ui.log(f"  … {change.text}")
            ctx.sys.ledger.program = step.program
            try:
                step.apply(ctx)
            except BaseException:                     # cut or failed, which is what must be told, not that the disk is full too
                with contextlib.suppress(OSError, KinobuError):
                    self.settle()
                raise
            self.settle()
            self.changed += 1
            self.applied.append((step.id, step.always))
            if not step.always:
                after = step.check(ctx)
                if after is not None:
                    raise VerifyError(step.id, after.text)
            ui.ok(step.done or change.text)
        except KinobuError as e:
            if not step.optional:
                raise
            hint = step.hint or e.hint
            ui.warn(f"{step.failed or step.title}: {e.message}" + (f" ({hint})" if hint else ""))
        except Exception as e:  # noqa: BLE001 - an unforeseen failure: a warning or a clean E-FILE, never a traceback
            ui.log(traceback.format_exc())
            error = unforeseen(step.id, e)
            if not step.optional:
                raise error from e
            ui.warn(f"{step.failed or step.title}: {error.message}" + (f" ({step.hint})" if step.hint else ""))
