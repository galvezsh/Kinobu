"""The command line: one command decides what to do (no command shows the help)."""

import contextlib
import os
import signal
import sys as _sys
import threading
import time
import traceback
from datetime import datetime

from kinobu import APP_ID, NAME, REPOSITORY, UPDATES_FROM, UPDATES_FROM_COMMIT, VERSION
from kinobu import paths as paths_mod
from kinobu.check import administrator, probe, requirements, show_hardware, verdict
from kinobu.engine.runner import Runner, only_one
from kinobu.engine.step import INSTALL, REMOVE, REMOVE_USER, RESTORE, UPDATE, USER, USER_UPDATE, Ctx
from kinobu.errors import E_DOWNGRADE, E_FILE, E_NOT_INSTALLED, E_TOO_OLD, E_TTY, E_USAGE, KinobuError
from kinobu.paths import Paths
from kinobu.system import System
from kinobu.ui import term
from kinobu.ui.term import Ui

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_CHECK, EXIT_CANCELLED, EXIT_INTERRUPTED = 0, 1, 2, 3, 4, 130
COMMANDS = ("install", "update", "user", "check", "plan", "list", "rollback", "remove", "version", "help")
# What each command accepts after it
EXTRAS = {"update": ("--continued", "--restore"), "plan": ("install", "update", "user", "remove", "remove user"), "list": ("all",),
          "remove": ("user",)}
ALIASES = {"-v": "version", "--version": "version", "-h": "help", "--help": "help"}
KEEP_BACKUPS = 10


def usage(ui: Ui) -> str:
    """The help text."""
    b, a, r = ui.c.bold, ui.c.accent, ui.c.reset
    return f"""
  {b}{a}{NAME}{r} v{VERSION} — the agentic Ubuntu desktop

  {b}Usage{r}
    kinobu <command>        (from the downloaded folder: ./kinobu <command>)

  {b}Commands{r}
    install    Set this computer up: check it, choose your software, install
    update     Bring {NAME}, Ubuntu, your apps and your agents up to date (your look is kept)
    user       Set {NAME} up for your user on a computer that already has it
               (no password needed; it also runs by itself at your first login)
    plan       Show what install or update would change now; nothing is changed
    list       Show what {NAME} has put on this computer ("kinobu list all": every file and setting)
    rollback   Go back to the {NAME} from before the last update
    remove     Take {NAME} off this computer and put Ubuntu back as it was
               ("kinobu remove user": only for your user; "kinobu plan remove" shows it first)
    check      Only check this computer; nothing is changed
    version    Show the version
    help       Show this help

  Run it as your normal user (not with sudo), from a terminal in the GNOME desktop.
"""


def parse(argv: list[str]) -> tuple[str, list[str]]:
    """(command, extra arguments)."""
    if not argv:
        return "help", []
    first, rest = argv[0], argv[1:]
    command = ALIASES.get(first, first)
    if command not in COMMANDS:
        raise KinobuError(E_USAGE, f"Unknown command: {first}", "see kinobu help")
    if rest and " ".join(rest) not in EXTRAS.get(command, ()):
        raise KinobuError(E_USAGE, f"Unknown option: {' '.join(rest)}", "see kinobu help")
    return command, rest


def make_ui(system: System, paths: Paths) -> None:
    """Colours from the theme's terminal accent or GNOME's accent (none without a terminal)."""
    ui = system.ui
    enabled = ui.tty and not os.environ.get("NO_COLOR")
    if not enabled:
        return
    scheme = system.dconf.read("/org/gnome/desktop/interface/color-scheme")
    mode = "dark" if "dark" in scheme else "light"
    accent = system.dconf.read("/org/gnome/desktop/interface/accent-color")
    ui.c = term.pick_colours(True, paths.state / f"terminal-{mode}", accent)


def has_tty() -> bool:
    """True when there is a terminal to ask questions on."""
    try:
        with open("/dev/tty"):
            return True
    except OSError:
        return False


def wait_enter(ui: Ui, text: str) -> bool:
    """Wait for Enter (True) or Q (False); without a terminal, go on."""
    if not has_tty():
        return True
    from kinobu.ui.checklist import read_key
    ui.put(f"  {ui.c.bold}{text}{ui.c.reset} ")
    while True:
        key = read_key()
        if key in ("\r", "\n"):
            ui.write("\n")
            return True
        if key in ("q", "Q", "\x1b", "\x03"):
            ui.write("\n")
            return False


def cancelled(ui: Ui) -> int:
    """Say nothing was changed."""
    ui.note("Cancelled: nothing was changed.")
    ui.write()
    return EXIT_CANCELLED


def confirm(ui: Ui, ctx: Ctx, blocks) -> bool:
    """The last question before anything changes: what is going to happen, in order."""
    if not has_tty():
        raise KinobuError(E_TTY, "This needs a terminal to ask for your confirmation" + (" and your password." if ctx.sys.system_writes else "."))
    ui.section(f"What {NAME} will do now")
    for i, block in enumerate(blocks, 1):
        ui.write(f"   {ui.c.accent}{i:2d}{ui.c.reset} {block.title:<22} {ui.c.dim}{block.describe(ctx)}{ui.c.reset}")
    ui.write()
    notes = {
        USER_UPDATE: f"This brings your user up to date with {NAME} {VERSION}. Your look is kept as it is.",
        USER: f"This gives your user the desktop, the shortcuts and the AI agents of {NAME}.",
        UPDATE: f"This updates Ubuntu, your apps, your agents and {NAME} itself. Your look is kept as it is.",
        INSTALL: "This changes the computer: it updates Ubuntu, installs your software and sets it up.",
    }
    ui.note(notes[ctx.mode])
    if ctx.sys.system_writes:
        ui.note("It asks for your password once. You can run it again at any time: it only does what is missing.")
    else:
        ui.note("Only your user is set up: nothing else on the computer changes and no password is asked.")
    ui.write()
    return wait_enter(ui, "Do you want to continue? Press Enter to start, or Q to quit.")


def check_not_too_old(system: System, paths: Paths) -> None:
    """Stop on a computer whose Kinobu is older than this version can update (none at all is fine)."""
    if not system.files.is_file(paths.system_version):
        return
    from kinobu.rollback import set_up
    from kinobu.selfupdate import as_tuple
    text = set_up(system, paths)
    if as_tuple(text) >= as_tuple(UPDATES_FROM):
        return
    found = text if as_tuple(text) else "of an unknown version"
    raise KinobuError(E_TOO_OLD, f"This computer has {NAME} {found}, and this version can only update "
                      f"{UPDATES_FROM} and later.",
                      f"install {NAME} {UPDATES_FROM} first (https://github.com/{REPOSITORY}/archive/{UPDATES_FROM_COMMIT}.tar.gz: "
                      "unpack it and run ./kinobu update in its folder), then run this again")


def backup_settings(system: System, paths: Paths, run_id: str):
    """Save every GNOME setting before anything changes; the backup's path. The last ten are kept, with the runs' logs, and the
    first one for good: it is the desktop as it was before Kinobu, and the log of its install."""
    backup = copy_settings(system, paths, f"dconf-{run_id}")
    for kind in ("dconf-*.ini", "[0-9]*.log"):
        for extra in system.files.glob(paths.state, kind)[1:-KEEP_BACKUPS]:
            system.files.remove_user(extra)
    return backup


def copy_settings(system: System, paths: Paths, name: str):
    """Every GNOME setting in a file of the state folder, only for the person; its path, None without dconf or when it
    fails: an empty copy would say that nothing was set."""
    if system.proc.which("dconf") is None:
        return None
    backup = paths.state / f"{name}.ini"
    try:
        system.files.put_lasting(backup, system.dconf.dump("/", must=True), 0o600, user=True)
    except (KinobuError, OSError) as e:
        system.ui.warn(f"Your GNOME settings could not be saved first: {e.message if isinstance(e, KinobuError) else e}")
        return None
    system.ui.ok("Your GNOME settings were saved first")
    return backup


def again_command(mode: str, there: bool = True) -> str:
    """The command to run again after a failure, for the mode that failed (F8); from the downloaded folder while the computer
    does not have it yet."""
    return ("" if there else "./") + {INSTALL: "kinobu install", UPDATE: "kinobu update", USER: "kinobu user",
            USER_UPDATE: "kinobu user", REMOVE: "kinobu remove", REMOVE_USER: "kinobu remove user", RESTORE: "kinobu rollback"}.get(mode, "kinobu install")


def stopped(ui: Ui, error: KinobuError, code: int) -> int:
    """One of Kinobu's own errors before the run starts: what happened and what to do; the exit code."""
    ui.write(f"\n  ✖ {error.message}" + (f"\n    {error.hint}" if error.hint else "") + "\n")
    return code


def end_well() -> None:
    """The window of the terminal is closed, or the session ends: the same as Ctrl+C, so that what was done is written down."""
    def stop(*_signal: object) -> None:
        """Only once: what is left to write must not be cut too."""
        for one in (signal.SIGHUP, signal.SIGTERM):
            signal.signal(one, signal.SIG_IGN)
        raise KeyboardInterrupt

    if threading.current_thread() is threading.main_thread():
        for one in (signal.SIGHUP, signal.SIGTERM):
            if signal.getsignal(one) != signal.SIG_IGN:         # with nohup it is to go on
                signal.signal(one, stop)


def surprised(ui: Ui, paths: Paths, error: Exception) -> int:
    """An error that nobody thought of: what it says on screen and the rest in a log; the exit code."""
    details = traceback.format_exc()
    if ui.log_path is None:
        with contextlib.suppress(OSError):
            ui.start_log(paths.state)
    with contextlib.suppress(OSError):                  # a full disk must not hide what happened
        ui.log(details)
    return stopped(ui, KinobuError(E_FILE, f"Something happened that {NAME} did not expect: {type(error).__name__}: {error}",
                                   f"the details are in {term.tilde(ui.log_path, paths.home)}" if ui.log_path else ""), EXIT_ERROR)


def main(argv: list[str]) -> int:
    """Run one command; the exit code."""
    paths = Paths.from_env()
    ui = Ui()
    system = System(ui)
    try:
        end_well()
        command, extra = parse(argv)
        make_ui(system, paths)
        if command in ("help", "version"):
            ui.write(usage(ui) if command == "help" else f"{NAME} {VERSION}")
            return EXIT_OK
        return run_command(command, extra, ui, system, paths)
    except KinobuError as e:
        return stopped(ui, e, EXIT_USAGE if e.code == E_USAGE else EXIT_ERROR)
    except KeyboardInterrupt:
        ui.write(f"\r\033[K\n  {ui.c.warn}Stopped.{ui.c.reset} Run the same command again to finish: "
                 "it only does what is missing.\n")
        return EXIT_INTERRUPTED
    except Exception as e:  # noqa: BLE001 - the top of the program: never a traceback on the person's screen
        return surprised(ui, paths, e)
    finally:
        system.proc.sudo_stop()
        system.files.cleanup()


def mode_for(command: str, extra: list[str], installed: bool, system: System, paths: Paths) -> str:
    """What a command does here: `plan` with no more words, what would come next; `user` and `check`, for who may not use sudo, their own part."""
    user = USER_UPDATE if system.files.is_file(paths.user_version) else USER
    own_part = installed and not administrator(system)
    if command == "plan":
        if extra and extra[0] in ("install", "update", "user"):
            return {"install": INSTALL, "update": UPDATE, "user": user}[extra[0]]
        return user if own_part else UPDATE if installed and user == USER_UPDATE else INSTALL
    if command == "user" or command == "check" and own_part:
        return user
    return UPDATE if command == "update" else INSTALL


def run_command(command: str, extra: list[str], ui: Ui, system: System, paths: Paths) -> int:
    """check, list, remove, rollback, plan, install, update and user."""
    from kinobu import blocks as registry
    from kinobu.adopt import open_list
    from kinobu.menus import choose_software, preselected, software_summary

    installed = system.files.is_file(paths.system_version)
    if command != "check":
        check_not_too_old(system, paths)
    if command == "list":
        from kinobu.listing import show
        return show(Ctx(paths=paths, sys=system, ui=ui, plan=True), everything="all" in extra)
    if "remove" in (command, *extra):
        return remove(ui, system, paths, REMOVE_USER if "user" in extra else REMOVE, command == "plan")
    if command == "rollback":
        return go_back(ui, system, paths)
    if "--restore" in extra:
        return restore(ui, system, paths)
    mode = mode_for(command, extra, installed, system, paths)
    user_mode = mode in (USER, USER_UPDATE)
    if user_mode:
        system.files.system_writes = False

    ui.banner(VERSION, paths_mod.files_dir() / "branding" / "wordmark.txt",
              paths_mod.files_dir() / "branding" / "taglines.txt")
    fails = requirements(ui, system, paths, user_mode, offline=mode == UPDATE)
    hw = probe(system)
    show_hardware(ui, hw)
    ready = verdict(ui, fails)
    if command == "check":
        return EXIT_OK if ready else EXIT_CHECK
    if not ready and command != "plan":
        return EXIT_CHECK

    if mode == UPDATE and not installed:
        raise KinobuError(E_NOT_INSTALLED, f"This computer was not set up with {NAME} yet: run kinobu install")
    if command == "update" and "--continued" not in extra:
        from kinobu import selfupdate
        selfupdate.maybe_switch(ui, system, paths, ask=lambda text: has_tty() and wait_enter(ui, text))   # execs the newer version when there is one

    blocks = registry.for_mode(mode)
    ctx = Ctx(paths=paths, sys=system, ui=ui, mode=mode, plan=command == "plan", hw=hw,
              blocks=tuple(b.name for b in blocks))
    if mode in (INSTALL, USER):                          # the menus come with what is there, and without what they took out
        open_list(ctx, writing=False)
    if command == "plan":
        if mode in (INSTALL, USER):
            ctx.chosen = preselected(ctx)
            software_summary(ui, ctx)
        return plan(ui, ctx, blocks)

    if mode in (INSTALL, USER):
        what = "your software" if mode == INSTALL else "your AI agents"
        picked = choose_software(ui, ctx) if wait_enter(ui, f"Press Enter to choose {what}, or Q to quit.") else None
        if picked is None:
            return cancelled(ui)
        ctx.chosen = picked
        software_summary(ui, ctx)
    elif mode == UPDATE:
        ui.note(f"Updating {NAME} {system.files.read_text(paths.system_version).strip() or '(an earlier version)'}"
                f" to {VERSION}.")
    if system.files.is_file(paths.removed):
        ui.note(f"You took {NAME} off your user: this brings it back.")
    if not confirm(ui, ctx, blocks):
        return cancelled(ui)
    return apply(ui, ctx, blocks)


def remove(ui: Ui, system: System, paths: Paths, mode: str, planning: bool) -> int:
    """`kinobu remove`: ask what goes, show it, and take it out. Nothing is written before the last Enter. What it
    needs is imported now: at the end, the files of this code may be gone."""
    from kinobu import blocks as registry
    from kinobu import removal
    from kinobu.adopt import open_list

    user_mode = mode == REMOVE_USER
    if user_mode:
        system.files.system_writes = False
    ui.banner(VERSION, paths_mod.files_dir() / "branding" / "wordmark.txt",
              paths_mod.files_dir() / "branding" / "taglines.txt")
    if not verdict(ui, requirements(ui, system, paths, user_mode, light=True)) and not planning:
        return EXIT_CHECK
    blocks = registry.for_mode(mode)
    ctx = Ctx(paths=paths, sys=system, ui=ui, mode=mode, plan=planning, blocks=tuple(b.name for b in blocks))
    ctx.kept = removal.own_files(ctx)
    removal.check_there(ctx)
    open_list(ctx, writing=False)
    if planning:
        ctx.chosen = removal.by_default(ctx)
        removal.show(ui, ctx, [])
        return plan(ui, ctx, blocks)
    if not has_tty():
        raise KinobuError(E_TTY, "This needs a terminal to ask what goes and what stays.")
    if not wait_enter(ui, "Press Enter to choose what goes, or Q to quit."):
        return cancelled(ui)
    chosen = removal.choose(ui, ctx)
    if chosen is None:
        return cancelled(ui)
    ctx.chosen = chosen
    if removal.OWN in chosen:
        ctx.kept = ()
    others = []
    if not user_mode:
        ui.note("Your password, to see who else uses this computer and to take out what is for every user:")
        system.proc.sudo_start()
        others = removal.others(ctx)
    removal.show(ui, ctx, others)
    if not wait_enter(ui, "Press Enter to take it out, or Q to leave everything as it is."):
        return cancelled(ui)
    return apply(ui, ctx, blocks)


def go_back(ui: Ui, system: System, paths: Paths) -> int:
    """`kinobu rollback`: say what comes back, and hand the run over to the version from before. One that was cut
    is finished without asking again."""
    from kinobu import rollback

    ui.banner(VERSION, paths_mod.files_dir() / "branding" / "wordmark.txt",
              paths_mod.files_dir() / "branding" / "taglines.txt")
    if rollback.pending(system, paths):
        ui.note(f"Going back to {NAME} {VERSION} was left halfway: it is finished now.")
        return restore(ui, system, paths)
    now, to = rollback.active(system, paths), rollback.target(system, paths)
    rollback.check_target(to)
    if not verdict(ui, requirements(ui, system, paths, False, light=True)):
        return EXIT_CHECK
    rollback.show(ui, now, to)
    if not has_tty():
        raise KinobuError(E_TTY, "This needs a terminal to ask for your confirmation.")
    if not wait_enter(ui, "Press Enter to go back, or Q to stay."):
        return cancelled(ui)
    with only_one(paths, everybody=True):
        rollback.switch(system, paths, now, to)           # execs the older version; the locks' files close with it
    return EXIT_OK


def restore(ui: Ui, system: System, paths: Paths) -> int:
    """The older version's part of `kinobu rollback`: it sets the computer up its way, without Ubuntu, the apps
    and the agents. The person has just said yes."""
    from kinobu import blocks as registry
    from kinobu import rollback

    if not rollback.runs_active(system, paths):
        raise KinobuError(E_USAGE, "Unknown option: --restore", "see kinobu help")
    if not verdict(ui, requirements(ui, system, paths, False, light=True)):
        return EXIT_CHECK
    blocks = registry.for_mode(RESTORE)
    return apply(ui, Ctx(paths=paths, sys=system, ui=ui, mode=RESTORE, hw=probe(system),
                         blocks=tuple(b.name for b in blocks)), blocks)


def plan(ui: Ui, ctx: Ctx, blocks) -> int:
    """Show every change the run would make now, changing nothing."""
    from kinobu.adopt import open_list
    open_list(ctx, writing=False)
    runner = Runner(ctx, blocks)
    runner.run()
    ui.stays()
    ui.write()
    if runner.planned:
        ui.write(f"  {ui.c.accent}{runner.planned} change(s){ui.c.reset} would be made. "
                 f"Nothing was changed.")
    else:
        ui.write(f"  {ui.c.ok}Everything is up to date.{ui.c.reset} Nothing was changed.")
    ui.write()
    return EXIT_OK


def stay_awake(system: System) -> None:
    """The computer does not go to sleep by itself while this runs: an install takes half an hour with nobody at the keyboard,
    and after a sleep the password would have to be asked again. The screen turns off and locks as always."""
    system.proc.spawn(["gnome-session-inhibit", "--app-id", APP_ID, "--reason", f"{NAME} is working", "--inhibit", "suspend",
                       "tail", "--pid", str(os.getpid()), "-f", "/dev/null"])


def not_older(system: System, paths: Paths) -> None:
    """Stop when the computer has a newer Kinobu than this copy."""
    from kinobu import rollback
    from kinobu.selfupdate import as_tuple
    previous = rollback.set_up(system, paths)
    if as_tuple(VERSION) < as_tuple(previous):
        cut = rollback.skipped(system, paths) == previous
        raise KinobuError(E_DOWNGRADE, f"This copy of {NAME} is {VERSION}, but this computer has {previous}.",
                          ("kinobu rollback finishes going back, " if cut else "") + "kinobu update brings the latest one")


def apply(ui: Ui, ctx: Ctx, blocks) -> int:
    """The real run, one at a time."""
    with only_one(ctx.paths, everybody=ctx.sys.system_writes):
        return run(ui, ctx, blocks)


def run(ui: Ui, ctx: Ctx, blocks) -> int:
    """Log, downgrade guard, sudo, the work and the summary."""
    system, paths = ctx.sys, ctx.paths
    runner = Runner(ctx, blocks)
    log = runner.start_log()
    start = time.monotonic()
    try:
        not_older(system, paths)
        ui.step("Getting ready")
        stay_awake(system)
        if system.system_writes:
            system.proc.sudo_start()
        backup = work(ctx, runner, datetime.now().strftime("%Y%m%d-%H%M%S"))
    except KinobuError as e:
        from kinobu import rollback
        back = rollback.way_back(system, paths) if ctx.mode == UPDATE else ""
        ui.failure(e.message, e.hint, runner.current_block, paths.home,
                   again_command(ctx.mode, system.files.exists(paths.command(APP_ID))), back)
        return EXIT_ERROR
    ui.log(f"Finished in {time.monotonic() - start:.0f} s, {runner.changed} change(s)")
    ui.summary(log, backup, paths.home)
    return EXIT_OK


def work(ctx: Ctx, runner: Runner, run_id: str):
    """The copy of the settings (its path is returned), the lists and the blocks. The lists say on the disk that this run is
    at work; when it is cut they are left so, and the next one completes them (adopt.py)."""
    from kinobu.adopt import open_list
    system, paths, removing = ctx.sys, ctx.paths, ctx.mode in (REMOVE, REMOVE_USER)
    if removing:
        from kinobu.removal import make_room
        make_room(ctx)
    backup = copy_settings(system, paths, f"removed-{run_id}") if removing else backup_settings(system, paths, run_id)
    open_list(ctx, writing=True)
    if not removing:                                     # a removal brings nothing that the lists may not know
        system.ledger.begin(run_id)
    if ctx.mode in (INSTALL, USER):
        system.files.put_user(paths.software, "".join(f"{one}\n" for one in sorted(ctx.chosen)))
    try:
        runner.run()
    except KinobuError:
        system.ledger.end()
        raise
    system.ledger.end()
    return backup


if __name__ == "__main__":
    _sys.exit(main(_sys.argv[1:]))


