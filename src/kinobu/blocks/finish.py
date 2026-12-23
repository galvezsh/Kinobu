"""The end of a run: the app grid, the welcome tour, the versions, next steps."""

from kinobu import NAME, VERSION
from kinobu.blocks.remove import put_back
from kinobu.engine.step import INSTALL, RESTORE, UPDATE, Block, Change, Ctx, Heading, Note, Step
from kinobu.rollback import UNFINISHED, skipped
from kinobu.selfupdate import as_tuple
from kinobu.system.ledger import SYSTEM, USER, Item
from kinobu.undo import PUT_BACK, ordered


def newer(ctx: Ctx) -> list[Item]:
    """What a newer Kinobu did and this version does not know of, in the lists this run writes (after going back
    from it). Programs stay with what is theirs, and a kind of thing this version cannot undo stays in the list. What this
    version wants too was only written down first by the newer one."""
    from kinobu.adopt import found

    items = []
    for part in (SYSTEM, USER) if ctx.sys.system_writes else (USER,):
        those = {key: item for key, item in ctx.sys.ledger.lists[part].items()
                 if item.kind in PUT_BACK and (not item.program or item.kind == "extension") and as_tuple(item.version) > as_tuple(VERSION)}
        wanted = found(ctx, part) if those else {}
        items += [item for key, item in those.items() if key not in wanted]
    return ordered(items)


def going_back(ctx: Ctx):
    """After `kinobu rollback`: what only the newer version had added goes, and its programs are named."""
    yield Step("finish.newer", "Nothing of a newer version",
               lambda c: Change(f"What only a newer {NAME} had added goes: {len(newer(c))} thing(s)") if newer(c) else None,
               lambda c: put_back(c, newer(c)))
    programs = [i.name for i in ctx.sys.ledger.items("apt", "snap", "tool") if as_tuple(i.version) > as_tuple(VERSION)]
    if ctx.mode == RESTORE and programs:
        yield Note(f"{NAME} {skipped(ctx.sys, ctx.paths)} also installed {', '.join(programs)}: they stay")


def skipped_steps(ctx: Ctx):
    """The version the person went back from: forgotten once they have it again, remembered when the way back ends."""
    def again(c: Ctx) -> bool:
        """This is that version."""
        return skipped(c.sys, c.paths) == VERSION

    def unfinished(c: Ctx) -> bool:
        """The way back has not ended yet."""
        return c.mode == RESTORE and UNFINISHED in c.sys.files.read_text(c.paths.skipped).splitlines()[1:]

    if again(ctx):
        yield Step("finish.skipped", f"{NAME} {VERSION} is welcome again",
                   lambda c: Change(f"{NAME} {VERSION} is welcome again") if again(c) else None,
                   lambda c: c.sys.files.remove(c.paths.skipped), root=True)
    if unfinished(ctx):
        yield Step("finish.restored", f"Back at {NAME} {VERSION}",
                   lambda c: Change(f"Back at {NAME} {VERSION}") if unfinished(c) else None,
                   lambda c: c.sys.files.put_lasting(c.paths.skipped, skipped(c.sys, c.paths) + "\n", 0o644, user=False),
                   root=True)


def versions(ctx: Ctx):
    """The system's version (system runs) and the user's (compared at every login)."""
    if ctx.sys.system_writes:
        yield Step("finish.system-version", f"The computer is at {NAME} {VERSION}",
                   lambda c: None if c.sys.files.read_text(c.paths.system_version).strip() == VERSION
                   else Change(f"The computer is now at {NAME} {VERSION}"),
                   lambda c: c.sys.files.put_lasting(c.paths.system_version, VERSION + "\n", 0o644, user=False), root=True)
    removed = ctx.paths.removed
    if ctx.sys.files.is_file(removed):
        yield Step("finish.back", f"{NAME} is back for your user",
                   lambda c: Change(f"{NAME} is back for your user") if c.sys.files.is_file(removed) else None,
                   lambda c: c.sys.files.remove_user(removed))
    if ctx.mode in (UPDATE, RESTORE) and not ctx.sys.files.is_file(ctx.paths.user_version):
        yield Note("Your own user is still to be set up")           # an update has not all that a first time has
        ctx.ui.report.next_step(f"Your user has not all of {NAME} yet: it is offered when you log in, or run: kinobu user")
        return
    yield Step("finish.user-version", f"Your user is at {NAME} {VERSION}",
               lambda c: None if c.sys.files.read_text(c.paths.user_version).strip() == VERSION
               else Change(f"Your user is now at {NAME} {VERSION}"),
               lambda c: c.sys.files.put_lasting(c.paths.user_version, VERSION + "\n", 0o644, user=True))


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
    yield from going_back(ctx)
    yield from versions(ctx)
    yield from skipped_steps(ctx)
    if ctx.mode == INSTALL:
        ctx.ui.report.next_step("Connect your Google or Microsoft account in Settings > Online Accounts "
                                "(mail, contacts, calendar)")
        ctx.ui.report.next_step("Handy: open it and download a model (Parakeet Ultra is recommended); the voice "
                                "assistant listens through it")
    if ctx.planned("shortcuts"):
        ctx.ui.report.next_step("Press Super+K to see every keyboard shortcut")


BLOCK = Block("finish", "Finishing", "The app grid, the versions and what to do next", steps)
