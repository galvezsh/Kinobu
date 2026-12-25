#!/usr/bin/env python3
"""Runs a command in a pseudo-terminal and answers it as a person would: Enter at Kinobu's questions
and menus, the password when sudo asks. Prints everything and copies it to LOG.
With KINOBU_VM_TICK=all, everything is ticked in a list that says "Enter confirm" (kinobu remove's); with last, in the last
menu of an install (Steam's: once it is there it comes ticked, and this would take the tick off).
Usage: answer.py LOG -- COMMAND...   (the password comes from $KINOBU_VM_PASSWORD; at most 3 hours)"""

import fcntl
import os
import pty
import re
import select
import struct
import sys
import termios
import time

ANSWERS = (   # what is on screen → what to type
    (re.compile(rb"\[sudo\][^\n]*: ?$|contrase\xc3\xb1a[^\n]*: ?$|password[^\n]*: ?$", re.I | re.M), "password"),
    (re.compile(rb"Press Enter|Enter next|Enter finish|Enter confirm|Pulsa Intro"), "\r"),
)
LIMIT = 3 * 3600


def main(argv: list[str]) -> int:
    """Run, answer, log; the command's exit code."""
    log_path, cmd = argv[0], argv[argv.index("--") + 1:]
    password = os.environ.get("KINOBU_VM_PASSWORD", "")
    pid, fd = pty.fork()
    if pid == 0:
        os.execvp(cmd[0], cmd)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))
    out, answered, start = b"", 0, time.time()
    tick = {"all": b"Enter confirm", "last": b"Enter finish"}.get(os.environ.get("KINOBU_VM_TICK", ""))
    with open(log_path, "wb") as log:
        while time.time() - start < LIMIT:
            ready, _, _ = select.select([fd], [], [], 0.5)
            if not ready:
                continue
            try:
                data = os.read(fd, 65536)
            except OSError:
                break
            if not data:
                break
            out += data
            log.write(data)
            log.flush()
            sys.stdout.buffer.write(data)
            sys.stdout.flush()
            time.sleep(0.3)                    # let the prompt finish drawing
            for pattern, reply in ANSWERS:
                matches = list(pattern.finditer(out, answered))
                if matches:
                    answered = matches[-1].end()
                    if tick and tick in matches[-1].group():
                        tick, reply = None, "a"             # the list is drawn again: Enter comes then
                    os.write(fd, ((password + "\r") if reply == "password" else reply).encode())
                    break
    if time.time() - start >= LIMIT:
        os.kill(pid, 9)
        print(f"\nanswer.py: stopped after {LIMIT} s", file=sys.stderr)
    try:
        _, status = os.waitpid(pid, 0)
    except ChildProcessError:
        return 1
    return os.waitstatus_to_exitcode(status)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
