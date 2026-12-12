"""Running commands: output to the log, one live line on screen, sudo asked once and kept alive."""

import os
import shutil
import subprocess
import threading
from collections.abc import Sequence
from dataclasses import dataclass

from kinobu.errors import E_COMMAND, E_SUDO, KinobuError
from kinobu.ui.term import Ui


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
    """Runs commands for the blocks (argv lists only, never a shell string)."""

    def __init__(self, ui: Ui) -> None:
        """The ui gives the log and the live line."""
        self.ui = ui
        self._keepalive: threading.Event | None = None

    def run(self, argv: Sequence[str], *, root: bool = False, live: bool = True, check: bool = True,
            capture: bool = False, input: str | None = None, env: dict[str, str] | None = None,
            cwd: str | None = None, timeout: float | None = None) -> Result:
        """Run argv (with `sudo -n` when root); output to the log, or captured; raise on failure."""
        args = (["sudo", "-n", *argv] if root else list(argv))
        self.ui.log("$ " + " ".join(args))
        full_env = None if env is None else {**os.environ, **env}
        log = self._log_file()
        try:
            if capture:
                done = subprocess.run(args, input=input, capture_output=True, text=True, env=full_env,
                                      cwd=cwd, timeout=timeout, check=False)
                if done.stderr.strip() and log is not None:
                    log.write(done.stderr)
                result = Result(done.returncode, done.stdout)
            else:
                stdin = subprocess.PIPE if input is not None else subprocess.DEVNULL
                out = log if log is not None else subprocess.DEVNULL
                with subprocess.Popen(args, stdin=stdin, stdout=out, stderr=subprocess.STDOUT, env=full_env,
                                      cwd=cwd, text=True) as p:
                    try:
                        if live:
                            with self.ui.live(self.ui.last_log_line):
                                p.communicate(input=input, timeout=timeout)
                        else:
                            p.communicate(input=input, timeout=timeout)
                    except subprocess.TimeoutExpired:
                        p.kill()
                        p.wait()
                        raise
                    result = Result(p.returncode)
        except FileNotFoundError as e:
            result = Result(127, "")
            self.ui.log(f"  (not found: {e.filename})")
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

    def out(self, argv: Sequence[str], **kwargs) -> str:
        """The output of a read-only command, "" when it fails or is missing."""
        return self.run(argv, capture=True, check=False, live=False, **kwargs).out

    def ok(self, argv: Sequence[str], **kwargs) -> bool:
        """True when a quiet command succeeds (output to the log)."""
        return self.run(argv, check=False, live=False, **kwargs).ok

    def _log_file(self):
        """The run's log opened for appending, or None before the log exists."""
        if self.ui.log_path is None:
            return None
        return open(self.ui.log_path, "a", encoding="utf-8")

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
