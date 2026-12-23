"""The question while Willow's window is not in sight: Gate, a window in a process apart (specs/willow/states.md, "Cards")."""

import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from kinobu.tools import notify
from kinobu.willow import process
from kinobu.willow.server import RUN, folder, mine
from kinobu.willow.settings import t
from kinobu.willow.tools import Plan

WAIT = 120                                     # seconds from when it is in sight, there or here; then, nobody answered


def listed(lines: tuple[str | tuple[str, ...], ...]) -> str:
    """A file with the whole list, one per line (a text has its own), that only the person can read: a command line has a limit,
    and everybody on the computer sees it."""
    number, path = tempfile.mkstemp(dir=folder(), prefix=mine(), suffix=".list")      # 0600
    with open(number, "w", encoding="utf-8", errors="replace") as file:
        file.write("\n".join(one if isinstance(one, str) else "  ".join(" ".join(part.splitlines()) for part in one) for one in lines))
    return path


class Gate:
    """The question in a window of its own: it comes from any thread, one at a time."""

    def __init__(self):
        """No card up."""
        self.lock, self.window, self.closed = threading.Lock(), None, False

    def ask(self, plan: Plan, gone: Callable[[], bool]) -> str:
        """Puts it up and waits. Out of time, or with no window: "nobody". "" when `gone` says that it is not asked here any more."""
        try:
            whole = listed(plan.lines)
        except OSError:
            return "nobody"
        try:
            return self.show(plan.say, whole, gone, plan.choices)
        finally:
            Path(whole).unlink(missing_ok=True)

    def show(self, question: str, whole: str, gone: Callable[[], bool], choices: tuple[str, ...] = ()) -> str:
        """The window, with the list that is in the file `whole`."""
        answers = {"deny": "no", **({str(n): one for n, one in enumerate(choices, 1)} or {"allow": "yes"})}
        texts = {"agent": t("app"), "question": t("card_asks"), "detail-file": whole, "title": t("app"),
                 "allow": t("card_yes"), "deny": t("card_no"), "countdown": t("card_countdown"), "more": notify.t("more")}
        argv = [sys.executable, "-I", "-X", "utf8", str(RUN), "gate", f"--timeout={WAIT}",
                *(f"--{name}={text}" for name, text in texts.items()), *(f"--choice={t(one)}" for one in choices)]      # "=": a text may begin with a dash
        with self.lock:
            if self.closed:
                return "nobody"
            try:
                window = self.window = process.start(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                                     env=notify.private(tool=question))
            except OSError:
                return "nobody"
        try:
            while not gone():
                try:
                    return answers.get(window.communicate(timeout=0.2)[0].strip(), "nobody")
                except subprocess.TimeoutExpired:
                    continue
            return ""
        finally:
            process.end(window)

    def close(self) -> None:
        """Willow goes, and at once its card with it."""
        with self.lock:
            self.closed = True
            process.end(self.window)
