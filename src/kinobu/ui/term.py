"""The terminal: colours, the wordmark, status lines, the live line and the run's report."""

import itertools
import os
import random
import re
import shutil
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

GOLD = "201;165;74"
GNOME_ACCENTS = {
    "blue": "98;160;234", "teal": "51;199;222", "green": "87;227;137", "orange": "255;163;72",
    "red": "246;97;81", "pink": "240;130;180", "purple": "192;97;203", "slate": "153;170;190",
    "brown": "181;131;90",
}
FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def tint(base: int, rgb: str) -> str:
    """A ring colour: grey `base` with 12 % of the accent, as "r;g;b"."""
    parts = [int(v) for v in rgb.split(";")]
    return ";".join(str((base * 88 + v * 12) // 100) for v in parts)


@dataclass
class Colours:
    """ANSI sequences; all empty when colours are off."""

    accent: str = ""
    ring1: str = ""
    ring2: str = ""
    ok: str = ""
    warn: str = ""
    err: str = ""
    dim: str = ""
    bold: str = ""
    reset: str = ""

    @classmethod
    def make(cls, accent: str, ring1: str = "", ring2: str = "") -> "Colours":
        """Colours from an accent "r;g;b" (rings tinted from it when not given)."""
        ring1 = ring1 or tint(238, accent)
        ring2 = ring2 or tint(165, accent)
        return cls(
            accent=f"\033[38;2;{accent}m", ring1=f"\033[38;2;{ring1}m", ring2=f"\033[38;2;{ring2}m",
            ok="\033[38;2;87;227;137m", warn="\033[38;2;248;196;92m", err="\033[38;2;246;97;81m",
            dim="\033[90m", bold="\033[1m", reset="\033[0m",
        )


def pick_colours(enabled: bool, terminal_file: Path | None, gnome_accent: str) -> Colours:
    """The theme's accent for the terminal's mode when the theme engine wrote it, else GNOME's."""
    if not enabled:
        return Colours()
    if terminal_file is not None:
        try:
            parts = terminal_file.read_text().split()
        except (OSError, ValueError):
            parts = []
        if len(parts) >= 3:
            return Colours.make(parts[0], parts[1], parts[2])
    name = gnome_accent.strip("'\" \n")
    return Colours.make(GNOME_ACCENTS.get(name, GOLD))


@dataclass
class Report:
    """What the run collects for its summary: warnings, reboot reasons and next steps."""

    warnings: list[str] = field(default_factory=list)
    reboots: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    stays: list[str] = field(default_factory=list)       # what a removal leaves, and why
    settings_kept: int = 0                               # GNOME's settings the person changed after Kinobu

    def need_reboot(self, reason: str) -> None:
        """Ask for a restart at the end (once per reason)."""
        if reason not in self.reboots:
            self.reboots.append(reason)

    def next_step(self, text: str) -> None:
        """Add a next step for the user (once)."""
        if text not in self.next_steps:
            self.next_steps.append(text)


class Ui:
    """Everything printed during a run; the same lines go to the log."""

    def __init__(self, colours: Colours | None = None, out=None, tty: bool | None = None) -> None:
        """Colours, the output stream and whether it is a terminal (live line, full screen)."""
        self.c = colours or Colours()
        self.out = out or sys.stdout
        self.tty = self.out.isatty() if tty is None else tty
        self.log_path: Path | None = None
        self.report = Report()
        self.current_step = ""
        self._lock = threading.Lock()

    # --- plain output ---
    def write(self, text: str = "") -> None:
        """Print a line."""
        self.put(text + "\n")

    def put(self, text: str) -> None:
        """This on the terminal, as it is. When nobody is there any more (its window was closed, `| head`) it goes nowhere:
        what is being done to the computer still has to end well."""
        with self._lock:
            try:
                self.out.write(text)
                self.out.flush()
            except OSError:
                nowhere = os.open(os.devnull, os.O_WRONLY)
                os.dup2(nowhere, self.out.fileno())
                os.close(nowhere)

    def start_log(self, folder: Path) -> Path:
        """The run's log, begun, in a folder that is the person's alone: it has their programs, their settings and their name."""
        folder.mkdir(parents=True, exist_ok=True)
        with suppress(OSError):                # somebody else's: what is wrong is told when something is written there
            folder.chmod(0o700)
        self.log_path = folder / f"{datetime.now():%Y%m%d-%H%M%S}.log"
        return self.log_path

    def log(self, text: str) -> None:
        """Add a line to the run's log (nothing before the log exists, nor when the disk is full: that is the error to be
        told, not this)."""
        if self.log_path is not None:
            with suppress(OSError), open(self.log_path, "a", encoding="utf-8", errors="backslashreplace") as f:
                f.write(text + "\n")

    def columns(self) -> int:
        """Width of the terminal (80 when unknown)."""
        return max(40, shutil.get_terminal_size((80, 24)).columns)

    # --- status lines of the check ---
    def section(self, title: str) -> None:
        """A bold heading."""
        self.write(f"\n  {self.c.bold}{title}{self.c.reset}")

    def _line(self, colour: str, mark: str, label: str, detail: str = "") -> None:
        """One check line: mark, label, dim detail."""
        self.write(f"   {colour}{mark}{self.c.reset} {label:<34} {self.c.dim}{detail}{self.c.reset}")

    def line_ok(self, label: str, detail: str = "") -> None:
        """A requirement met."""
        self._line(self.c.ok, "✔", label, detail)

    def line_fail(self, label: str, detail: str = "") -> None:
        """A requirement missing."""
        self._line(self.c.err, "✖", label, detail)

    def line_warn(self, label: str, detail: str = "") -> None:
        """A requirement with a doubt."""
        self._line(self.c.warn, "!", label, detail)

    def fact(self, label: str, detail: str = "") -> None:
        """A fact (hardware, the software chosen)."""
        self._line(self.c.accent, "●", label, detail)

    def note(self, text: str) -> None:
        """A dim note."""
        self.write(f"  {self.c.dim}{text}{self.c.reset}")

    # --- the run's lines ---
    def step(self, text: str) -> None:
        """A step starts."""
        self.current_step = text
        self.write(f"\n  {self.c.accent}→{self.c.reset} {text}")
        self.log("")
        self.log(f"→ {text}")

    def ok(self, text: str) -> None:
        """Something done or already in place."""
        self.write(f"    {self.c.ok}✔{self.c.reset} {text}")
        self.log(f"  ✔ {text}")

    def info(self, text: str) -> None:
        """A detail."""
        self.write(f"    {self.c.dim}· {text}{self.c.reset}")
        self.log(f"  · {text}")

    def plan(self, text: str) -> None:
        """A change `plan` found (nothing is done)."""
        self.write(f"    {self.c.accent}+{self.c.reset} {text}")

    def warn(self, text: str) -> None:
        """A problem that does not stop the run: shown now and again in the summary."""
        self.write(f"    {self.c.warn}! {text}{self.c.reset}")
        self.log(f"  ! {text}")
        self.report.warnings.append(text)

    def block_header(self, index: int, total: int, title: str, desc: str) -> None:
        """Progress dots, the block's title and what it does."""
        dots = " ".join(
            f"{self.c.accent}●{self.c.reset}" if i <= index else f"{self.c.dim}○{self.c.reset}"
            for i in range(1, total + 1)
        )
        self.write(f"\n\n  {dots}  {self.c.bold}{self.c.accent}{title}{self.c.reset}")
        self.write(f"  {self.c.dim}{desc}{self.c.reset}")
        self.log("")
        self.log(f"━━ {index}/{total} {title} ━━")

    # --- the wordmark ---
    def banner(self, version: str, wordmark: Path, taglines: Path) -> None:
        """The KINOBU wordmark (its O is the rings), the version and a random tagline."""
        try:
            word = wordmark.read_text(encoding="utf-8").splitlines()
        except OSError:
            word = []
        try:
            tagline = random.choice(taglines.read_text(encoding="utf-8").split("\n")[:-1] or [""])
        except (OSError, IndexError):
            tagline = ""
        caption = f"{self.c.accent}v{version}{self.c.reset} {self.c.dim}· {tagline}{self.c.reset}"
        wide = max((len(line.replace("$1", "").replace("$2", "").replace("$3", "")) for line in word), default=0)
        self.write()
        if not word or self.columns() < wide + 4:
            self.write(f"  {self.c.bold}{self.c.accent}Kinobu{self.c.reset} {caption}\n")
            return
        for line in word:
            line = line.replace("$1", self.c.ring1).replace("$2", self.c.ring2).replace("$3", self.c.accent)
            self.write(f"  {line}{self.c.reset}")
        self.write(f"\n  {caption}\n")

    # --- the live line ---
    @contextmanager
    def live(self, text: Callable[[], str]) -> Iterator[None]:
        """While the block runs, a spinner with text() (the last log line, megabytes...)."""
        if not self.tty:
            yield
            return
        stop = threading.Event()

        def spin() -> None:
            """Redraw the line every 0.1 s until stopped."""
            for frame in itertools.cycle(FRAMES):
                if stop.wait(0.1):
                    break
                width = self.columns() - 8
                self.put(f"\r\033[K    {self.c.accent}{frame}{self.c.reset} {self.c.dim}{text()[:width]}{self.c.reset}")

        thread = threading.Thread(target=spin, daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join()
            self.put("\r\033[K")

    def log_end(self) -> int:
        """Where the log is now, for `logged`."""
        try:
            return self.log_path.stat().st_size if self.log_path is not None else 0
        except OSError:
            return 0

    def logged(self, since: int) -> str:
        """What the log has from there on: what a command said, in its own words."""
        try:
            with open(self.log_path or os.devnull, "rb") as f:
                f.seek(since)
                return strip_ansi(f.read().decode("utf-8", "replace"))
        except OSError:
            return ""

    def last_log_line(self) -> str:
        """The last non-empty line of the log, without escape sequences (for the live line)."""
        if self.log_path is None:
            return "working…"
        try:
            with open(self.log_path, "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 600))
                tail = f.read().decode("utf-8", "replace")
        except OSError:
            return "working…"
        lines = [strip_ansi(x).strip() for x in tail.replace("\r", "\n").split("\n")]
        lines = [x for x in lines if x and not x.startswith("$ ")]
        return lines[-1] if lines else "working…"

    # --- the end ---
    def summary(self, log: Path | None, backup: Path | None, home: Path) -> None:
        """Done: warnings, reboot reasons, next steps, where the log and the backup are."""
        r = self.report
        self.write(f"\n\n  {self.c.ok}{self.c.bold}✔ Done{self.c.reset}")
        if r.warnings:
            self.section("To look at")
            for text in r.warnings:
                self.write(f"    {self.c.warn}!{self.c.reset} {text}")
        self.stays()
        if r.reboots:
            self.section("Restart the computer to finish")
            for text in r.reboots:
                self.write(f"    · {text}")
        if r.next_steps:
            self.section("Next steps")
            for text in r.next_steps:
                self.write(f"    · {text}")
        self.write()
        if backup is not None:
            self.note(f"Your GNOME settings before this run: {tilde(backup, home)}")
        if log is not None:
            self.note(f"Everything that was done is in {tilde(log, home)}")
        self.write()

    def stays(self) -> None:
        """What a removal leaves as it is, and why."""
        lines = list(self.report.stays)
        if self.report.settings_kept:
            lines.append(f"{self.report.settings_kept} GNOME setting(s) that you changed yourself")
        if lines:
            self.section("This stays")
            for text in lines:
                self.write(f"    · {text}")

    def failure(self, message: str, hint: str, block: str, home: Path, again: str,
                back: str = "") -> None:
        """Where it failed in plain words, the last log lines, how to go on and, after a failed update, how to go
        back to the version before."""
        where = f" in {self.c.bold}{block}{self.c.reset}" if block else ""
        step = f" ({self.current_step})" if self.current_step else ""
        self.write(f"\r\033[K\n  {self.c.err}{self.c.bold}✖ Something failed{self.c.reset}{where}{step}")
        self.write(f"    {message}")
        if hint:
            self.write(f"    {hint}")
        if self.log_path is not None and self.log_path.exists():
            for line in self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-12:]:
                self.write(f"    {self.c.dim}{strip_ansi(line)[:160]}{self.c.reset}")
            self.write(f"\n  The whole log: {tilde(self.log_path, home)}")
        self.write(f"  To try again: {again} (it only redoes what is missing)" + ("" if back else "\n"))
        if back:
            self.write(f"  To go back to Kinobu {back}: kinobu rollback\n")


def strip_ansi(text: str) -> str:
    """Text without terminal escape sequences: neither those of colours and moves, nor a window's title, nor a choice of letters."""
    text = re.sub(r"\033(?:\][^\a\033]*(?:\a|\033\\)|[()*+][0-~])", "", text)
    out, i = [], 0
    while i < len(text):
        if text[i] == "\033":
            i += 1
            if i < len(text) and text[i] == "[":
                i += 1
                while i < len(text) and not ("@" <= text[i] <= "~"):
                    i += 1
            i += 1
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def tilde(path: Path, home: Path) -> str:
    """A path with the home folder written as ~."""
    text = str(path)
    return "~" + text[len(str(home)):] if text.startswith(str(home) + "/") else text


def elapsed(start: float) -> str:
    """Minutes and seconds since start."""
    seconds = int(time.monotonic() - start)
    return f"{seconds // 60} min {seconds % 60} s" if seconds >= 60 else f"{seconds} s"


def plural(count: int, word: str) -> str:
    """"1 theme", "2 themes"."""
    return f"{count} {word}" + ("" if count == 1 else "s")
