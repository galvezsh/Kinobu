"""The commands: what they say, how they end, what they are given. They are real here (sh, cat, a made-up sudo) and harmless."""

import gc
import io
import os
import shutil
import signal
import tempfile
import threading
import time
import unittest
import warnings
from pathlib import Path
from unittest import mock

from kinobu.errors import E_COMMAND, E_SUDO, KinobuError
from kinobu.selfupdate import contents
from kinobu.system.files import Files, as_bytes, sha256_of
from kinobu.system.proc import Proc
from kinobu.ui.term import Ui


class TestProc(unittest.TestCase):
    """Running a command."""

    def setUp(self):
        """A log, and a sudo that only says what it was asked."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.ui = Ui(out=io.StringIO(), tty=False)
        self.ui.log_path = self.folder / "run.log"
        self.proc = Proc(self.ui)
        self.sudo('echo "asked: $*"')

    def sudo(self, script: str) -> None:
        """This is sudo from now on."""
        sudo = self.folder / "bin" / "sudo"
        sudo.parent.mkdir(exist_ok=True)
        sudo.write_text(f"#!/bin/sh\n{script}\n")
        sudo.chmod(0o755)
        patch = mock.patch.dict(os.environ, {"PATH": f"{sudo.parent}:/usr/bin:/bin"})
        patch.start()
        self.addCleanup(patch.stop)

    def log(self) -> str:
        """What the log says."""
        return self.ui.log_path.read_text()

    def test_what_it_says_and_how_it_ends(self):
        """Captured, or to the log; a failure stops, but when it is asked not to."""
        done = self.proc.run(["sh", "-c", "echo out; echo err >&2; exit 3"], capture=True, check=False)
        self.assertEqual((done.code, done.out, done.ok), (3, "out\n", False))
        self.assertIn("err", self.log())
        self.assertNotIn("out\n", self.log().splitlines(keepends=True))
        self.proc.run(["sh", "-c", "echo to the log; echo this too >&2"])
        self.assertIn("to the log\nthis too\n", self.log())
        with self.assertRaises(KinobuError) as e:
            self.proc.run(["false"])
        self.assertEqual(e.exception.code, E_COMMAND)
        self.assertIn("false failed (exit code 1)", e.exception.message)
        self.assertTrue(self.proc.ok(["true"]))
        self.assertFalse(self.proc.ok(["false"]))

    def test_nobody_answers_a_question(self):
        """A program that asks something gets no answer: with the person's keyboard it would wait for ever, unseen, or take
        what they type for the next question."""
        read, write = os.pipe()
        self.addCleanup(os.close, write)
        keyboard = os.dup(0)
        os.dup2(read, 0)
        os.close(read)
        try:
            for capture in (True, False):
                start = time.monotonic()
                done = self.proc.run(["sh", "-c", "read answer; echo \"got $answer\""], capture=capture, check=False, timeout=5)
                self.assertLess(time.monotonic() - start, 4)
                self.assertEqual(done.code, 0)
        finally:
            os.dup2(keyboard, 0)
            os.close(keyboard)
        self.assertEqual(self.proc.out(["cat"], input="given\n"), "given\n")
        self.proc.run(["cat"], input="to the log\n")
        self.assertIn("to the log", self.log())

    def test_what_is_not_text(self):
        """A name that is not UTF-8 in what a command says comes back as it is, and the log takes it."""
        name = self.proc.out(["printf", "a\\361o\n"]).strip()
        self.assertEqual(os.fsencode(name), b"a\xf1o")
        self.assertEqual(self.proc.out(["printf", "%s", name]), name)
        self.assertIn("a\\udcf1o", self.log())

    def test_what_cannot_be_started(self):
        """A command that is not there, or that is not a program, is one that fails."""
        self.assertEqual(self.proc.run(["kinobu-no-such-thing"], check=False, capture=True).code, 127)
        self.assertEqual(self.proc.out(["kinobu-no-such-thing"]), "")
        plain = self.folder / "plain"
        plain.write_text("no program")
        self.assertEqual(self.proc.run([str(plain)], check=False).code, 126)
        plain.chmod(0o755)
        self.assertEqual(self.proc.run([str(plain)], check=False, capture=True).code, 126)
        with self.assertRaises(KinobuError):
            self.proc.run(["kinobu-no-such-thing"])

    def test_too_long(self):
        """What takes longer than it may is stopped."""
        for capture in (True, False):
            start = time.monotonic()
            self.assertEqual(self.proc.run(["sleep", "30"], timeout=0.2, check=False, capture=capture).code, 124)
            self.assertLess(time.monotonic() - start, 5)
        self.assertIn("(timed out)", self.log())

    def test_as_root(self):
        """Through sudo, that never asks here; the name in the error is the program's."""
        self.assertEqual(self.proc.out(["id", "-u"], root=True), "asked: -n id -u\n")
        self.sudo("exit 4")
        with self.assertRaises(KinobuError) as e:
            self.proc.run(["/usr/bin/apt-get", "update"], root=True)
        self.assertIn("apt-get failed (exit code 4)", e.exception.message)

    def test_a_question_that_fails(self):
        """It is not that there is nothing; the exit codes that are an answer are said."""
        self.assertEqual(self.proc.ask(["echo", "a"]), "a\n")
        self.assertEqual(self.proc.ask(["sh", "-c", "echo none; exit 4"], fine=(0, 4)), "none\n")
        with self.assertRaises(KinobuError) as e:
            self.proc.ask(["sh", "-c", "exit 4"])
        self.assertEqual(e.exception.message, "sh could not say what there is")

    def stop(self, script: str, *after: float, capture: bool = False) -> float:
        """Run it and press Ctrl+C after so many seconds, once or more; the time until it is over."""
        def press() -> None:
            """The terminal sends it to the command too; here only to Kinobu, as when the session ends."""
            for wait in after:
                time.sleep(wait)
                os.kill(os.getpid(), signal.SIGINT)

        hand, start = threading.Thread(target=press), time.monotonic()
        hand.start()
        with self.assertRaises(KeyboardInterrupt):
            self.proc.run(["sh", "-c", script], capture=capture)
        took = time.monotonic() - start
        hand.join()
        return took

    def test_stopped(self):
        """A command ends what it has in hands before anybody says that all has stopped; a second Ctrl+C leaves it."""
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))
        warnings.simplefilter("ignore", ResourceWarning)           # the one that is left is still there
        self.addCleanup(warnings.resetwarnings)
        done = self.folder / "done"
        for capture in (False, True):
            self.assertLess(self.stop("sleep 20", 0.2, capture=capture), 3)
            self.stop(f"trap '' TERM INT; sleep 1.6; touch {done}", 0.2, capture=capture)
            self.assertTrue(done.exists())
            done.unlink()
        self.assertIn("Ending what is halfway", self.ui.out.getvalue())
        self.assertLess(self.stop("trap '' TERM INT; sleep 6", 0.2, 1.5), 4)
        gc.collect()

    def test_what_waits_in_a_folder_of_theirs(self):
        """While the password is typed, a program of the person's can change what root is about to install for something else: root
        does not read there, so a link takes it nowhere, and what it wrote is a folder of its own."""
        self.sudo('shift; exec "$@"')
        files, home = Files(self.proc, root=self.folder / "root"), self.folder / "home"
        source, same, private = home / "waits", home / "same", home / "private"
        for folder in (source, same, private):
            (folder / "sub").mkdir(parents=True)
            (folder / "sub/x").write_text("x")
            (folder / "sub/x").chmod(0o4711)
            (folder / "link").symlink_to("sub/x")
        target, whole = files.p("/usr/share/thing"), contents(source)
        with mock.patch.object(Files, "writable", return_value=False), mock.patch.object(Files, "on_disk"):
            files.install_tree(source, "/usr/share/thing")
            self.assertEqual((contents(target), (target / "sub/x").stat().st_mode & 0o7777), (whole, 0o755))
            shutil.rmtree(source)
            source.symlink_to(same)
            files.install_tree(source, "/usr/share/thing")
            self.assertEqual((contents(target), target.is_symlink(), target.samefile(same)), (whole, False, False))
            private.chmod(0)                                               # one that they cannot read: root could
            self.addCleanup(private.chmod, 0o700)
            source.unlink()
            source.symlink_to(private)
            with self.assertRaises(KinobuError):
                files.install_tree(source, "/usr/share/other")
            self.assertEqual((private.stat().st_mode & 0o777, files.listdir("/usr/share")), (0, ["thing"]))
            with self.assertRaises(OSError):
                files.hand_over(private / "sub/x", "/var/cache/x.deb", "0" * 64)
            self.assertFalse(files.exists("/var/cache/x.deb"))
            files.hand_over(same / "sub/x", "/var/cache/x.deb", sha256_of(same / "sub/x"))
            self.assertEqual(files.read_text("/var/cache/x.deb"), "x")
        os.mkfifo(same / "sub/pipe")
        self.assertEqual(set(contents(same)) - set(whole), {"sub/pipe"})

    def test_over_what_is_there(self):
        """Ubuntu's own install, that has its ways with what comes by the input: a new file, another text over it, another mode, a big one."""
        self.sudo('shift; exec "$@"')
        files, source = Files(self.proc, root=self.folder / "root"), self.folder / "x.deb"
        with mock.patch.object(Files, "writable", return_value=False):
            for data, mode in (("one ñ\n", 0o644), ("two\n", 0o644), ("two\n", 0o755), ("", 0o600), (bytes(range(256)) * 4000, 0o644)):
                files.put("/usr/local/bin/thing", data, mode=mode)
                self.assertEqual((files.read_bytes("/usr/local/bin/thing"), files.p("/usr/local/bin/thing").stat().st_mode & 0o777), (as_bytes(data), mode))
                source.write_bytes(as_bytes(data))
                files.hand_over(source, "/var/cache/x.deb", sha256_of(source))
                self.assertEqual(files.read_bytes("/var/cache/x.deb"), as_bytes(data))

    def test_roots_umask(self):
        """The person's may be a strict one: what root makes for everybody would be closed to them."""
        self.sudo('shift; exec "$@"')
        before = os.umask(0o077)
        self.addCleanup(os.umask, before)
        for root, mode in ((True, 0o755), (False, 0o700)):
            made = self.folder / f"made-{root}"
            self.proc.run(["mkdir", str(made)], root=root)
            self.assertEqual(made.stat().st_mode & 0o777, mode)

    def test_fed_by_another(self):
        """Either of the two that fails is a failure."""
        self.proc.feed(["echo", "a"], ["sh", "-c", f"cat > {self.folder}/out"])
        self.assertEqual((self.folder / "out").read_text(), "a\n")
        for source, argv in ((["sh", "-c", "echo a; exit 2"], ["cat"]), (["yes"], ["false"])):
            with self.assertRaises(KinobuError):
                self.proc.feed(source, argv)

    def test_env_and_folder(self):
        """More in the environment, not instead of it, and another folder."""
        said = self.proc.out(["sh", "-c", 'echo "$MORE $HOME $(pwd)"'], env={"MORE": "yes"}, cwd="/usr")
        self.assertEqual(said, f"yes {os.environ['HOME']} /usr\n")

    def test_without_a_log(self):
        """Before the log exists nothing is written."""
        self.ui.log_path = None
        self.assertEqual(self.proc.out(["echo", "hello"]), "hello\n")
        self.proc.run(["echo", "nobody hears"])
        self.assertFalse((self.folder / "run.log").exists())

    def test_in_the_background(self):
        """A program of its own session, forgotten."""
        self.proc.spawn(["sh", "-c", f"echo $MORE > {self.folder}/there"], env={"MORE": "yes"})
        end = time.monotonic() + 5
        while time.monotonic() < end and not (self.folder / "there").exists():
            time.sleep(0.02)
        time.sleep(0.05)
        self.assertEqual((self.folder / "there").read_text(), "yes\n")
        self.proc.spawn(["kinobu-no-such-thing"])
        self.assertIn("could not start", self.log())
        self.assertEqual(Path(self.proc.which("sudo")).parent, self.folder / "bin")

    def test_the_password(self):
        """Asked once and kept alive until the end; without it nothing goes on."""
        asked = self.folder / "asked"
        self.sudo(f'echo "$*" >> {asked}')
        real = open

        def no_terminal(path, *args, **kwargs):
            """Every file but the terminal."""
            if path == "/dev/tty":
                raise OSError
            return real(path, *args, **kwargs)

        def terminal_there(path, *args, **kwargs):
            """One that nobody types in."""
            return real(os.devnull if path == "/dev/tty" else path, *args, **kwargs)

        for terminal in (mock.patch("builtins.open", no_terminal), mock.patch("builtins.open", terminal_there)):
            with terminal:
                self.proc.sudo_start()
            self.proc.sudo_stop()
            self.proc.sudo_stop()
        self.assertEqual(asked.read_text().splitlines()[0], "-v")
        with mock.patch("kinobu.system.proc.threading.Event") as event, mock.patch("kinobu.system.proc.threading.Thread") as thread:
            event.return_value.wait.side_effect = [False, True]
            self.proc.sudo_start()
            thread.call_args.kwargs["target"]()
        self.assertEqual(asked.read_text().splitlines()[-1], "-n -v")
        self.sudo("exit 1")
        with self.assertRaises(KinobuError) as e:
            self.proc.sudo_start()
        self.assertEqual(e.exception.code, E_SUDO)


if __name__ == "__main__":
    unittest.main()
