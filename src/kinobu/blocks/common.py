"""Helpers the blocks share: steps for files and settings, rendering text files from files/."""

import re
from collections.abc import Callable

from kinobu.engine.step import Change, Ctx, Step
from kinobu.paths import files_dir

MARK = re.compile(r"@([A-Z][A-Z0-9_]*)@")


def render(name: str, **values: object) -> str:
    """A text file of files/ with its @NAME@ marks filled (text files only, never code)."""
    text = (files_dir() / name).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(f"@{key}@", str(value))
    return text.rstrip("\n") + "\n"          # one final newline, as 0.3.3 wrote them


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
                mode: int = 0o644, done: str = "", optional: bool = False) -> Step:
    """A system file with this content and mode (written with sudo when needed)."""
    get = content if callable(content) else (lambda ctx: content)

    def check(ctx: Ctx) -> Change | None:
        """Different content or mode → a change."""
        raw = as_bytes(get(ctx))
        if ctx.sys.files.read_bytes(path) == raw and mode_of(ctx, path) == mode:
            return None
        return Change(done or title)

    return Step(id, title, check, lambda ctx: ctx.sys.files.put(path, get(ctx), mode), done=done,
                optional=optional, root=True)


def user_file(id: str, path: str, content: Callable[[Ctx], str | bytes] | str | bytes, title: str,
              done: str = "", optional: bool = False) -> Step:
    """A file in the user's folder with this content."""
    get = content if callable(content) else (lambda ctx: content)

    def check(ctx: Ctx) -> Change | None:
        """Different content → a change."""
        return None if ctx.sys.files.read_bytes(path) == as_bytes(get(ctx)) else Change(done or title)

    return Step(id, title, check, lambda ctx: ctx.sys.files.put_user(path, get(ctx)), done=done, optional=optional)


def setting(id: str, key: str, value: str | Callable[[Ctx], str], title: str, done: str = "") -> Step:
    """A dconf key with this value."""
    get = value if callable(value) else (lambda ctx: value)

    def check(ctx: Ctx) -> Change | None:
        """A different value → a change."""
        return None if ctx.sys.dconf.read(key) == get(ctx) else Change(done or title)

    return Step(id, title, check, lambda ctx: ctx.sys.dconf.write(key, get(ctx)), done=done)


def removed(id: str, path: str, title: str, done: str, user: bool = False) -> Step:
    """Something Kinobu once installed and no longer uses: removed when present."""

    def check(ctx: Ctx) -> Change | None:
        """Present → a change."""
        return Change(done) if ctx.sys.files.exists(path) else None

    def apply(ctx: Ctx) -> None:
        """Remove it."""
        if user:
            ctx.sys.files.remove_user(path)
        else:
            ctx.sys.files.remove(path)

    return Step(id, title, check, apply, done=done, root=not user)


def packages_step(id: str, title: str, packages: Callable[[Ctx], list[str]], done: str = "") -> Step:
    """APT packages installed (missing ones only; ones the repositories lack are a warning)."""

    def check(ctx: Ctx) -> Change | None:
        """Missing installable packages → a change."""
        todo, _ = ctx.sys.apt.missing(packages(ctx))
        return Change(f"Install: {' '.join(todo)}") if todo else None

    def apply(ctx: Ctx) -> None:
        """Install what is missing; report what the repositories do not have."""
        todo, unavailable = ctx.sys.apt.missing(packages(ctx))
        if unavailable:
            ctx.ui.warn(f"Not available in the repositories: {' '.join(unavailable)}")
        if todo:
            ctx.sys.apt.get("install", *todo)

    return Step(id, title, check, apply, done=done or "Installed what was missing", root=True)
