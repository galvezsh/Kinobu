"""Helpers the blocks share: steps for files and settings, rendering text files from files/."""

import re
from collections.abc import Callable

from kinobu.engine.step import Change, Ctx, Note, Step
from kinobu.errors import E_APT, KinobuError
from kinobu.paths import files_dir

MARK = re.compile(r"@([A-Z][A-Z0-9_]*)@")
AGAIN = "kinobu update tries again"         # the hint of what can wait, and that the next update brings
LATER = "kinobu install tries again"        # the one of what an update does not bring


def render(name: str, **values: object) -> str:
    """A text file of files/ with its @NAME@ marks filled (text files only, never code)."""
    text = (files_dir() / name).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(f"@{key}@", str(value))
    return text.rstrip("\n") + "\n"          # one final newline


def unfilled(text: str) -> list[str]:
    """Marks left in a rendered text (tests use it)."""
    return MARK.findall(text)


def as_bytes(content: str | bytes) -> bytes:
    """Content as bytes."""
    return content.encode() if isinstance(content, str) else content


def mode_of(ctx: Ctx, path: str) -> int | None:
    """A file's permission bits, None when it is missing."""
    try:
        return ctx.sys.files.p(path).stat().st_mode & 0o7777
    except OSError:
        return None


def system_file(id: str, path: str, content: Callable[[Ctx], str | bytes] | str | bytes, title: str,
                mode: int = 0o644, done: str = "", optional: bool = False, failed: str = "") -> Step:
    """A system file with this content and mode (written with sudo when needed)."""
    get = content if callable(content) else (lambda ctx: content)

    def check(ctx: Ctx) -> Change | None:
        """Different content or mode → a change."""
        raw = as_bytes(get(ctx))
        if ctx.sys.files.read_bytes(path) == raw and mode_of(ctx, path) == mode:
            return None
        return Change(done or title)

    def apply(ctx: Ctx) -> None:
        """Write it; systemd reads the ones that are its own."""
        ctx.sys.files.put(path, get(ctx), mode)
        if path.startswith("/etc/systemd/"):
            ctx.sys.reload_units("user" if path.startswith("/etc/systemd/user/") else "system")

    return Step(id, title, check, apply, done=done, optional=optional, failed=failed, root=True)


def user_file(id: str, path: str, content: Callable[[Ctx], str | bytes] | str | bytes, title: str,
              done: str = "", optional: bool = False, failed: str = "") -> Step:
    """A file in the user's folder with this content."""
    get = content if callable(content) else (lambda ctx: content)

    def check(ctx: Ctx) -> Change | None:
        """Different content → a change."""
        return None if ctx.sys.files.read_bytes(path) == as_bytes(get(ctx)) else Change(done or title)

    return Step(id, title, check, lambda ctx: ctx.sys.files.put_user(path, get(ctx)), done=done,
                optional=optional, failed=failed)


def unless_out(ctx: Ctx, kind: str, name: object, what: str, step: Step) -> Step | Note:
    """A step, or a line that says that the person took out what it puts, and that it stays so."""
    return Note(f"{what}: you took it out, and it stays so (kinobu install puts it back)") if ctx.left_out(kind, name) else step


def packages_step(id: str, title: str, packages: Callable[[Ctx], list[str]], done: str = "",
                  lean: bool = False, optional: bool = False, failed: str = "", hint: str = "", program: str = "", whole: bool = False) -> Step:
    """APT packages installed (missing ones only); lean: without the ones they only recommend. The ones that no source has, or
    that clash with what the computer has, are a warning and the rest are put; whole: they are one thing, and the step fails."""
    left: set[str] = set()                                  # told already

    def missing(ctx: Ctx) -> tuple[list[str], list[str]]:
        """(the ones to install, the ones that no source has); not the ones that the person took out, if Kinobu can go on without."""
        return ctx.sys.apt.missing([name for name in packages(ctx) if name not in left and not (optional and ctx.left_out("apt", name))])

    def check(ctx: Ctx) -> Change | None:
        """What is not there → a change, also when no source has it: it must not pass for installed."""
        todo, nobody = missing(ctx)
        return Change(f"Install: {' '.join(todo + nobody)}") if todo or nobody else None

    def apply(ctx: Ctx) -> None:
        """Install what can be; say what cannot. An Ubuntu just installed has no list of programs until it asks for one."""
        todo, nobody = missing(ctx)
        if nobody and not ctx.sys.apt.fresh:
            ctx.sys.apt.update()
            todo, nobody = missing(ctx)
        fit, why = ctx.sys.apt.that_fit(todo, lean, whole) if todo and not (whole and nobody) else ([], "")
        if fit:
            ctx.sys.apt.install(fit, lean=lean)
        why = "; ".join(filter(None, (why, f"no source of programs has {' '.join(nobody)}" if nobody else "")))
        if why and (whole or todo and not fit):
            raise KinobuError(E_APT, why, "the log has the reasons")
        if why:
            ctx.ui.warn(f"{why[0].upper()}{why[1:]}")
        left.update({*todo, *nobody} - set(fit))

    return Step(id, title, check, apply, done=done or "Installed what was missing", root=True,
                optional=optional, failed=failed, hint=hint, program=program)
