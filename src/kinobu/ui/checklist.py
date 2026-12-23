"""The full-screen list to tick with the keyboard (the software menus)."""

import os
import select
import shutil
import termios
import textwrap
import tty
from dataclasses import dataclass

from kinobu.ui.term import Ui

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


def checklist(ui: Ui, title: str, text: str, step: str, items: list[Item], keys=read_key) -> tuple[int, list[str]]:
    """Show the list until Enter (CONFIRMED), Q (QUIT) or B (BACK); the ticked ids.

    step is "2/4" inside a series of lists (progress dots, B goes back) or "".
    """
    options = [i for i, item in enumerate(items) if not item.heading]
    on = {item.id for item in items if not item.heading and item.on}
    if not options:
        return CONFIRMED, []
    wide = max(len(items[i].label) for i in options)
    now, total = (int(x) for x in step.split("/")) if step else (0, 0)
    hint = "↑ ↓ move · Space select · A all or none · "
    if step:
        hint += "Enter finish" if now == total else "Enter next"
        if now > 1:
            hint += " · B back"
    else:
        hint += "Enter confirm"
    hint += " · Q quit"
    c = ui.c
    pos, top, result = 0, 0, CONFIRMED
    ui.put("\033[?1049h\033[?25l")
    try:
        while True:
            cols, rows = shutil.get_terminal_size((80, 24))
            cols, rows = max(cols, 40), max(rows, 10)
            wrapped = textwrap.wrap(text, cols - 4) or [""]
            room = max(3, rows - 7 - len(wrapped))
            cur = options[pos]
            if len(items) <= room:
                top = 0
            else:
                if cur <= top:
                    top = max(cur - 1, 0)
                if cur >= top + room:
                    top = cur - room + 1
            dots = " ".join(f"{c.accent}●{c.reset}" if i <= now else f"{c.dim}○{c.reset}" for i in range(1, total + 1))
            lines = ["\033[H\033[2J", f"  {c.bold}{c.accent}{title}{c.reset}   {dots}"]
            lines += [f"  {c.dim}{line}{c.reset}" for line in wrapped]
            lines.append("")
            for i in range(top, min(len(items), top + room)):
                item = items[i]
                if item.heading:
                    lines.append(f"  {c.bold}{item.label}{c.reset}")
                    continue
                mark = f"{c.accent}❯{c.reset}" if i == cur else " "
                box = f"{c.accent}[✔]{c.reset}" if item.id in on else "[ ]"
                desc = item.desc[: max(0, cols - wide - 13)]
                lines.append(f"  {mark} {box} {item.label:<{wide}}  {c.dim}{desc}{c.reset}")
            lines.append(f"  {c.dim}↓ more{c.reset}" if top + room < len(items) else "")
            ui.put("\n".join(lines) + f"\n  {c.dim}{hint[: cols - 3]}{c.reset}")
            key = keys()
            if key in ("\x1b[A", "k"):
                pos = (pos - 1) % len(options)
            elif key in ("\x1b[B", "j"):
                pos = (pos + 1) % len(options)
            elif key == " ":
                on ^= {items[cur].id}
            elif key in ("a", "A"):
                ids = {items[i].id for i in options}
                on = set() if ids <= on else ids
            elif key in ("\r", "\n"):
                break
            elif key in ("b", "B", "\x1b[D") and now > 1:
                result = BACK
                break
            elif key in ("q", "Q", "\x1b", "\x03"):
                result = QUIT
                break
    finally:
        ui.put("\033[?25h\033[?1049l")
    return result, [items[i].id for i in options if items[i].id in on]
