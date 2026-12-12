"""The end of a run: the app grid, the welcome tour, the versions, leftovers of 0.3.3, next steps."""

from kinobu import NAME, VERSION
from kinobu.engine.step import INSTALL, Block, Change, Ctx, Heading, Step

# What 0.3.3 installed and this version no longer uses (blocks.md "Kinobu itself" step 5)
# 0.3.3's copies: the active version's files are read in place now (shortcuts.tsv stays in data/)
OLD_SYSTEM = ("src", "programs", "themes", "i18n", "data/theme-templates", "data/plymouth", "data/sounds",
              "data/login-background.jpg", "data/fastfetch-logo.txt", "data/taglines.txt",
              "skills/kinobu")                 # the skill is kinobu-system now
OLD_APT_HOOK = "/etc/apt/apt.conf.d/99kinobu-login-screen"


def leftovers(ctx: Ctx) -> list[str]:
    """What 0.3.3 left that is still there (the apt hook's job is a boot check now)."""
    paths = [str(ctx.paths.system_dir / name) for name in OLD_SYSTEM] + [OLD_APT_HOOK]
    return [p for p in paths if ctx.sys.files.exists(p)]


def versions(ctx: Ctx):
    """The system's version (system runs) and the user's (compared at every login)."""
    if ctx.sys.system_writes:
        yield Step("finish.system-version", f"The computer is at {NAME} {VERSION}",
                   lambda c: None if c.sys.files.read_text(c.paths.system_version).strip() == VERSION
                   else Change(f"The computer is now at {NAME} {VERSION}"),
                   lambda c: c.sys.files.put(c.paths.system_version, VERSION + "\n"), root=True)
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
    if ctx.sys.system_writes:
        yield Heading(f"Leftovers of earlier {NAME} versions")
        yield Step("finish.leftovers", "None left", lambda c: Change("Removed: " + ", ".join(
                   p.replace(str(c.paths.system_dir) + "/", "") for p in leftovers(c))) if leftovers(c) else None,
                   lambda c: [c.sys.files.remove(p) for p in leftovers(c)], root=True)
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
