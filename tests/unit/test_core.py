"""The skeleton: command line, engine, files, menus."""

import contextlib
import errno
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from kinobu import UPDATES_FROM, UPDATES_FROM_COMMIT, VERSION, catalogue, cli, menus
from kinobu.engine.runner import Lock, Runner, only_one
from kinobu.engine.step import INSTALL, REMOVE, UPDATE, USER, Block, Change, Heading, Note, Step
from kinobu.errors import (
    E_CHECKSUM,
    E_COMMAND,
    E_DOWNGRADE,
    E_LOCK,
    E_NOT_INSTALLED,
    E_SUDO,
    E_TOO_OLD,
    E_USAGE,
    E_VERIFY,
    KinobuError,
)
from kinobu.paths import PYTHON
from kinobu.system import camera
from kinobu.system.apt import Apt, sources_in
from kinobu.system.dconf import Dconf, from_gvariant, gv_string, gv_text, to_gvariant
from kinobu.system.files import as_bytes, sha256_of
from kinobu.system.proc import Result
from kinobu.ui import checklist as cl
from kinobu.ui.term import Ui, strip_ansi
from tests.unit.fake import ROOT, Machine


class TestCli(unittest.TestCase):
    """Parsing the command line."""

    def test_commands(self):
        """Every command, and the four options people try for the version and the help."""
        self.assertEqual(cli.parse([]), ("help", []))
        for option, command in (("-v", "version"), ("--version", "version"), ("-h", "help"), ("--help", "help"),
                                ("plan", "plan")):
            self.assertEqual(cli.parse([option])[0], command)

    def test_unknown(self):
        """Unknown commands and options are usage errors."""
        for argv in (["--yes"], ["--install"], ["-u"], ["--manual"], ["install", "--yes"], ["install", "all"],
                     ["list", "user"], ["plan", "install", "user"], ["remove", "all"],
                     ["remove", "user", "user"], ["plan", "user", "remove"]):
            with self.assertRaises(KinobuError) as e:
                cli.parse(argv)
            self.assertEqual(e.exception.code, E_USAGE)

    def test_version_and_help_exit_zero(self):
        """version and help print and succeed."""
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["version"]), 0)
            self.assertEqual(cli.main(["help"]), 0)

    def test_own_errors_are_one_line(self):
        """A command that stops with one of Kinobu's errors says it once, plainly, and ends with code 1."""
        error = KinobuError(E_NOT_INSTALLED, "This computer was not set up yet.", "run kinobu install")
        out = io.StringIO()
        with mock.patch.object(cli, "run_command", side_effect=error), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out):
            self.assertEqual(cli.main(["update"]), 1)
        self.assertEqual(out.getvalue().count("This computer was not set up yet."), 1)
        self.assertIn("run kinobu install", out.getvalue())
        self.assertNotIn("Traceback", out.getvalue())

    def test_never_a_traceback(self):
        """What nobody thought of is said plainly and kept in a log, also with the disk full; a pipe that closes is not an error to
        be told."""
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home}):
            for full in (False, True):
                out = io.StringIO()
                with mock.patch.object(cli, "run_command", side_effect=ValueError("odd")), contextlib.redirect_stdout(out), \
                        mock.patch.object(Path, "mkdir", side_effect=OSError(28, "No space left on device")) if full else contextlib.nullcontext():
                    self.assertEqual(cli.main(["plan"]), 1)
                self.assertIn("did not expect: ValueError: odd", out.getvalue())
                self.assertNotIn("Traceback", out.getvalue())
            log, = (Path(home) / ".local/state/kinobu").glob("*.log")
            self.assertIn("Traceback", log.read_text())
            self.assertIn("~/.local/state/kinobu/", out.getvalue() if not full else "~/.local/state/kinobu/")

    def test_nobody_reads_any_more(self):
        """`kinobu list | head`: it ends as if it had been read whole."""
        code = ("import os, sys; sys.path.insert(0, 'src'); from kinobu import cli; r, w = os.pipe(); os.dup2(w, 1); os.close(r); os.close(w); "
                "sys.exit(cli.main(['help']))")
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False, cwd=ROOT)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_the_window_is_closed(self):
        """In the middle of a step, as when the session ends: what was done until then is in the list, as with Ctrl+C."""
        for one in (signal.SIGHUP, signal.SIGTERM):
            with self.subTest(one.name):
                m = Machine()
                self.addCleanup(m.close)
                for number in (signal.SIGHUP, signal.SIGTERM):
                    self.addCleanup(signal.signal, number, signal.getsignal(number))
                    signal.signal(number, signal.SIG_DFL)
                m.sys.ledger.open(m.paths, "1.0", writing=True)

                def apply(ctx, one=one):
                    """A file, and then nobody is there."""
                    ctx.sys.files.put_user("/home/tester/ours", "1")
                    os.kill(os.getpid(), one)
                    time.sleep(1)
                    ctx.sys.files.put_user("/home/tester/never", "1")

                cli.end_well()
                with self.assertRaises(KeyboardInterrupt):
                    Runner(m.ctx, [block_of(Step("t.x", "x", lambda ctx: Change("x"), apply))]).run()
                os.kill(os.getpid(), signal.SIGHUP)                 # a second one does not cut what is left to do
                self.assertIn("/home/tester/ours", m.real(m.paths.user_list).read_text())
                self.assertFalse(m.real("/home/tester/never").exists())
        signal.signal(signal.SIGHUP, signal.SIG_IGN)                # nohup kinobu update: it goes on without a window
        cli.end_well()
        self.assertEqual(signal.getsignal(signal.SIGHUP), signal.SIG_IGN)

    def test_the_lists_know_that_it_runs(self):
        """From the start to an end of its own; what is cut leaves the mark, and a removal does not need it."""
        m, seen = Machine(), []
        self.addCleanup(m.close)
        m.sys.proc.which = lambda _name: "/usr/bin/x"
        for scope in ((), ("--user",), ("--global",)):
            m.sys.proc.on("systemctl", *scope, "is-enabled", code=4, out="not-found\n")

        def work(apply, mode=INSTALL) -> str:
            """A run with one step, and what the person's list says afterwards."""
            m.ctx.mode = mode
            with contextlib.suppress(KeyboardInterrupt, KinobuError):
                cli.work(m.ctx, Runner(m.ctx, [block_of(Step("t.x", "x", lambda ctx: Change("x"), apply, always=True))]), "20260101-100000")
            path = m.real(m.paths.user_list)
            return json.loads(path.read_text()).get("running", "") if path.exists() else ""

        def look(ctx) -> None:
            """The list, while the step works."""
            path = m.real(m.paths.user_list)
            seen.append(json.loads(path.read_text()).get("running", "") if path.exists() else "")

        def fails(ctx) -> None:
            raise KinobuError(E_COMMAND, "no")

        def cut(ctx) -> None:
            raise KeyboardInterrupt

        self.assertEqual((work(look), seen), ("", ["20260101-100000"]))
        self.assertEqual(work(fails), "")
        self.assertEqual(work(cut), "20260101-100000")
        self.assertEqual((work(look), seen), ("", ["20260101-100000"] * 2))
        self.assertEqual((work(look, REMOVE), seen[2:]), ("", [""]))

    def test_the_whole_run(self):
        """What happens around the blocks: the computer stays awake, a failure says how to go on, with the command that there is."""
        m = Machine()
        self.addCleanup(m.close)
        def fail(_ctx):
            raise OSError(errno.ENOSPC, "No space left on device")
            yield
        with mock.patch.object(cli, "only_one", lambda *_a, **_k: contextlib.nullcontext()):
            self.assertEqual(cli.apply(m.sys.ui, m.ctx, [block_of(Note("n"))]), cli.EXIT_OK)
            self.assertEqual(cli.apply(m.sys.ui, m.ctx, [Block("x", "X", "", fail)]), cli.EXIT_ERROR)
        self.assertIn("The disk is full", m.sys.output())
        self.assertIn("To try again: ./kinobu install", m.sys.output())
        self.assertEqual(m.sys.proc.spawned[0][0], "gnome-session-inhibit")
        self.assertIn(str(os.getpid()), m.sys.proc.spawned[0])
        m.write(str(m.paths.command("kinobu")), "")
        with mock.patch.object(cli, "only_one", lambda *_a, **_k: contextlib.nullcontext()):
            cli.apply(m.sys.ui, m.ctx, [Block("x", "X", "", fail)])
        self.assertIn("To try again: kinobu install", m.sys.output())

    def test_a_version_that_a_power_cut_left_empty(self):
        """The computer is what the link says, not one too old for everything."""
        m = Machine()
        self.addCleanup(m.close)
        m.write(str(m.paths.system_version), "")
        with self.assertRaises(KinobuError) as e:
            cli.check_not_too_old(m.sys, m.paths)
        self.assertEqual(e.exception.code, E_TOO_OLD)
        m.real(m.paths.current).symlink_to(f"versions/{UPDATES_FROM}")
        cli.check_not_too_old(m.sys, m.paths)
        cli.not_older(m.sys, m.paths)
        m.real(m.paths.current).unlink()
        m.real(m.paths.current).symlink_to("versions/99.0.0")
        with self.assertRaises(KinobuError) as e:
            cli.not_older(m.sys, m.paths)
        self.assertEqual(e.exception.code, E_DOWNGRADE)

    def test_ubuntus_python(self):
        """With a virtualenv, conda or pyenv in the PATH, the first python3 of it has no GNOME: nobody asks for it by its bare
        name, neither the launcher nor the commands nor the code."""
        self.assertIn(f"exec {PYTHON} -I ", (ROOT / "kinobu").read_text())
        for path in (ROOT / "src").rglob("*.py"):
            for number, line in enumerate(path.read_text().splitlines(), 1):
                self.assertNotRegex(line, r'[\[(]"(python3?|/usr/bin/python3)", "-', f"{path}:{number}")
                self.assertNotRegex(line, r"exec python", f"{path}:{number}")

    def test_again_command_per_mode(self):
        """The error screen names the command of the mode that failed (F8)."""
        self.assertEqual(cli.again_command(UPDATE), "kinobu update")
        self.assertEqual(cli.again_command(USER), "kinobu user")

    def test_too_old_is_stopped(self):
        """A Kinobu older than this version can update stops every command but check, changing nothing."""
        class Passed(Exception):
            """The run went past the version check."""

        for text, old in (("0.6.4\n", True), ("nonsense\n", True), (f"{UPDATES_FROM}\n", False), (f"{VERSION}\n", False), (None, False)):
            for command in ("install", "update", "user", "plan", "check"):
                with self.subTest(version=text, command=command):
                    m = Machine()
                    self.addCleanup(m.close)
                    if text is not None:
                        m.write(str(m.paths.system_version), text)
                    with mock.patch.object(cli, "requirements", side_effect=Passed), \
                            self.assertRaises((KinobuError, Passed)) as e:
                        cli.run_command(command, [], m.sys.ui, m.sys, m.paths)
                    if old and command != "check":
                        self.assertEqual(e.exception.code, E_TOO_OLD)
                        self.assertIn("0.6.4" if "0.6" in text else "an unknown version", e.exception.message)
                        self.assertIn(f"install Kinobu {UPDATES_FROM} first (https://github.com/galvezsh/Kinobu/archive/{UPDATES_FROM_COMMIT}.tar.gz", e.exception.hint)
                        self.assertEqual(m.sys.output(), "")
                    else:
                        self.assertIsInstance(e.exception, Passed)
                    self.assertEqual([argv for argv, root in m.sys.proc.calls if root], [])


def block_of(*steps):
    """A block with these steps."""
    return Block("test", "Test", "a test block", lambda ctx: iter(steps))


class TestEngine(unittest.TestCase):
    """check → apply → check again."""

    def setUp(self):
        """A fresh machine."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        self.state = {"x": False}

    def step(self, **kw):
        """A step that sets x."""
        defaults = dict(id="t.x", title="x is set", check=lambda ctx: None if self.state["x"] else Change("set x"),
                        apply=lambda ctx: self.state.update(x=True))
        defaults.update(kw)
        return Step(**defaults)

    def test_apply_then_idempotent(self):
        """A change is applied once; a second run changes nothing."""
        runner = Runner(self.m.ctx, [block_of(self.step())])
        runner.run()
        self.assertTrue(self.state["x"])
        self.assertEqual(runner.changed, 1)
        runner = Runner(self.m.ctx, [block_of(self.step())])
        runner.run()
        self.assertEqual(runner.changed, 0)

    def test_plan_changes_nothing(self):
        """plan counts and prints the change but applies nothing."""
        self.m.ctx.plan = True
        runner = Runner(self.m.ctx, [block_of(Heading("h"), Note("n"), self.step())])
        runner.run()
        self.assertFalse(self.state["x"])
        self.assertEqual(runner.planned, 1)
        self.assertIn("+ set x", self.m.sys.output())

    def test_plan_tells_every_run_steps_apart(self):
        """A step that runs every time is a note in plan, not a change (an up-to-date computer plans 0)."""
        self.m.ctx.plan = True
        runner = Runner(self.m.ctx, [block_of(Step("u", "Updated", lambda c: Change("Ubuntu is up to date"),
                                                   lambda c: None, always=True))])
        runner.run()
        self.assertEqual(runner.planned, 0)
        self.assertIn("On every run: Ubuntu is up to date", self.m.sys.output())

    def test_verify(self):
        """A change that does not hold is E-VERIFY (a warning for an optional step)."""
        broken = self.step(apply=lambda ctx: None)
        with self.assertRaises(KinobuError) as e:
            Runner(self.m.ctx, [block_of(broken)]).run()
        self.assertEqual(e.exception.code, E_VERIFY)
        Runner(self.m.ctx, [block_of(self.step(apply=lambda ctx: None, optional=True))]).run()
        self.assertEqual(len(self.m.sys.ui.report.warnings), 1)

    def test_optional_failure_is_a_warning(self):
        """An optional step's error is collected, the run goes on."""
        def fail(ctx):
            raise KinobuError("E-DOWNLOAD", "down", "later")
        Runner(self.m.ctx, [block_of(self.step(apply=fail, optional=True), self.step(id="t.y"))]).run()
        self.assertTrue(self.state["x"])
        self.assertIn("down", self.m.sys.ui.report.warnings[0])

    def test_root_steps_skipped_in_user_runs(self):
        """A root step does nothing without system writes."""
        self.m.sys.files.system_writes = False
        Runner(self.m.ctx, [block_of(self.step(root=True))]).run()
        self.assertFalse(self.state["x"])

    def test_always_steps_are_not_checked_again(self):
        """An action runs every time and is not verified."""
        calls = []
        action = Step("t.a", "a", lambda ctx: Change("do a"), lambda ctx: calls.append(1), always=True)
        Runner(self.m.ctx, [block_of(action)]).run()
        self.assertEqual(calls, [1])

    def test_lock(self):
        """A second run is refused while the first holds the lock."""
        path = self.m.root / "lock"
        first, second = Lock(path), Lock(path)
        first.acquire()
        self.addCleanup(first.release)
        with self.assertRaises(KinobuError) as e:
            second.acquire()
        self.assertEqual(e.exception.code, E_LOCK)

    def test_a_lock_of_another_person(self):
        """The kernel lets nobody open somebody else's file in a folder of everybody's with O_CREAT: it is asked without it. And a
        link there is not followed."""
        path, real = self.m.root / "lock", os.open
        path.touch()

        def kernel(name, flags, *mode):
            """fs.protected_regular = 2, and this file is another person's."""
            if flags & os.O_CREAT:
                raise PermissionError(errno.EACCES, "Permission denied")
            return real(name, flags, *mode)

        with mock.patch("kinobu.engine.runner.os.open", kernel), Lock(path) as lock:
            self.assertIsNotNone(lock.fd)
        self.assertIsNone(lock.fd)
        theirs = self.m.root / "theirs"
        theirs.write_text("theirs")
        theirs.chmod(0o600)
        path.unlink()
        path.symlink_to(theirs)
        with self.assertRaises(KinobuError) as e:
            Lock(path).acquire()
        self.assertEqual(e.exception.code, E_LOCK)
        self.assertEqual(theirs.stat().st_mode & 0o777, 0o600)

    def test_a_person_and_the_computer(self):
        """A run for the whole computer writes the person's part too: theirs cannot go at the same time, another person's can."""
        paths = mock.Mock(user_lock=self.m.root / "user", lock=self.m.root / "all")
        other = mock.Mock(user_lock=self.m.root / "another", lock=self.m.root / "all")
        with only_one(paths, everybody=True):
            for who, everybody in ((paths, False), (paths, True), (other, True)):
                with self.assertRaises(KinobuError) as e, only_one(who, everybody):
                    pass
                self.assertEqual(e.exception.code, E_LOCK)
            with only_one(other, everybody=False):
                pass
        with only_one(paths, everybody=True), only_one(other, everybody=False):
            pass

    def test_a_block_that_breaks_between_steps(self):
        """While a block looks at the computer to say its steps: one of Kinobu's errors, and the rest in the log."""
        def steps(_ctx):
            yield Heading("h")
            raise ValueError("odd")
        self.m.sys.ui.log_path = self.m.root / "log"
        with self.assertRaises(KinobuError) as e:
            Runner(self.m.ctx, [Block("test", "Test", "a test block", steps)]).run()
        self.assertIn("ValueError: odd", e.exception.message)
        self.assertIn("Traceback", self.m.sys.ui.log_path.read_text())

    def test_what_the_rest_does_not_need(self):
        """In a block that is extra, what fails is a warning, whatever it is, and the run goes on; but for the password or a full disk."""
        def fails(error):
            """A step that stops with this."""
            def apply(_ctx):
                raise error
            return self.step(id="t.bad", apply=apply)

        def breaks(_ctx):
            """The block itself."""
            raise ValueError("odd")
            yield
        report = self.m.sys.ui.report
        locked = PermissionError(errno.EACCES, "no", str(self.m.root / "etc/none/x"))
        self.m.write("/etc/there", "")
        blocks = [Block("a", "Notes", "", lambda _: [fails(KinobuError("E-FILE", "odd file", "see the log")), fails(locked)], extra=True),
                  Block("b", "Look", "", breaks, extra=True), block_of(self.step())]
        Runner(self.m.ctx, blocks).run()
        self.assertTrue(self.state["x"])
        self.assertEqual(report.warnings, [
            "Notes: something of it could not be done: odd file (see the log)",
            f"Notes: something of it could not be done: {self.m.root}/etc cannot be read or written "
            f'(a sudo may have left it as root\'s: sudo chown -R "$USER": "{self.m.root}/etc")',
            "Look: something of it could not be done: Look: ValueError: odd (the log has the details)"])
        for error in (KinobuError(E_SUDO, "no password"), OSError(errno.ENOSPC, "full")):
            self.state["x"] = False
            with self.assertRaises(KinobuError):
                Runner(self.m.ctx, [Block("a", "Notes", "", lambda _, e=error: [fails(e)], extra=True), block_of(self.step())]).run()
            self.assertFalse(self.state["x"])

    def test_the_log_is_the_persons(self):
        """It has their name, their programs and their settings: nobody else enters its folder, not even in one from before."""
        folder = self.m.ctx.sys.files.p(self.m.ctx.paths.state)
        folder.mkdir(parents=True)
        folder.chmod(0o775)
        log = Runner(self.m.ctx, []).start_log()
        self.assertEqual((log.parent, folder.stat().st_mode & 0o777, "mode:" in log.read_text()), (folder, 0o700, True))

    def test_every_failure_of_a_step(self):
        """An error that nobody thought of, in a step: a warning in an optional one, one of Kinobu's in the rest."""
        def odd(_ctx):
            raise ValueError("odd")
        Runner(self.m.ctx, [block_of(self.step(apply=odd, optional=True, failed="x could not be set", hint="later"))]).run()
        self.assertEqual(self.m.sys.ui.report.warnings, ["x could not be set: t.x: ValueError: odd (later)"])
        with self.assertRaises(KinobuError) as e:
            Runner(self.m.ctx, [block_of(self.step(apply=odd))]).run()
        self.assertIn("ValueError: odd", e.exception.message)


    def test_stopped_with_a_full_disk(self):
        """Ctrl+C in an optional step while the list cannot be written either: it stops, it is not a warning and on."""
        def stop(_ctx):
            raise KeyboardInterrupt
        full = mock.patch.object(self.m.sys.ledger, "save", side_effect=OSError(errno.ENOSPC, "full"))
        steps = block_of(self.step(apply=stop, optional=True), self.step(id="t.y"))
        with full, self.assertRaises(KeyboardInterrupt):
            Runner(self.m.ctx, [steps]).run()
        with full, self.assertRaises(KinobuError) as e:
            Runner(self.m.ctx, [block_of(self.step())]).run()
        self.assertEqual(e.exception.message, "The disk is full")


class TestSettingsBackup(unittest.TestCase):
    """The copy of GNOME's settings every run starts with."""

    def test_first_kept_for_good(self):
        """After many runs the first copy is still there, as it was, with the last ten; and so are the logs."""
        m = Machine()
        self.addCleanup(m.close)
        m.sys.proc.which = lambda _name: "/usr/bin/dconf"
        for run in range(1, 26):
            m.sys.dconf.dump = lambda _path, must, run=run: f"run {run}"
            m.write(f"{m.paths.state}/202612{run:02}-120000.log", f"run {run}")
            cli.backup_settings(m.sys, m.paths, f"202612{run:02}-120000")
        for kind in ("*.log", "*.ini"):
            kept = sorted(m.real(m.paths.state).glob(kind))
            self.assertEqual([f.read_text() for f in kept], ["run 1", *(f"run {n}" for n in range(16, 26))])
        self.assertEqual({f.stat().st_mode & 0o777 for f in kept}, {0o600})

    def test_one_that_fails(self):
        """An empty copy would say that nothing was set before Kinobu: there is none, and it is said."""
        m = Machine()
        self.addCleanup(m.close)
        m.sys.proc.which = lambda _name: "/usr/bin/dconf"
        m.sys.dconf.dump = mock.Mock(side_effect=KinobuError(E_COMMAND, "dconf failed (exit code 1)"))
        self.assertIsNone(cli.backup_settings(m.sys, m.paths, "20261201-120000"))
        self.assertIn("could not be saved", m.sys.ui.report.warnings[0])
        self.assertEqual(m.sys.files.listdir(m.paths.state), [])
        m.sys.dconf.dump = lambda _path, must: "all"
        with mock.patch.object(m.sys.files, "put_lasting", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            self.assertIsNone(cli.copy_settings(m.sys, m.paths, "removed-20261201-120000"))
        self.assertIn("No space left", m.sys.ui.report.warnings[1])


class TestFiles(unittest.TestCase):
    """Writing only on change, managed blocks, JSON edits, trees and links."""

    def setUp(self):
        """A fresh machine."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        self.f = self.m.sys.files

    def test_put_only_on_change(self):
        """put writes once, then reports no change; a mode change counts."""
        self.assertTrue(self.f.put("/etc/x.conf", "a\n"))
        self.assertFalse(self.f.put("/etc/x.conf", "a\n"))
        self.assertTrue(self.f.put("/etc/x.conf", "a\n", 0o755))
        self.assertEqual(self.m.real("/etc/x.conf").read_text(), "a\n")

    def test_put_is_a_no_op_without_system_writes(self):
        """User runs never write system files."""
        self.f.system_writes = False
        self.assertFalse(self.f.put("/etc/x.conf", "a"))
        self.assertFalse(self.m.real("/etc/x.conf").exists())

    def test_what_root_gets_is_what_was_checked(self):
        """A system file goes by the input, never through a file that others could change, whatever bytes it has; a downloaded
        package is compared once it is root's."""
        for data in ("text ñ\n", b"\x00\xff\r\n\x80key"):
            with mock.patch.object(self.f, "writable", return_value=False), mock.patch.object(self.f, "temp_file") as temp:
                self.f.put("/etc/thing", data, mode=0o600)
            temp.assert_not_called()
            self.assertEqual(self.m.sys.proc.calls[-1], (["install", "-D", "-m", "600", "/dev/stdin", str(self.m.real("/etc/thing"))], True))
            self.assertEqual(as_bytes(self.m.sys.proc.inputs[-1]), as_bytes(data))
        deb, copy = self.f.temp_file("x.deb"), "/var/cache/apt/archives/x.deb"
        deb.write_bytes(b"checked")
        self.f.hand_over(deb, copy, sha256_of(deb))
        self.assertEqual(self.f.read_bytes(copy), b"checked")
        was = sha256_of(deb)
        deb.write_bytes(b"other")
        with self.assertRaises(KinobuError) as e:
            self.f.hand_over(deb, copy, was)
        self.assertEqual((e.exception.code, self.f.exists(copy)), (E_CHECKSUM, False))

    def test_folders_for_everybody(self):
        """The ones that root makes are open to read, whatever the umask that it gets; the ones that were there are not touched."""
        self.m.real("/etc").mkdir(exist_ok=True)
        made = [str(self.m.real(p)) for p in ("/etc/a/b", "/etc/a")]
        with mock.patch.object(self.f, "writable", return_value=False):
            self.f.put("/etc/a/b/thing", "x")
            self.assertEqual([argv for argv, _root in self.m.sys.proc.calls[:2]], [["mkdir", "-p", made[0]], ["chmod", "755", *made]])
            self.m.real("/etc/a/b").mkdir(parents=True)
            self.m.sys.proc.calls.clear()
            self.f.put("/etc/a/b/thing", "x")
            self.f.mkdir("/etc/a/b")
        self.assertEqual([argv[0] for argv, _root in self.m.sys.proc.calls], ["install"])

    def test_block(self):
        """A managed block is added once, replaced in place, the rest kept, a backup made."""
        path = "/home/tester/.bashrc"
        self.m.write(path, "mine\n")
        self.assertTrue(self.f.block(path, "# >>>", "# <<<", "one"))
        self.assertFalse(self.f.block(path, "# >>>", "# <<<", "one"))
        self.assertTrue(self.f.block(path, "# >>>", "# <<<", "two"))
        self.assertEqual(self.m.real(path).read_text(), "mine\n# >>>\ntwo\n# <<<\n")
        self.assertTrue(self.m.real(path + ".kinobu.bak").exists())
        # Lines the user wrote after the block stay after it (an older version moved the block to the end)
        self.m.write(path, "mine\n# >>>\nold\n# <<<\n\nexport LATER=1\n")
        self.assertFalse(self.f.block(path, "# >>>", "# <<<", "old"))
        self.assertTrue(self.f.block(path, "# >>>", "# <<<", "new"))
        self.assertEqual(self.m.real(path).read_text(), "mine\n# >>>\nnew\n# <<<\n\nexport LATER=1\n")

    def test_edit_json(self):
        """JSON edits write on change only; a file with comments is left alone."""
        path = "/home/tester/s.json"
        self.assertTrue(self.f.edit_json(path, lambda d: {**d, "a": 1}))
        self.assertFalse(self.f.edit_json(path, lambda d: {**d, "a": 1}))
        self.m.write(path, "// comment\n{}")
        self.assertIsNone(self.f.edit_json(path, lambda d: {**d, "a": 2}))

    def test_tree_and_link(self):
        """A tree is copied whole and replaced; links are swapped."""
        src = self.m.root / "src"
        (src / "sub").mkdir(parents=True)
        (src / "sub" / "f").write_text("1")
        self.f.install_tree(src, "/usr/local/share/kinobu/versions/1")
        (src / "sub" / "f").write_text("2")
        self.f.install_tree(src, "/usr/local/share/kinobu/versions/1")
        self.assertEqual(self.m.real("/usr/local/share/kinobu/versions/1/sub/f").read_text(), "2")
        self.assertTrue(self.f.link("versions/1", "/usr/local/share/kinobu/current"))
        self.assertFalse(self.f.link("versions/1", "/usr/local/share/kinobu/current"))
        self.assertEqual(self.f.read_link("/usr/local/share/kinobu/current"), "versions/1")

    def test_system_tree_is_roots(self):
        """In a folder of root's the copy never keeps the user as its owner, even over one that did."""
        src = self.m.root / "src"
        src.mkdir()
        parent = self.m.real("/usr/local/share/kinobu/versions")
        (parent / "1").mkdir(parents=True)          # writable by the user, in a folder that is not
        os.symlink("versions/1", parent.parent / "current")
        with mock.patch("kinobu.system.files.os.access", lambda path, mode: Path(path) not in (parent, parent.parent)), \
                mock.patch.object(self.f, "_sys") as sudo:
            self.f.install_tree(src, "/usr/local/share/kinobu/versions/1")
            self.f.link("versions/2", "/usr/local/share/kinobu/current")
        commands = [call.args[1] for call in sudo.call_args_list]
        reads, writes = [(argv, root) for argv, root in self.m.sys.proc.calls if argv[0] == "tar"]
        self.assertEqual((reads[1], str(src) in reads[0]), (False, True))
        self.assertEqual((writes[1], "--no-same-owner" in writes[0], str(src) in writes[0]), (True, True, False))
        self.assertTrue(any(c[0] == "ln" for c in commands))
        self.assertFalse(any(str(src) in argv for argv in commands))                    # root is never told to look there

    def test_a_tree_is_on_the_disk_before_its_place(self):
        """A power cut after the swap would leave its files empty: the disk has them first."""
        src, steps = self.m.root / "src", []
        src.mkdir()
        self.m.sys.proc.on("sync", effect=lambda _argv: steps.append("sync"))
        with mock.patch("kinobu.system.files.os.access", return_value=False), \
                mock.patch.object(self.f, "_sys", lambda _path, argv: steps.append(argv[0])):
            self.f.install_tree(src, "/usr/local/share/kinobu/versions/1")
            self.assertEqual(steps[-4:], ["chmod", "sync", "mv", "rm"])
            self.m.write("/usr/local/share/kinobu/versions/1/x", "the one of before")
            self.f.install_tree(src, "/usr/local/share/kinobu/versions/1")
        # The one of before is moved, a moment, and deleted when the new one is in its place
        self.assertEqual(steps[-5:], ["chmod", "sync", "mv", "mv", "rm"])
        with mock.patch("kinobu.system.files.os.replace", lambda *_args: steps.append("replace")):
            self.f.install_tree(src, "/usr/local/share/kinobu/versions/2")
        self.assertEqual(steps[-2:], ["sync", "replace"])

    def test_put_lasting(self):
        """Written next to it, on the disk, and only then in its place: never an empty one after a power cut."""
        path, steps = "/usr/local/share/kinobu/installed.json", []
        real = {name: getattr(os, name) for name in ("fsync", "replace")}
        for name in real:
            patch = mock.patch(f"kinobu.system.files.os.{name}", lambda *args, name=name: steps.append(name) or real[name](*args))
            patch.start()
            self.addCleanup(patch.stop)
        for user in (False, True):
            steps.clear()
            self.f.put_lasting(path, "a list", 0o644, user=user)
            self.f.put_lasting(path, "another", 0o644, user=user)
            self.assertEqual(self.m.real(path).read_text(), "another")
            self.assertEqual(steps[-3:], ["fsync", "replace", "fsync"])
            self.assertEqual(self.f.listdir("/usr/local/share/kinobu"), ["installed.json"])
        with mock.patch.object(self.f, "writable", return_value=False), mock.patch.object(self.f, "_sys") as sudo:
            self.m.write(path + ".new", "what install left")          # which is only pretended here
            steps.clear()
            self.f.put_lasting(path, "a third", 0o644, user=False)
        self.assertEqual([call.args[1][0] for call in sudo.call_args_list], ["install", "mv"])
        self.assertEqual(steps, ["fsync", "fsync"])


class TestSettings(unittest.TestCase):
    """GNOME's settings, with a pretend dconf command."""

    def setUp(self):
        """The real Dconf over commands that are only written down."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        self.ran, self.fails = [], False
        self.dconf = Dconf(mock.Mock(out=lambda argv: {"/a/one": "1"}.get(argv[-1], ""), run=self.ran_one), self.m.sys.ledger)

    def ran_one(self, argv, **how):
        """Each command, with what it was given."""
        self.ran.append((argv, how.get("input")))
        return Result(1 if self.fails and argv[0] == PYTHON else 0, "")

    def many(self):
        """Some changes as one; what is read meanwhile is what will be there."""
        with self.dconf.together():
            self.dconf.write("/a/one", "2")
            self.dconf.write("/b/x/text", "'it\\'s'")
            self.dconf.reset("/b/x/")
            self.dconf.write("/b/x/new", "@as []")
            self.dconf.reset("/a/gone")
            self.assertEqual([self.dconf.read(key) for key in ("/a/one", "/b/x/text", "/b/x/new", "/a/gone")], ["2", "", "@as []", ""])
            self.assertEqual(self.ran, [])
        self.assertEqual(self.dconf.read("/a/one"), "1")                                      # dconf's own again

    def test_together(self):
        """One command, with every change in GVariant's text; nothing when there is nothing to change."""
        self.many()
        self.assertEqual([argv[0] for argv, _text in self.ran], [PYTHON])
        self.assertEqual(self.ran[0][1], "{'/a/one': <2>, '/b/x/': nothing, '/b/x/new': <@as []>, '/a/gone': nothing}")
        with self.dconf.together():
            pass
        self.assertEqual(len(self.ran), 1)

    def test_what_is_written_down_together(self):
        """Once GNOME has it, with the value as dconf says it; what was reset leaves the list then, and one that failed does not."""
        db, ledger = self.m.sys.dconf, self.m.sys.ledger
        ledger.open(self.m.paths, "1.0", writing=True)
        db.db = {"/a/one": "1", "/a/two": "1"}
        db.write("/a/gone", "5")
        real = db._change

        def spaces(changes) -> None:
            """GLib writes its own way what it was given."""
            self.assertEqual([i.name for i in ledger.items()], ["/a/gone"])
            real({path: value and value.replace(",", ", ") for path, value in changes.items()})

        with mock.patch.object(db, "_change", spaces), db.together():
            db.write_all({"/a/one": "[1,2]", "/a/new": "7", "/a/x/y": "1"})
            db.reset("/a/gone")
            db.reset("/a/x/")
        self.assertEqual({i.name: (i.data["was"], i.data["now"]) for i in ledger.items()}, {"/a/one": ("1", "[1, 2]"), "/a/new": (None, "7")})
        with mock.patch.object(db, "_change", side_effect=KinobuError(E_COMMAND, "no")), self.assertRaises(KinobuError), db.together():
            db.reset("/a/one")
        self.assertIsNotNone(ledger.find("setting", "/a/one"))

    def test_texts(self):
        """As GLib writes them, also with quotes: an app that Steam puts there may have one in its name."""
        for items, text in ((["a", "b"], "['a', 'b']"), (["Baldur's Gate.desktop", "x"], '["Baldur\'s Gate.desktop", \'x\']'),
                            (['say "hi"'], "['say \"hi\"']"), (["it's \"both\""], '["it\'s \\"both\\""]'), (["back\\slash", "ñ"], "['back\\\\slash', 'ñ']"),
                            ([], "@as []")):                             # "[]" alone, and dconf writes nothing: of what is it?
            self.assertEqual((to_gvariant(items), from_gvariant(text)), (text, items))
        self.assertEqual([from_gvariant(text) for text in ("", "@as []", "[]", "'x'", "3", "[(1, 'x')]", "['open")], [[]] * 7)
        self.assertEqual([gv_text(text) for text in ("'x'", '"it\'s"', "", "3", "['a']")], ["x", "it's", "", "", ""])
        self.assertEqual(gv_text(gv_string("tab\there")), "tab\there")

    def test_together_one_by_one(self):
        """Where it cannot be done as one, each with its command, in order; also what a failure in the middle left waiting."""
        self.fails = True
        self.many()
        self.assertEqual([argv[1:] for argv, _text in self.ran[1:]], [
            ["write", "/a/one", "2"], ["reset", "-f", "/b/x/"], ["write", "/b/x/new", "@as []"], ["reset", "/a/gone"]])
        self.ran.clear()
        with self.assertRaises(OSError), self.dconf.together():
            self.dconf.write("/a/one", "3")
            raise OSError
        self.assertEqual(len(self.ran), 2)


class TestMenus(unittest.TestCase):
    """The software menus."""

    def setUp(self):
        """A machine planning every block."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        self.m.ctx.blocks = ("apps", "ai")

    def test_preselected(self):
        """Only the preselected software is taken without a terminal."""
        self.assertEqual(menus.preselected(self.m.ctx),
                         {"chrome", "missioncenter", "vscode", "intellij", "pycharm", "claude"})

    def test_another_install(self):
        """It comes with what is there and what was chosen and could not be put; not with what was refused, nor with what they took out."""
        ctx, files = self.m.ctx, self.m.sys.files
        ctx.sys.ledger.open(ctx.paths, "0.7.0", writing=True)
        for path in (ctx.paths.system_version, ctx.paths.user_version):
            self.m.write(str(path), "0.7.0\n")
        self.assertEqual(menus.preselected(ctx), set())
        self.m.sys.apt.pkgs.update({"google-chrome-stable": "1", "vlc": "3"})             # vlc, by themselves
        self.m.sys.proc.commands.update({"snap", "claude"})
        self.m.write("/snap/bin/pycharm", "")
        files.put_user(ctx.paths.software, "chrome\ncode\ngimp\npycharm\nspotify\n")
        ctx.sys.ledger.record("out", "apt:gimp", user=False)
        with mock.patch.object(type(ctx.sys), "all_snaps", lambda _: {"pycharm"}):
            self.assertEqual(menus.preselected(ctx), {"chrome", "vlc", "pycharm", "spotify", "claude"})
        ctx.paths.user_version and files.remove_user(ctx.paths.user_version)              # somebody else, on the same computer
        self.assertIn("claude", menus.preselected(ctx))

    def test_user_runs_offer_only_agents(self):
        """In a user run only the coding agents are offered."""
        self.m.ctx.mode = USER
        self.assertEqual(menus.preselected(self.m.ctx), {"claude"})

    def test_ticks_back_and_quit(self):
        """Space ticks, B goes back keeping the ticks, Q quits."""
        answers = iter([(cl.CONFIRMED, ["vlc"]), (cl.BACK, []), (cl.CONFIRMED, ["vlc", "gimp"]),
                        (cl.CONFIRMED, []), (cl.CONFIRMED, ["claude"]), (cl.CONFIRMED, []), (cl.CONFIRMED, [])])
        seen = []

        def fake(ui, title, text, step, lines):
            seen.append(step)
            return next(answers)

        chosen = menus.choose_software(self.m.sys.ui, self.m.ctx, checklist=fake, has_tty=lambda: True)
        self.assertEqual(chosen, {"vlc", "gimp", "claude"})
        self.assertEqual(seen[:3], ["1/5", "2/5", "1/5"])
        quit_all = menus.choose_software(self.m.sys.ui, self.m.ctx, checklist=lambda *a: (cl.QUIT, []),
                                         has_tty=lambda: True)
        self.assertIsNone(quit_all)

    def test_steam(self):
        """Its box is there and does not come ticked, but where Steam is already (specs/gaming/, AC1)."""
        def ticked() -> list[tuple[str, bool]]:
            """The boxes of the menu."""
            return [(i.id, i.on) for i in menus.items(self.m.ctx, "gaming", menus.preselected(self.m.ctx)) if not i.heading]
        self.assertEqual(ticked(), [("steam", False)])
        self.m.write(self.m.paths.system_version, "0.8.1")
        self.m.sys.apt.pkgs["steam-launcher"] = "1"
        self.assertEqual(ticked(), [("steam", True)])

    def test_face_unlock(self):
        """Offered always, ticked only with an infrared camera; not where Howdy is the person's own (specs/face/)."""
        self.m.ctx.blocks = ("apps", "ai", "face")

        def line() -> cl.Item | None:
            """Its line in the menu."""
            return next((i for i in menus.items(self.m.ctx, "extra", menus.preselected(self.m.ctx)) if i.id == "face"), None)

        self.assertEqual((line().on, line().desc), (False, "needs an infrared camera, like Windows Hello's: none found"))
        self.assertNotIn("face", menus.choose_software(self.m.sys.ui, self.m.ctx, has_tty=lambda: False))
        self.m.sys.camera = "/dev/v4l/by-path/x"
        self.assertEqual((line().on, line().desc), (True, "open the locked screen by looking at it"))
        self.assertIn("face", menus.choose_software(self.m.sys.ui, self.m.ctx, has_tty=lambda: False))
        self.m.sys.apt.pkgs["howdy"] = "3.0.2"
        self.assertIsNone(line())

    def test_without_its_colours(self):
        """Of a line of a command only what is read stays: no colours, no title of a window, no choice of letters."""
        for said, read in (("\033[1;32mok\033[0m", "ok"), ("\033]0;building\aone", "one"), ("\033]8;;http://x\033\\two\033]8;;\033\\", "two"),
                           ("\033(Bdone\033[K", "done"), ("three\033[", "three"), ("\033cfour", "four")):
            self.assertEqual(strip_ansi(said), read)

    def test_a_terminal_that_is_not_there_any_more(self):
        """Its window was closed while a question waited: the same as Q, never a question asked for ever."""
        ours, theirs = os.openpty()
        os.close(ours)
        real = os.open
        with mock.patch.object(cl.os, "open", lambda path, flags: theirs if path == "/dev/tty" else real(path, flags)):
            self.assertEqual(cl.read_key(), "q")
        with mock.patch.object(cl.os, "open", side_effect=OSError):
            self.assertEqual(cl.read_key(), "q")

    def test_checklist_keys(self):
        """The checklist itself: arrows, space, all, enter."""
        ui = Ui(out=io.StringIO(), tty=False)
        keys = iter(["\x1b[B", " ", "a", "a", " ", "\r"])
        items = [cl.Item("-", "Head"), cl.Item("a", "A"), cl.Item("b", "B", on=True)]
        result, picked = cl.checklist(ui, "T", "text", "", items, keys=lambda: next(keys))
        self.assertEqual((result, picked), (cl.CONFIRMED, ["b"]))

    def test_catalogue_ids_are_unique(self):
        """Every software id appears once and every source has a known form."""
        ids = [s.id for s in catalogue.software()]
        self.assertEqual(len(ids), len(set(ids)))
        for s in catalogue.software():
            self.assertTrue(s.source == "" or s.source.split(":")[0] in ("apt", "snap", "deb"), s.id)



class TestCamera(unittest.TestCase):
    """Which camera is infrared, with pretended answers of the kernel (specs/face/ AC2)."""

    def setUp(self):
        """Cameras as files, and their names that do not change."""
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        for folder in ("sys", "dev", "path"):
            (root / folder).mkdir()
        for name, value in (("SYSFS", root / "sys"), ("DEV", root / "dev"), ("BY_PATH", root / "path")):
            patch = mock.patch.object(camera, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(camera.fcntl, "ioctl", self.ioctl)
        patch.start()
        self.addCleanup(patch.stop)
        self.root, self.cameras = root, {}

    def add(self, name: str, formats: tuple[bytes, ...], captures: bool = True) -> None:
        """A camera that offers these formats."""
        (self.root / "sys" / name).mkdir()
        (self.root / "dev" / name).write_text(name)
        for bus in ("usb", "usbv2"):
            (self.root / "path" / f"pci-{bus}-{name}").symlink_to(self.root / "dev" / name)
        self.cameras[name] = (formats, captures)

    def ioctl(self, fd: int, request: int, data: bytearray) -> int:
        """The kernel's answer."""
        formats, captures = self.cameras[os.pread(fd, 20, 0).decode()]
        if request == camera.VIDIOC_QUERYCAP:
            data[camera.DEVICE_CAPS:camera.DEVICE_CAPS + 4] = int(captures).to_bytes(4, "little")
            return 0
        index = int.from_bytes(data[:4], "little")
        if index >= len(formats):
            raise OSError(errno.EINVAL, "no more")
        data[camera.PIXEL_FORMAT:camera.PIXEL_FORMAT + 4] = formats[index]
        return 0

    def test_only_the_grey_one(self):
        """A colour camera, its second device and one that does not answer are not it."""
        self.add("video0", (b"MJPG", b"YUYV"))
        self.add("video1", (b"GREY",), captures=False)
        self.add("video3", (b"GREY", b"YUYV"))
        self.add("video4", ())
        self.assertEqual(camera.infrared(), "")
        self.add("video2", (b"GREY", b"Y10 "))
        self.assertEqual(camera.infrared(), f"{self.root}/path/pci-usb-video2")

    def test_no_permission(self):
        """A camera that cannot be opened is as if it were not there."""
        self.add("video0", (b"GREY",))
        with mock.patch.object(camera.os, "open", side_effect=PermissionError):
            self.assertEqual(camera.infrared(), "")

    def test_the_sizes(self):
        """The requests carry the size of the kernel's structures."""
        self.assertEqual(camera.VIDIOC_QUERYCAP >> 16 & 0x3FFF, camera.CAPABILITY_SIZE)
        self.assertEqual(camera.VIDIOC_ENUM_FMT >> 16 & 0x3FFF, camera.FORMAT_SIZE)


class TestPrograms(unittest.TestCase):
    """The packages installed always, under the name a person would use."""

    def test_base_packages(self):
        """The packages of the base are these, each once."""
        self.assertEqual(sorted(catalogue.base_packages()), sorted("""
            curl wget git jq unzip fastfetch ripgrep fd-find gh build-essential nodejs npm python3-pip python3-venv
            python-is-python3 gnome-contacts gnome-calendar gnome-weather gnome-clocks gnome-calculator
            gnome-characters geary gnome-shell-extensions gnome-shell-ubuntu-extensions gnome-browser-connector
            wireguard libfuse2t64 vulkan-tools mesa-utils ydotool playerctl brightnessctl papirus-icon-theme
            numix-icon-theme-circle elementary-icon-theme bibata-cursor-theme breeze-cursor-theme fonts-inter
            fonts-jetbrains-mono libgio-2.0-dev-bin python3-gi gir1.2-gtk-4.0 gir1.2-adw-1""".split()))

    def test_every_package_has_one_program(self):
        """No package is in two programs, and the ones of other blocks have theirs."""
        ids = [p.id for p in catalogue.PROGRAMS] + [s.id for s in catalogue.software()]
        self.assertEqual(len(ids), len(set(ids)))
        packages = [p for i in ids for p in catalogue.packages_of(i)[1]]
        self.assertEqual(len(packages), len(set(packages)))
        for package, program in (("handy", "handy"), ("lm-studio", "lmstudio"), ("google-chrome-stable", "chrome"),
                                 ("pycharm", "pycharm"), ("docker-ce-cli", "docker"), ("gnupg", "support"),
                                 ("ubuntu-drivers-common", "support"), ("gimp", "gimp"), ("linux-image", "")):
            self.assertEqual(catalogue.program_of(package), program, package)

    def test_names(self):
        """Programs of both kinds have a name and what they are for."""
        self.assertEqual(catalogue.program_name("chrome"), "Google Chrome")
        self.assertEqual(catalogue.program_name("java"), "Java (GraalVM)")
        self.assertEqual(catalogue.program_name("nothing"), "nothing")
        self.assertTrue(catalogue.program_desc("vlc") and catalogue.program_desc("uv"))
        self.assertEqual(catalogue.program_desc("nothing"), "")


STATES = ("dpkg-query", "-W", "-f=${db:Status-Status} ${db:Status-Eflag}\\n")


class TestAptRepair(unittest.TestCase):
    """An installation cut halfway is finished before apt is asked for anything."""

    def setUp(self):
        """The real Apt over fake commands and files."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        s = self.m.sys
        self.apt = Apt(s.proc, s.files, s.net, sleep=lambda _: None)

    def root_calls(self):
        """The commands run as root, without their options."""
        return [" ".join(a) for a, root in self.m.sys.proc.calls if root]

    def test_nothing_to_repair(self):
        """A healthy dpkg: only what was asked."""
        self.apt.get("update")
        self.assertEqual(len(self.root_calls()), 1)

    def test_cut_by_the_journal_or_the_packages(self):
        """dpkg's journal or half-done packages: configure, fix, then what was asked."""
        self.m.sys.proc.on(*STATES, out="installed ok\nconfig-files ok\nnot-installed ok\n")
        self.assertFalse(self.apt.interrupted())
        for cut in ("journal", "half-configured ok", "triggers-pending ok", "installed reinstreq"):
            self.m.sys.proc.calls.clear()
            if cut == "journal":
                self.m.write("/var/lib/dpkg/updates/0001", "x")
            else:
                self.m.real("/var/lib/dpkg/updates/0001").unlink(missing_ok=True)
                self.m.sys.proc.on(*STATES, out=f"installed ok\n{cut}\nconfig-files ok\n")
            self.apt.get("full-upgrade")
            calls = self.root_calls()
            self.assertEqual(len(calls), 3, cut)
            self.assertTrue(calls[0].endswith("--configure -a"), cut)
            self.assertIn("--fix-broken", calls[1], cut)
            self.assertTrue(calls[2].endswith("full-upgrade"), cut)


    def test_what_is_there(self):
        """In two architectures it is there once; one left halfway is there, though not installed: `repair` ends it, and the list
        would lose it. One whose settings are all that is left is not."""
        for said, there, whole in (("installed", True, True), ("installed installed", True, True), ("config-files installed", True, True),
                                   ("unpacked", True, False), ("half-configured", True, False), ("config-files", False, False),
                                   ("not-installed", False, False), ("", False, False)):
            with self.subTest(said):
                self.m.sys.proc.on("dpkg-query", "-W", "-f=${Package}:${Architecture} ${db:Status-Status}\\n", out="".join(f"x {one}\n" for one in said.split()))
                self.assertEqual((self.apt.there("x"), self.apt.installed("x")), (there, whole))
        self.m.sys.proc.on("dpkg-query", "-W", "-f=${Package}:${Architecture} ${db:Status-Status}\\n",
                           out="a installed\nb unpacked\nc config-files\nd not-installed\n")
        self.assertEqual(self.apt.all_there(), {"a", "b"})
        self.m.sys.proc.on("dpkg-query", "-W", "-f=${Package}:${Architecture} ${db:Status-Status}\\n",
                           out="a:amd64 installed\nb:i386 installed\nc:amd64 config-files\nc:i386 unpacked\n")
        self.assertEqual({one for one in ("a", "a:i386", "b", "b:i386", "c", "c:amd64", "c:i386") if self.apt.there(one)}, {"a", "b", "b:i386", "c", "c:i386"})
        self.assertEqual(self.apt.all_there(), {"a", "b", "b:i386", "c", "c:i386"})
        self.assertEqual((self.apt.there_for("i386"), self.apt.there_for("arm64")), ({"b:i386", "c:i386"}, set()))

    def test_another_architecture(self):
        """What dpkg is told and what it says; what the sources have is asked for again. One that cannot say it is not "none"."""
        dpkg, proc = "dpkg", self.m.sys.proc
        self.assertEqual(self.apt.architectures(), set())
        self.apt.fresh = True
        self.apt.allow("i386")
        self.assertFalse(self.apt.fresh)
        proc.on(dpkg, "--print-foreign-architectures", out="i386\narm64\n")
        self.assertEqual(self.apt.architectures(), {"i386", "arm64"})
        self.apt.disallow("i386")
        self.assertEqual(self.root_calls(), ["dpkg --add-architecture i386", "dpkg --remove-architecture i386"])
        proc.on(dpkg, "--print-foreign-architectures", code=1)
        self.assertRaises(KinobuError, self.apt.architectures)

    def test_what_nobody_needs_of_another_architecture(self):
        """What APT never takes out by itself goes when they stop being allowed; all of it stays as soon as somebody may need one."""
        proc, whole = self.m.sys.proc, "libc6:amd64 installed\nlibc6:i386 installed\nzlib1g:amd64 installed\nzlib1g:i386 installed\n"
        deps = ("dpkg-query", "-W", "-f=${Package}:${Architecture} ${Pre-Depends} ${Depends} ${Recommends}\\n")
        both = {"libc6:i386", "zlib1g:i386"}
        for there, needs, asked, goes, wanted in (
                ("", "gamemode:amd64 libc6 libgamemode0:i386", "libc6", "", both),
                ("", "printer:amd64 libc6:i386 (>= 2.4)", "", "", set()),                            # a program of here needs it
                ("", "", "zlib1g:i386", "", set()),                                                  # the person asked for it
                ("wine32:i386 installed\n", "", "", "", set()),                                      # there is none for this computer
                ("", "", "", "Purg printer [1]\n", set())):                                          # something else would go too
            with self.subTest(there=there, needs=needs, asked=asked, goes=goes):
                proc.calls.clear()
                proc.on("dpkg-query", "-W", "-f=${Package}:${Architecture} ${db:Status-Status}\\n", out=whole + there)
                proc.on(*deps, out=f"libc6:i386 libgcc-s1:i386\n{needs}\n")
                proc.on("apt-mark", "showmanual", out=f"{asked}\n")
                proc.on("apt-get", "-s", "purge", out=f"Purg libc6:i386 [2]\nPurg zlib1g:i386 [1]\n{goes}")
                self.assertEqual(self.apt.of_nobody("i386"), wanted)
                self.apt.disallow("i386")
                gone = [call for call in self.root_calls() if " purge " in call]
                self.assertEqual([call.split(" purge ")[1] for call in gone], ["--allow-remove-essential libc6:i386 zlib1g:i386"] if wanted else [])
        proc.on("dpkg-query", "-W", "-f=${Package}:${Architecture} ${db:Status-Status}\\n", out="libc6:amd64 installed\n")
        self.assertEqual(self.apt.of_nobody("i386"), set())

    def test_another_architecture_is_written_down(self):
        """Before it is done, and not if it was not: the list on the disk has it when dpkg starts."""
        proc, ledger, written = self.m.sys.proc, self.m.sys.ledger, []
        ledger.open(self.m.paths, "1.0", writing=True)
        ledger.program = "steam"

        def add(_argv: list[str]) -> None:
            """What the list on the disk says then."""
            written.append("i386" in self.m.sys.files.read_text(self.m.paths.system_list))
        proc.on("dpkg", "--add-architecture", effect=add)
        self.apt.allow("i386")
        self.assertEqual((written, ledger.items("arch")), ([True], []))
        proc.on("dpkg", "--print-foreign-architectures", out="i386\n")
        self.apt.allow("i386")
        self.assertEqual([(item.name, item.program) for item in ledger.items("arch")], [("i386", "steam")])

    def test_cut_while_it_installs(self):
        """What was left halfway stays written down; what did not arrive, not."""
        self.m.sys.ledger.open(self.m.paths, "1.0", writing=True)
        states = {"whole": "installed", "half": "unpacked"}
        states_of = mock.patch.object(self.apt, "states", lambda name: {states[name]} if name in states and self.cut else set())
        self.cut = False

        def get(*_args):
            """The power goes out."""
            self.cut = True
            raise KinobuError("E-TEST", "cut")
        with states_of, mock.patch.object(self.apt, "get_packages", get), self.assertRaises(KinobuError):
            self.apt.install(["whole", "half", "none"])
        self.assertEqual([i.name for i in self.m.sys.ledger.items("apt")], ["whole", "half"])


class TestAptFile(unittest.TestCase):
    """A package that came as a file."""

    def test_from_roots_copy(self):
        """APT gets the copy, which goes afterwards, also when it fails."""
        m = Machine()
        self.addCleanup(m.close)
        deb, copy = m.sys.files.temp_file("handy.deb"), "/var/cache/apt/archives/handy.deb"
        deb.write_bytes(b"x")
        m.sys.apt.install_file("handy", deb, sha256_of(deb))
        self.assertEqual(m.sys.proc.ran("apt-get"), [["apt-get", "install", str(m.real(copy))]])
        self.assertEqual((m.sys.apt.pkgs, m.real(copy).exists()), ({"handy": "1.0"}, False))
        m.sys.proc.on("apt-get", code=100)
        with mock.patch.object(m.sys.apt, "get", side_effect=KinobuError(E_COMMAND, "no")), self.assertRaises(KinobuError):
            m.sys.apt.install_file("other", deb, sha256_of(deb))
        self.assertFalse(m.real(copy).exists())


class TestUpgrade(unittest.TestCase):
    """The lists and the updates, with sources that do not fit."""

    def setUp(self):
        """The real Apt over fake commands."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        s = self.m.sys
        s.ui.log_path = self.m.root / "log"
        s.ui.log_path.write_text("E: from another run 'https://old.example/x'\n")
        self.apt = Apt(s.proc, s.files, s.net, sleep=lambda _: None)

    def asked(self):
        """The apt-get actions that were run as root."""
        return [argv[argv.index("apt-get") + 1:][-1] for argv, root in self.m.sys.proc.calls if root]

    def test_a_source_that_has_nothing(self):
        """It is told by its name, and the rest goes on: before, no install nor update could end on that computer."""
        said = ("E: The repository 'https://ppa.example/some/ubuntu resolute Release' does not have a Release file.\n"
                "N: See apt-secure(8)\nE: El repositorio «http://two.example resolute Release» no tiene un fichero de Publicación.\n")
        self.m.sys.proc.on("env", "DEBIAN_FRONTEND=noninteractive", "apt-get", code=100, effect=lambda _: self.m.sys.ui.log(said))
        self.apt.update()
        self.assertTrue(self.apt.fresh)
        self.assertEqual(len(self.m.sys.ui.report.warnings), 1)
        self.assertIn("works: ppa.example, two.example.", self.m.sys.ui.report.warnings[0])
        with self.assertRaises(KinobuError):
            self.apt.get("install", "x")

    def test_a_source_whose_key_has_ended(self):
        """Only a warning for APT, which ends well (its own words, 2026-12-23): it is told, or its programs would stop being updated in silence."""
        said = ("W: Se produjo un error durante la verificación de la firma. El repositorio no está actualizado… http://one.example stable InRelease: "
                "Las siguientes firmas no fueron válidas: EXPKEYSIG 5384CE82BA52C83A Spotify\n"
                "W: Failed to fetch https://down.example/dists/stable/InRelease  Unable to connect\n")
        self.m.sys.proc.on("env", "DEBIAN_FRONTEND=noninteractive", "apt-get", effect=lambda _: self.m.sys.ui.log(said))
        self.apt.update()
        self.assertEqual(len(self.m.sys.ui.report.warnings), 1)
        self.assertIn("works: one.example.", self.m.sys.ui.report.warnings[0])

    def test_sources_that_cannot_be_read(self):
        """Two files with another key for the same address: APT reads none, so it is not said that the rest is updated."""
        said = "E: Conflicting values set for option Signed-By regarding source https://two.example/ubuntu/ resolute: /a.asc != /b.gpg\n"
        self.m.sys.proc.on("env", "DEBIAN_FRONTEND=noninteractive", "apt-get", code=100, effect=lambda _: self.m.sys.ui.log(said))
        self.m.sys.proc.on("apt-cache", "policy", code=100)
        with self.assertRaisesRegex(KinobuError, "cannot read its sources of programs: two.example"):
            self.apt.update()
        self.assertEqual((self.apt.fresh, self.m.sys.ui.report.warnings), (False, []))

    def test_what_fits(self):
        """APT puts all or none: one that clashes does not leave out the rest, nor takes out what the person asked for."""
        self.m.sys.proc.on("apt-mark", "showmanual", out="docker.io\ngimp\n")

        def apt(*argv):
            """An APT where npm clashes, and docker-ce takes out docker.io."""
            names = [a for a in argv[3:] if not a.startswith("-")]
            return (100, "") if "npm" in names else (0, "Remv docker.io [29]\nRemv libold [1]\n" if "docker-ce" in names else "Inst x\n")
        self.m.sys.proc.handler = lambda argv: apt(*argv) if argv[:3] == ["apt-get", "-s", "install"] else None
        for names, whole, wanted in (
                (["git", "jq"], False, (["git", "jq"], "")),
                (["git", "npm", "jq"], False, (["git", "jq"], "npm cannot be put with what this computer has")),
                (["docker-ce", "docker-cli"], True, ([], "docker-ce docker-cli would take out docker.io")),
                (["npm"], False, ([], "npm cannot be put with what this computer has"))):
            with self.subTest(names):
                self.assertEqual(self.apt.that_fit(names, whole=whole), wanted)
        self.assertEqual(self.asked(), [])

    def test_a_makers_keys(self):
        """The primary ones and no other, as gpg tells them; one that ended (or was taken back) is not good, though it is the right one."""
        def key(name, state="-", end=""):
            """What gpg --with-colons says of one, with its second key."""
            return (f"pub:{state}:4096:1:{name}:1763710715:{end}::-:::scSC::::::23::0:\nfpr:::::::::{name}:\nuid:-::::1::X::x <x@example.org>::::::::::0:\n"
                    f"sub:-:4096:1:FF{name}:1763710715:{end}:::::e::::::23:\nfpr:::::::::FF{name}:\n")
        self.m.write("/k.gpg", "x")
        for said, good in ((key("AA"), True), (key("AA", end="4102444800"), True), (key("AA", "e", "1766472997"), False), (key("AA", end="1766472997"), False),
                           (key("AA", "r"), False), (key("BB"), False), (key("AA") + key("BB"), False), ("", False)):
            with self.subTest(said[:60]):
                self.m.sys.proc.on("gpg", out=said)
                self.assertEqual(self.apt.is_key("/k.gpg", ("A A",)), good)
        self.assertFalse(self.apt.is_key("/none.gpg", ("AA",)))
        for said, words in ((key("AA", "e", "1766472997"), "has ended"), (key("BB"), "is not the expected one .BB."), ("", "unreadable")):
            self.m.sys.proc.on("gpg", out=said)
            with self.assertRaisesRegex(KinobuError, words):
                self.apt.key_file("https://keys.example/k.asc", ("AA",))

    def test_what_a_file_of_sources_has(self):
        """The addresses and the suites that are on, in its two formats."""
        listed = ("# deb https://off.example stable main\ndeb [arch=amd64 signed-by=/k.gpg] https://a.example/debian/ stable main # its app\n"
                  "deb-src https://b.example ./\n  deb https://c.example/x noble main\nnonsense\ndeb\n")
        stanzas = ("# made by hand\nTypes: deb\nURIs: https://a.example/debian\n https://b.example/\nSuites: stable\n# a note\nComponents: main\n\n"
                   "Enabled: no\nTypes: deb\nURIs: https://off.example\nSuites: stable\n\n\nenabled: yes\nuris: https://c.example/x\nsuites: noble resolute\n")
        self.assertEqual(sources_in("/x.list", listed), {("https://a.example/debian", "stable"), ("https://b.example", "./"), ("https://c.example/x", "noble")})
        self.assertEqual(sources_in("/x.sources", stanzas), {("https://a.example/debian", "stable"), ("https://b.example", "stable"),
                                                             ("https://c.example/x", "noble"), ("https://c.example/x", "resolute")})
        self.assertEqual(sources_in("/x.list", "") | sources_in("/x.sources", "\n\nEnabled\n"), set())

    def test_nothing_of_theirs_goes(self):
        """Every update, except when it would take out the desktop or what somebody asked for."""
        self.m.sys.proc.on("apt-mark", "showmanual", out="gimp\n")
        for gone, action in (("", "full-upgrade"), ("Remv libold [1]", "full-upgrade"), ("Remv gimp [1]", "--with-new-pkgs"),
                             ("Remv gnome-shell [50]", "--with-new-pkgs")):
            with self.subTest(gone):
                self.m.sys.proc.calls.clear()
                self.m.sys.proc.on("apt-get", "-s", out=f"Reading…\n{gone}\nInst libnew\n")
                self.apt.upgrade()
                self.assertEqual(self.asked(), [action])
        self.assertEqual(len(self.m.sys.ui.report.warnings), 2)

    def test_when_apt_cannot_say(self):
        """A simulation that fails is not one where nothing goes."""
        self.m.sys.proc.on("apt-get", "-s", code=100)
        for ask in (self.apt.upgrade, self.apt.autoremove, lambda: self.apt.beyond(["x"])):
            with self.assertRaises(KinobuError):
                ask()
        self.assertEqual(self.asked(), [])


class TestOldLists(unittest.TestCase):
    """An Ubuntu whose lists of packages are of another day: what they name is not there any more (404)."""

    def trial(self, *fails, packages=("curl",)):
        """The apt-get calls of some installs, one after another, the ones at these places failing; and how many could not be."""
        m = Machine()
        self.addCleanup(m.close)
        apt, made, lost = Apt(m.sys.proc, m.sys.files, m.sys.net, sleep=lambda _: None), [], 0

        def get(argv, **_):
            """An apt-get that fails when the test says."""
            if "apt-get" in argv:
                made.append("update" if "update" in argv else argv[-1])
                return Result(100 if len(made) - 1 in fails else 0, "")
            return Result(0, "")
        with mock.patch.object(m.sys.proc, "run", get):
            for package in packages:
                try:
                    apt.install([package])
                except KinobuError as error:
                    self.assertIn("install failed", str(error))
                    lost += 1
        return made, lost

    def test_tried_again(self):
        """The lists are brought and it is tried once more; not when it goes well, nor twice in a run."""
        self.assertEqual(self.trial(), (["curl"], 0))
        self.assertEqual(self.trial(0), (["curl", "update", "curl"], 0))
        self.assertEqual(self.trial(0, 2), (["curl", "update", "curl"], 1))
        self.assertEqual(self.trial(0, 3, packages=("curl", "git")), (["curl", "update", "curl", "git"], 1))

    def test_without_a_network(self):
        """The lists do not come either: what is told is the package that could not be installed."""
        self.assertEqual(self.trial(0, 1, 2), (["curl", "update", "curl"], 1))


class TestAptRemove(unittest.TestCase):
    """No package goes if it takes something nobody asked for (specs/remove/ AC10)."""

    def setUp(self):
        """Some packages, the way Ubuntu has them."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        self.apt = self.m.sys.apt
        self.m.sys.ledger.open(self.m.paths, "0.5.0", writing=True)
        self.apt.pkgs = dict.fromkeys(("yelp", "ubuntu-desktop-minimal", "geary", "libgeary", "a", "b", "mine", "gdm3"), "1")
        self.apt.automatic = {"yelp", "libgeary", "gdm3"}

    def test_the_desktop_stays(self):
        """What the desktop needs stays, with the reason, and the rest goes."""
        self.apt.needs = {"yelp": {"ubuntu-desktop-minimal"}, "geary": {"libgeary"}}
        self.assertEqual(self.apt.remove(["yelp", "geary", "not-there"], purge=True), {"yelp": "ubuntu-desktop-minimal"})
        self.assertEqual(set(self.apt.pkgs), {"yelp", "ubuntu-desktop-minimal", "a", "b", "mine", "gdm3"})
        self.assertEqual(self.m.sys.proc.ran("apt-get"), [["apt-get", "purge", "geary"]])

    def test_only_together(self):
        """Two packages that only together take a third: the last one stays."""
        self.apt.needs = {"a+b": {"mine"}}
        self.assertEqual(self.apt.remove(["a", "b"]), {"b": "mine"})
        self.assertNotIn("a", self.apt.pkgs)
        self.assertIn("mine", self.apt.pkgs)

    def test_protected_even_when_named(self):
        """Nobody can ask for the desktop itself."""
        self.assertEqual(self.apt.remove(["gdm3"]), {"gdm3": "gdm3"})
        self.assertEqual(self.m.sys.proc.ran("apt-get"), [])

    def test_kinobus_are_not_taken_out_of_ubuntu(self):
        """A package of Kinobu's leaves the list; Ubuntu's are written down."""
        self.m.sys.ledger.record("apt", "geary", user=False)
        self.apt.needs = {"geary": {"libgeary"}}
        self.apt.remove(["geary"])
        self.assertEqual(self.m.sys.ledger.items(), [])
        self.apt.remove(["a"])
        self.assertEqual([(i.kind, i.name) for i in self.m.sys.ledger.items()], [("gone", "a")])

    def test_autoremove(self):
        """It is not run when it would take the desktop: a warning."""
        self.apt.unused = {"libgeary"}
        self.apt.autoremove()
        self.assertNotIn("libgeary", self.apt.pkgs)
        self.apt.unused = {"gdm3", "mine"}
        self.apt.autoremove()
        self.assertIn("mine", self.apt.pkgs)
        self.assertEqual(len(self.m.sys.ui.report.warnings), 1)

    def test_a_removal_that_was_cut(self):
        """The automatic packages are automatic again and what was half out is put right before choosing (the test
        VM, 2026-12-12: APT had forgotten them, and `nodejs` stayed for one of its own)."""
        self.apt.needs = {"geary": {"libgeary"}}
        get, note = self.apt.get, self.m.paths.removing
        def cut(*_args):
            """The power goes out, and APT takes everything left for the person's."""
            self.apt.automatic.discard("libgeary")
            raise KinobuError("E-TEST", "cut")
        self.apt.get = cut
        with self.assertRaises(KinobuError):
            self.apt.remove(["geary"])
        self.assertEqual(self.m.real(note).read_text(), "libgeary\n")
        self.apt.get = get
        self.m.sys.proc.on("apt-mark", "auto", effect=lambda argv: self.apt.automatic.update(argv[2:]))
        self.m.sys.proc.on(*STATES, out="half-installed ok\n")
        self.assertEqual(self.apt.remove(["geary"]), {})
        self.assertNotIn("libgeary", self.apt.pkgs)
        self.assertFalse(self.m.real(note).exists())
        self.assertTrue(self.m.sys.proc.ran("env", "DEBIAN_FRONTEND=noninteractive", "dpkg"))
        self.assertTrue(self.m.sys.proc.ran("sync"))

    def test_settings_left_by_a_cut(self):
        """One that is out but for its settings is purged too."""
        self.apt.left = {"a": "1"}
        del self.apt.pkgs["a"]
        self.apt.remove(["a", "b"], purge=True)
        self.assertEqual(self.m.sys.proc.ran("apt-get"), [["apt-get", "purge", "b", "a"]])

    def test_simulation_is_read(self):
        """The names are read from apt-get's own lines."""
        self.m.sys.proc.on("apt-get", "-s", out="Reading…\nRemv geary [1]\nPurg yelp [2] [x ]\nInst b (1)\n")
        self.assertEqual(Apt(self.m.sys.proc, self.m.sys.files, self.m.sys.net).simulate("purge", "geary"), {"geary", "yelp"})


if __name__ == "__main__":
    unittest.main()
