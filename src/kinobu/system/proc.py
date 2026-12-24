"""Running commands: output to the log, one live line on screen, sudo asked once and kept alive."""

import hashlib
import os
import shutil
import subprocess
import threading
from collections.abc import Iterable, Sequence
from contextlib import nullcontext, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from kinobu.errors import E_COMMAND, E_SUDO, KinobuError
from kinobu.ui.term import Ui

NOT_FOUND = 127                          # the exit code, as a shell's, of a program that is not on this computer


@dataclass(frozen=True)
class Result:
    """How a command ended: its exit code and, when captured, its output."""

    code: int
    out: str = ""

    @property
    def ok(self) -> bool:
        """True when it exited with 0."""
        return self.code == 0


class Proc:
    """Runs commands for the blocks (argv lists only, never a shell string). Nobody answers them: what they ask has no
    keyboard behind (sudo's password, once, is another thing)."""

    def __init__(self, ui: Ui) -> None:
        """The ui gives the log and the live line."""
        self.ui = ui
        self._keepalive: threading.Event | None = None

    def run(self, argv: Sequence[str], *, root: bool = False, live: bool = True, check: bool = True,
            capture: bool = False, input: str | None = None, stdin: IO[bytes] | int | None = None, env: dict[str, str] | None = None,
            cwd: str | None = None, timeout: float | None = None) -> Result:
        """Run argv (with `sudo -n` when root); its input is a text or an open file; output to the log, or captured; raise on failure."""
        args = (["sudo", "-n", *argv] if root else list(argv))
        self.ui.log("$ " + " ".join(args))
        full_env = None if env is None else {**os.environ, **env}
        given = subprocess.PIPE if input is not None else stdin or subprocess.DEVNULL
        log = None if capture else self._log_file()
        out = subprocess.PIPE if capture else log if log is not None else subprocess.DEVNULL
        try:
            with subprocess.Popen(args, stdin=given, stdout=out, stderr=subprocess.PIPE if capture else subprocess.STDOUT,
                                  env=full_env, cwd=cwd, encoding="utf-8", errors="surrogateescape",
                                  umask=0o022 if root else -1) as p:       # a strict one of the person's would close what is for all
                try:
                    with self.ui.live(self.ui.last_log_line) if live and not capture else nullcontext():
                        said, wrong = p.communicate(input=input, timeout=timeout)
                except subprocess.TimeoutExpired:
                    p.kill()
                    raise
                except KeyboardInterrupt:
                    self._end(p)
                    raise
                if wrong and wrong.strip():
                    self.ui.log(wrong.rstrip("\n"))
                result = Result(p.returncode, said or "")
        except FileNotFoundError as e:
            result = Result(NOT_FOUND, "")
            self.ui.log(f"  (not found: {e.filename})")
        except OSError as e:
            result = Result(126, "")
            self.ui.log(f"  (it cannot be run: {e})")
        except subprocess.TimeoutExpired:
            result = Result(124, "")
            self.ui.log("  (timed out)")
        finally:
            if log is not None:
                log.close()
        if check and not result.ok:
            raise KinobuError(E_COMMAND, f"{os.path.basename(args[2] if root else args[0])} failed "
                              f"(exit code {result.code})", "the log has its output")
        return result

    def feed(self, source: Sequence[str], argv: Sequence[str], *, root: bool = False) -> None:
        """Run argv with what another command of the person's own writes as its input: root gets what they can read, and does not
        go to look for it."""
        self.ui.log("$ " + " ".join(source) + " |")
        with subprocess.Popen(list(source), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as feeder:
            try:
                self.run(argv, root=root, live=False, stdin=feeder.stdout)
            finally:
                feeder.stdout.close()                       # when argv ended before, it ends too
        if feeder.returncode:
            raise KinobuError(E_COMMAND, f"{source[0]} failed (exit code {feeder.returncode})", "something changed those files meanwhile")

    def pour(self, source: Path, argv: Sequence[str], *, root: bool = False) -> str:
        """Run argv with a file as its input, and the SHA-256 of what it was given: a file of the person's can be another one by the
        time that root reads it, and what was given cannot."""
        digest = hashlib.sha256()

        def give(file: IO[bytes], pipe: IO[bytes]) -> None:
            """The file, until its end or until nobody reads any more."""
            with suppress(BrokenPipeError), pipe:
                while piece := file.read(1 << 20):
                    digest.update(piece)
                    pipe.write(piece)

        with open(source, "rb") as file:
            read, write = os.pipe()
            giver = threading.Thread(target=give, args=(file, open(write, "wb")))
            giver.start()
            try:
                self.run(argv, root=root, live=False, stdin=read)
            finally:
                os.close(read)                              # when argv ended before, the other one ends too
                giver.join()
        return digest.hexdigest()

    def _end(self, p: subprocess.Popen) -> None:
        """Ctrl+C, or the window closed: the command got it too, and root's end what they have in hands first (APT, a package
        halfway). Nobody goes before it has ended, or what it did would not be known; with a second Ctrl+C, yes."""
        for pipe in filter(None, (p.stdin, p.stdout, p.stderr)):
            with suppress(OSError):
                pipe.close()
        with suppress(PermissionError):
            p.terminate()                        # root's cannot be told from here
        with suppress(subprocess.TimeoutExpired, KeyboardInterrupt):
            p.wait(1)
            return
        self.ui.info("Ending what is halfway… (Ctrl+C again leaves it as it is)")
        with suppress(KeyboardInterrupt):
            p.wait()

    def out(self, argv: Sequence[str], **kwargs) -> str:
        """The output of a read-only command, "" when it fails or is missing."""
        return self.run(argv, capture=True, check=False, live=False, **kwargs).out

    def ask(self, argv: Sequence[str], fine: Iterable[int] = (0,), **kwargs) -> str:
        """The output of a command that says what there is; an error when it cannot say it, which is not that there is
        nothing. `fine`: the exit codes of an answer."""
        said = self.run(argv, capture=True, check=False, live=False, **kwargs)
        if said.code not in fine:
            raise KinobuError(E_COMMAND, f"{argv[0]} could not say what there is", "the log says why")
        return said.out

    def ok(self, argv: Sequence[str], **kwargs) -> bool:
        """True when a quiet command succeeds (output to the log)."""
        return self.run(argv, check=False, live=False, **kwargs).ok

    def _log_file(self):
        """The run's log opened for a command to write in it, or None: before the log exists, or when it cannot be."""
        try:
            return open(self.ui.log_path, "ab") if self.ui.log_path is not None else None
        except OSError:
            return None

    def which(self, name: str) -> str | None:
        """The full path of a command, None when it is not installed."""
        return shutil.which(name)

    def spawn(self, argv: Sequence[str], env: dict[str, str] | None = None) -> None:
        """Start a program in its own session and forget it (an app, Handy again)."""
        self.ui.log("$ (background) " + " ".join(argv))
        try:
            subprocess.Popen(list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True,
                             env=None if env is None else {**os.environ, **env})
        except OSError as e:
            self.ui.log(f"  (could not start: {e})")

    # --- sudo ---
    def sudo_start(self) -> None:
        """Ask the password once (on the terminal) and keep the rights alive until the end."""
        self.ui.info("Your password is asked once; nothing is shown while you type it.")
        try:
            with open("/dev/tty") as tty:
                done = subprocess.run(["sudo", "-v"], stdin=tty, check=False)
        except OSError:
            done = subprocess.run(["sudo", "-v"], check=False)
        if done.returncode != 0:
            raise KinobuError(E_SUDO, "Administrator rights are needed to set this computer up.")
        stop = threading.Event()

        def keep() -> None:
            """Refresh sudo's timestamp every 50 s."""
            while not stop.wait(50):
                subprocess.run(["sudo", "-n", "-v"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, check=False)

        threading.Thread(target=keep, daemon=True).start()
        self._keepalive = stop
        self.ui.ok("Administrator rights granted")

    def sudo_stop(self) -> None:
        """Stop keeping sudo alive."""
        if self._keepalive is not None:
            self._keepalive.set()
            self._keepalive = None
