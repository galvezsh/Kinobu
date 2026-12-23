"""Block "branding": the login screen (with its boot-time check and fail-safe), the boot splash and the
session sounds, for every user (system run only)."""

from kinobu import APP_ID
from kinobu.blocks.common import AGAIN, packages_step, render, system_file
from kinobu.engine.step import Block, Change, Ctx, Heading, Note, Step
from kinobu.tools.boot_splash import TARGET as SPLASH
from kinobu.tools.login_screen import NAME as GDM_NAME

UNITS = ("kinobu-login-screen.service", "kinobu-login-screen.path")
SOUND_UNIT = f"{APP_ID}-logout-sound.service"


def unit_text(ctx: Ctx, name: str) -> str:
    """A system unit of the login screen, filled in."""
    return render(f"services/{name}", WRAPPER=ctx.paths.command("kinobu-login-screen"),
                  TARGET=ctx.paths.login_dir / GDM_NAME)


def units_on(c: Ctx) -> None:
    """The login screen's units read again and turned on."""
    c.sys.reload_units()
    for unit in UNITS:
        c.sys.unit("enable", unit)


def login_steps(ctx: Ctx):
    """Kinobu's login screen and the units that keep it safe. Who took it out (`kinobu-login-screen --remove`) turned them off."""
    yield Heading("Login screen")
    if ctx.left_out("unit", f"system:{UNITS[0]}"):
        yield Note("Ubuntu's, as you left it (kinobu install puts Kinobu's back)")
        return
    yield packages_step("branding.gio-tools", "The theme builder is there", lambda c: ["libgio-2.0-dev-bin"], optional=True,
                        failed="What builds the login screen could not be installed", hint=AGAIN)
    for name in UNITS:
        yield system_file(f"branding.unit.{name}", str(ctx.paths.system_units / name),
                          lambda c, name=name: unit_text(c, name), f"{name} written")
    yield Step("branding.units-on", "Checked at every start and after Ubuntu's theme updates",
               lambda c: None if all(c.sys.unit_state(u) == "enabled" for u in UNITS) else
               Change("Checked at every start and after Ubuntu's theme updates (Ubuntu's comes back if it fails)"),
               units_on, root=True)
    yield Step("branding.login", "Kinobu's background on the login screen (you see it when you sign out)",
               lambda c: Change("Kinobu's background on the login screen (you see it when you sign out)"),
               lambda c: c.sys.proc.run([str(c.paths.command("kinobu-login-screen")), "--if-needed"], root=True),
               always=True, optional=True, root=True, failed="The login screen could not be changed",
               hint="the login screen keeps Ubuntu's")


def splash_step(ctx: Ctx) -> Step | Note:
    """Kinobu's rings under the maker's logo while the computer starts (rebuilt only on change). Who took them out
    (`kinobu-boot-splash --remove`) has no folder of theirs."""
    if ctx.updating and not ctx.sys.files.exists(SPLASH):
        return Note("Ubuntu's, as you left it (kinobu install puts Kinobu's back)")
    return Step("branding.splash", "Kinobu's rings when the computer starts (you see them at the next start)",
                lambda c: Change("Kinobu's rings when the computer starts (you see them at the next start)"),
                lambda c: c.sys.proc.run([str(c.paths.command("kinobu-boot-splash")), "--if-needed"], root=True),
                always=True, optional=True, root=True, failed="The start-up screen could not be changed",
                hint="the boot screen keeps Ubuntu's")


def sound_steps(ctx: Ctx):
    """A sound at login (autostart entry) and its goodbye as the session stops (user unit), both silent
    when the alert sounds are off."""
    yield Heading("Login and logout sounds")
    launcher = ctx.paths.command("kinobu-launch")
    yield system_file("branding.login-sound", str(ctx.paths.autostart / f"{APP_ID}-login-sound.desktop"),
                      lambda c: render("apps/login-sound.desktop", LAUNCHER=launcher), "Login sound")
    yield system_file("branding.logout-sound", str(ctx.paths.user_units / SOUND_UNIT),
                      lambda c: render("services/kinobu-logout-sound.service", LAUNCHER=launcher), "Logout sound")
    yield Step("branding.sounds-on", "A soft chord when you log in, and its goodbye when you leave",
               lambda c: None if c.sys.files.exists(f"/etc/systemd/user/graphical-session.target.wants/{SOUND_UNIT}")
               else Change("A soft chord when you log in, and its goodbye when you leave (Settings > Sound > alert "
                           "sounds turns them off)"),
               lambda c: c.sys.unit("enable", SOUND_UNIT, scope="global"), optional=True, root=True,
               failed="The login and logout sounds could not be turned on")


def steps(ctx: Ctx):
    """The block's steps (nothing in a user run: the login screen and the boot are the system's)."""
    if not ctx.sys.system_writes:
        yield Note("Nothing for one user")
        return
    yield from login_steps(ctx)
    yield Heading("Boot screen")
    yield splash_step(ctx)
    yield from sound_steps(ctx)


BLOCK = Block("branding", "Branding", "Kinobu's login screen, boot screen and session sounds", steps,
              update_desc="The login screen, the boot screen and the session sounds", extra=True)
