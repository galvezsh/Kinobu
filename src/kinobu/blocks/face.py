"""Block "face": face unlock on the lock screen, for who has an infrared camera (specs/face/). Every step is
optional: without it the password is as always."""

from dataclasses import replace

from kinobu import catalogue
from kinobu.blocks.common import AGAIN, LATER, packages_step, render, system_file
from kinobu.engine.step import INSTALL, RESTORE, Block, Change, Ctx, Heading, Note, Step
from kinobu.face import DARKNESS, PACKAGE, build, python_series, up_to_date
from kinobu.system.files import sha256_of

CONFIG = "/etc/howdy/config.ini"


def again(ctx: Ctx) -> str:
    """The hint of what could not be done: an update tries again only where it is there already."""
    return f"the password works as always; {AGAIN if ctx.updating or ctx.sys.apt.installed(PACKAGE) else LATER}"


def wanted(ctx: Ctx) -> bool:
    """True when this run must leave it installed: ticked in the menu or, in an update, there already, or taken out
    by APT because Ubuntu changed its Python."""
    apt = ctx.sys.apt
    if ctx.mode == INSTALL:
        return ctx.is_chosen("face")
    if apt.installed(PACKAGE):
        return True
    left = apt.left_version(PACKAGE)
    return bool(left) and not left.endswith(f"~py{python_series()}")


def install(ctx: Ctx) -> None:
    """Build it and install it; the faces and the settings of an older one stay."""
    deb = build(ctx, ctx.sys.files.temp_dir() / "face")
    ctx.sys.apt.install_file(PACKAGE, deb, sha256_of(deb))


def setting(ctx: Ctx, name: str) -> str:
    """One of Howdy's settings, "" when it is not there."""
    for line in ctx.sys.files.read_text(CONFIG).splitlines():
        key, _, value = line.partition("=")
        if key.strip() == name:
            return value.strip()
    return ""


def camera_check(ctx: Ctx) -> Change | None:
    """There is an infrared camera and Howdy does not know it."""
    if not (ctx.plan or ctx.sys.apt.installed(PACKAGE)) or ctx.sys.howdys_camera() or not ctx.sys.infrared():
        return None
    return Change("It uses the infrared camera of this computer")


def howdy_set(ctx: Ctx, name: str, value: str) -> None:
    """One of Howdy's settings. It writes the file where it is: one left empty by a power cut would never have settings again."""
    ctx.sys.proc.run(["howdy", "set", name, value], root=True)
    ctx.sys.files.on_disk(CONFIG)


def steps(ctx: Ctx):
    """The block's steps."""
    if not ctx.sys.system_writes or ctx.mode == RESTORE or not wanted(ctx):
        yield Note("Not chosen" if ctx.mode == INSTALL else "Nothing to do")
        return
    yield Heading("Face unlock on the lock screen")
    yield replace(packages_step("face.packages", "What it needs is there", lambda c: [*catalogue.FACE_PACKAGES, "python3-pip"],
                                lean=True, optional=True, failed="What face unlock needs could not be installed", hint=again(ctx), whole=True),
                  program="face")
    verb = "updated" if ctx.sys.apt.installed(PACKAGE) else "installed"
    yield Step("face.package", "Face unlock is up to date",
               lambda c: None if up_to_date(c.sys.apt.version(PACKAGE)) else
               Change("Face unlock built and installed (some minutes)"), install, optional=True, root=True, hint=again(ctx),
               failed=f"Face unlock could not be {verb}",
               program="face", done="Face unlock installed: it does nothing until a face is added" if ctx.mode == INSTALL else
               "Face unlock renewed, with the faces it had")
    yield Step("face.camera", "Its camera is set", camera_check,
               lambda c: howdy_set(c, "device_path", c.sys.infrared()), optional=True, root=True, program="face",
               failed="Face unlock's camera could not be set", hint="Iris looks for it again") \
        if ctx.sys.infrared() or ctx.sys.howdys_camera() else Note("No infrared camera was found: Iris looks for it again")
    # APT keeps the settings of an installed one: Howdy's own value in them is renewed here, another is the user's
    yield Step("face.darkness", "It works in a dark room",
               lambda c: Change("It works in a darker room") if setting(c, "dark_threshold") == "60"
               or c.plan and not c.sys.apt.installed(PACKAGE) else None,
               lambda c: howdy_set(c, "dark_threshold", DARKNESS), optional=True, root=True,
               failed="Face unlock could not be set for a dark room", program="face")
    launcher = ctx.paths.command("kinobu-launch")
    yield system_file("face.iris", str(ctx.paths.applications / "os.kinobu.Iris.desktop"),
                      lambda c: render("apps/iris.desktop", LAUNCHER=launcher), "Iris is in the app grid")
    yield system_file("face.iris-icon", str(ctx.paths.icons / "hicolor/scalable/apps/os.kinobu.Iris.svg"),
                      lambda c: render("apps/iris.svg"), "Iris's icon is installed")


BLOCK = Block("face", "Face unlock", "Opens the locked screen by looking at it, with an infrared camera", steps,
              update_desc="Renewed when it has changed, if you have it", extra=True)
