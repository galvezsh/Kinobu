"""Willow's cards: how a plan is asked. Until it has its own (specs/willow/tasks.md, T5c), each one is Gate, a window
in a process apart."""

import subprocess
import sys
import threading

from kinobu.willow.server import RUN
from kinobu.willow.settings import t
from kinobu.willow.tools import Plan

WAIT = 120                                     # seconds; then, nobody answered
ANSWERS = {"allow": "yes", "deny": "no"}


class Gate:
    """The desk's `ask`: it comes from any thread, one card at a time."""

    def __init__(self):
        """No card up."""
        self.lock, self.window, self.closed = threading.Lock(), None, False

    def ask(self, plan: Plan, cancelled: threading.Event) -> str:
        """Puts it up and waits. Closed, out of time or cancelled: "nobody"."""
        texts = {"agent": t("app"), "question": t("card_asks"), "tool": plan.say, "detail": "\n".join(plan.lines),
                 "title": t("app"), "allow": t("card_yes"), "deny": t("card_no"), "countdown": t("card_countdown")}
        argv = [sys.executable, "-I", "-X", "utf8", str(RUN), "gate", f"--timeout={WAIT}",
                *(f"--{name}={text}" for name, text in texts.items())]      # "=": a text may begin with a dash
        with self.lock:
            if self.closed:
                return "nobody"
            try:
                window = self.window = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            except OSError:
                return "nobody"
        try:
            while not cancelled.is_set():
                try:
                    return ANSWERS.get(window.communicate(timeout=0.2)[0].strip(), "nobody")
                except subprocess.TimeoutExpired:
                    continue
            return "nobody"
        finally:
            if window.poll() is None:
                window.terminate()
                window.wait()

    def close(self) -> None:
        """Willow goes, and at once its card with it: what was up is a no, and so is what comes."""
        with self.lock:
            self.closed = True
            if self.window and self.window.poll() is None:
                self.window.terminate()
