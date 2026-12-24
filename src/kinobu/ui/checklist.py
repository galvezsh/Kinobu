"""The full-screen list to tick with the keyboard (the software menus)."""

import os
import select
import shutil
import termios
import textwrap
import tty
from dataclasses import dataclass

from kinobu.ui.term import Colours, Ui

CONFIRMED, QUIT, BACK = 0, 1, 2
ARROW = 0.2                     # seconds that the rest of an arrow may take, over a slow line; alone, it is Esc


@dataclass(frozen=True)
class Item:
    """One line: an option (id, label, description, ticked) or a section heading (id "-")."""

    id: str
    label: str
    desc: str = ""
    on: bool = False

    @property
    def heading(self) -> bool:
        """True for a section heading."""
        return self.id == "-"


def read_key() -> str:
    """One key from the terminal (arrows as escape sequences); "q" when there is no terminal, or not any more."""
    try:
        fd = os.open("/dev/tty", os.O_RDONLY)
    except OSError:
        return "q"
    try:
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            key = os.read(fd, 1).decode(errors="replace")
            if key == "\x1b":
                ready, _, _ = select.select([fd], [], [], ARROW)
                if ready:
                    key += os.read(fd, 2).decode(errors="replace")
            return key or "q"
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
    except (OSError, termios.error):                    # its window was closed
        return "q"
    finally:
        os.close(fd)


def hints(now: int, total: int) -> str:
    """The keys, on the last line. In a series of lists (`total`), Enter goes to the next one and B to the one before."""
    enter = "confirm" if not total else "finish" if now == total else "next"
    return f"↑ ↓ move · Space select · A all or none · Enter {enter}" + (" · B back" if now > 1 else "") + " · Q quit"


def scrolled(top: int, cur: int, room: int, count: int) -> int:
    """The first line to show, for the chosen one to be seen, with the heading above it."""
    if count <= room:
        return 0
    if cur <= top:
        top = max(cur - 1, 0)
    return cur - room + 1 if cur >= top + room else top


def drawn(c: Colours, items: list[Item], on: set[str], cur: int, top: int, room: int, cols: int) -> list[str]:
    """The lines of the list that fit, and a last one that says if there are more."""
    wide = max(len(item.label) for item in items if not item.heading)
    lines = []
    for i, item in enumerate(items[top:top + room], top):
        if item.heading:
            lines.append(f"  {c.bold}{item.label}{c.reset}")
            continue
        mark = f"{c.accent}❯{c.reset}" if i == cur else " "
        box = f"{c.accent}[✔]{c.reset}" if item.id in on else "[ ]"
        lines.append(f"  {mark} {box} {item.label:<{wide}}  {c.dim}{item.desc[: max(0, cols - wide - 13)]}{c.reset}")
    return [*lines, f"  {c.dim}↓ more{c.reset}" if top + room < len(items) else ""]


def checklist(ui: Ui, title: str, text: str, step: str, items: list[Item], keys=read_key) -> tuple[int, list[str]]:
    """Show the list until Enter (CONFIRMED), Q (QUIT) or B (BACK); the ticked ids.

    step is "2/4" inside a series of lists (progress dots, B goes back) or "".
    """
    options = [i for i, item in enumerate(items) if not item.heading]
    ids = {items[i].id for i in options}
    on = {items[i].id for i in options if items[i].on}
    if not options:
        return CONFIRMED, []
    now, total = (int(x) for x in step.split("/")) if step else (0, 0)
    c, pos, top, result = ui.c, 0, 0, None
    dots = " ".join(f"{c.accent}●{c.reset}" if i <= now else f"{c.dim}○{c.reset}" for i in range(1, total + 1))
    ui.put("\033[?1049h\033[?25l")
    try:
        while result is None:
            cols, rows = shutil.get_terminal_size((80, 24))
            cols, rows = max(cols, 40), max(rows, 10)
            wrapped = textwrap.wrap(text, cols - 4) or [""]
            room, cur = max(3, rows - 7 - len(wrapped)), options[pos]
            top = scrolled(top, cur, room, len(items))
            ui.put("\n".join(["\033[H\033[2J", f"  {c.bold}{c.accent}{title}{c.reset}   {dots}", *(f"  {c.dim}{line}{c.reset}" for line in wrapped), "",
                              *drawn(c, items, on, cur, top, room, cols)]) + f"\n  {c.dim}{hints(now, total)[: cols - 3]}{c.reset}")
            key = keys()
            if key in ("\x1b[A", "k"):
                pos = (pos - 1) % len(options)
            elif key in ("\x1b[B", "j"):
                pos = (pos + 1) % len(options)
            elif key == " ":
                on ^= {items[cur].id}
            elif key in ("a", "A"):
                on = set() if ids <= on else set(ids)
            elif key in ("\r", "\n"):
                result = CONFIRMED
            elif key in ("b", "B", "\x1b[D") and now > 1:
                result = BACK
            elif key in ("q", "Q", "\x1b", "\x03"):
                result = QUIT
    finally:
        ui.put("\033[?25h\033[?1049l")
    return result, [items[i].id for i in options if items[i].id in on]
