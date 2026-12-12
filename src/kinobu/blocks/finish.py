"""The end of a run: the app grid, the welcome tour, the versions, next steps."""

from kinobu import NAME, VERSION
from kinobu.engine.step import INSTALL, Block, Change, Ctx, Heading, Step


def versions(ctx: Ctx):
    """The system's version (system runs) and the user's (compared at every login)."""
    if ctx.sys.system_writes:
        yield Step("finish.system-version", f"The computer is at {NAME} {VERSION}",
                   lambda c: None if c.sys.files.read_text(c.paths.system_version).strip() == VERSION
                   else Change(f"The computer is now at {NAME} {VERSION}"),
                   lambda c: c.sys.files.put(c.paths.system_version, VERSION + "\n"), root=True)
    removed = ctx.paths.config / "removed"                  # left by `kinobu remove user`
    if ctx.sys.files.is_file(removed):
        yield Step("finish.back", f"{NAME} is back for your user",
                   lambda c: Change(f"{NAME} is back for your user") if c.sys.files.is_file(removed) else None,
                   lambda c: c.sys.files.remove_user(removed))
    yield Step("finish.user-version", f"Your user is at {NAME} {VERSION}",
               lambda c: None if c.sys.files.read_text(c.paths.user_version).strip() == VERSION
               else Change(f"Your user is now at {NAME} {VERSION}"),
               lambda c: c.sys.files.put_user(c.paths.user_version, VERSION + "\n"))


def steps(ctx: Ctx):
    """The block's steps."""
    first = not ctx.sys.files.is_file(ctx.paths.user_version)
    if ctx.mode == INSTALL and ctx.planned("desktop"):
        from kinobu.blocks import desktop
        yield from desktop.app_grid(ctx)
    if ctx.mode == INSTALL and first and ctx.planned("shortcuts"):
        from kinobu.blocks import shortcuts
        yield from shortcuts.welcome_once(ctx)
    yield Heading("Versions")
    yield from versions(ctx)
    if ctx.mode == INSTALL:
        ctx.ui.report.next_step("Connect your Google or Microsoft account in Settings > Online Accounts "
                                "(mail, contacts, calendar)")
        ctx.ui.report.next_step("Handy: open it and download a model (Parakeet Ultra is recommended); the voice "
                                "assistant listens through it")
    if ctx.planned("shortcuts"):
        ctx.ui.report.next_step("Press Super+K to see every keyboard shortcut")


BLOCK = Block("finish", "Finishing", "The app grid, the versions and what to do next", steps)
