#!/usr/bin/env python3
"""A touchpad that does not exist, for the test VM (as root there: it needs /dev/uinput). GNOME takes it as a
real one, so Kinobu's gestures are tested from the fingers to the window.

Usage: touchpad.py MOVE...   each MOVE is FINGERS:DX:DY in millimetres (3:-40:0 three fingers to the left),
                             pFINGERS:OPENING:OPENING... a hand that closes or opens (p4:1.3:0.45, the thumb and three; p4:1.3:0.7:1.3, there
                             and back; P4: its fingers leave one by one), or a pause in seconds (0.5).
Prints nothing; the device goes away at the end."""

import fcntl
import math
import os
import struct
import sys
import time

EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
ABS_X, ABS_Y, SLOT, MT_X, MT_Y, TRACKING = 0x00, 0x01, 0x2F, 0x35, 0x36, 0x39
BTN_LEFT, BTN_TOUCH = 0x110, 0x14A
TOOLS = {1: 0x145, 2: 0x14D, 3: 0x14E, 4: 0x14F, 5: 0x148}
WIDTH, HEIGHT, RESOLUTION = 110, 70, 30                          # millimetres, units per millimetre
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_ABSBIT, UI_SET_PROPBIT = 0x40045564, 0x40045565, 0x40045567, 0x4004556E
UI_DEV_SETUP, UI_ABS_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405C5503, 0x401C5504, 0x5501, 0x5502


class Touchpad:
    """The device and its fingers."""

    def __init__(self) -> None:
        """Create it and give GNOME a moment to notice."""
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        for bit in (EV_KEY, EV_ABS):
            fcntl.ioctl(self.fd, UI_SET_EVBIT, bit)
        for key in (BTN_LEFT, BTN_TOUCH, *TOOLS.values()):
            fcntl.ioctl(self.fd, UI_SET_KEYBIT, key)
        for prop in (0, 2):                                      # a pointer, with the button under the pad
            fcntl.ioctl(self.fd, UI_SET_PROPBIT, prop)
        x, y = WIDTH * RESOLUTION, HEIGHT * RESOLUTION
        for axis, top, res in ((ABS_X, x, RESOLUTION), (ABS_Y, y, RESOLUTION), (SLOT, 4, 0), (MT_X, x, RESOLUTION),
                               (MT_Y, y, RESOLUTION), (TRACKING, 65535, 0)):
            fcntl.ioctl(self.fd, UI_SET_ABSBIT, axis)
            fcntl.ioctl(self.fd, UI_ABS_SETUP, struct.pack("<Hxxiiiiii", axis, 0, 0, top, 0, 0, res))
        fcntl.ioctl(self.fd, UI_DEV_SETUP, struct.pack("<HHHH80sI", 0x18, 0x1D6B, 0x4B4E, 1, b"Kinobu test touchpad", 0))
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        self.touches = 0
        time.sleep(1.5)

    def send(self, *events: tuple[int, int, int]) -> None:
        """One report."""
        for kind, code, value in (*events, (EV_SYN, 0, 0)):
            os.write(self.fd, struct.pack("<qqHHi", 0, 0, kind, code, value))

    def touch(self, places: list[tuple[float, float]], down: bool = False) -> None:
        """Every finger in its place, in millimetres; `down`: they have just come."""
        report = [(EV_KEY, BTN_TOUCH, 1), (EV_KEY, TOOLS[len(places)], 1)] if down else []
        for i, (x, y) in enumerate(places):
            report.append((EV_ABS, SLOT, i))
            if down:
                self.touches += 1
                report.append((EV_ABS, TRACKING, self.touches))
            now = round(x * RESOLUTION), round(y * RESOLUTION)
            report += [(EV_ABS, MT_X, now[0]), (EV_ABS, MT_Y, now[1])]
            if i == 0:
                report += [(EV_ABS, ABS_X, now[0]), (EV_ABS, ABS_Y, now[1])]
        self.send(*report)
        time.sleep(0.012)

    def lift(self, fingers: int, one_by_one: bool = False) -> None:
        """They leave: at once, or as those of a hand without hurry."""
        for left in range(fingers - 1, -1, -1) if one_by_one else [0]:
            gone = [left] if one_by_one else range(fingers)
            now = [(EV_KEY, TOOLS[left], 1)] if left else [(EV_KEY, BTN_TOUCH, 0)]
            self.send(*(event for i in gone for event in ((EV_ABS, SLOT, i), (EV_ABS, TRACKING, -1))),
                      (EV_KEY, TOOLS[left + 1 if one_by_one else fingers], 0), *now)
            time.sleep(0.15 if one_by_one else 0)
        time.sleep(0.6)

    def swipe(self, fingers: int, dx: float, dy: float) -> None:
        """Fingers down, moved at a hand's pace, up."""
        steps = max(8, int((abs(dx) + abs(dy)) / 2))
        for step in range(steps + 1):
            gone = step / steps - 0.5
            self.touch([(WIDTH / 2 + (i - (fingers - 1) / 2) * 18 + dx * gone, HEIGHT / 2 + dy * gone) for i in range(fingers)], step == 0)
        self.lift(fingers)

    def pinch(self, fingers: int, openings: list[float], one_by_one: bool) -> None:
        """A thumb below and the others above it in an arc (or one, across): from each opening of the hand to the next, 1 being the usual one."""
        arc = [math.pi * i / (fingers - 2) for i in range(fingers - 1)] if fingers > 2 else []
        hand = [(-6, 20), *((-22 * math.cos(at), -13 - 5 * math.sin(at)) for at in arc)] if arc else [(-16, 9), (16, -9)]
        steps = 30
        for step in range(steps * (len(openings) - 1) + 1):
            part = min(step // steps, len(openings) - 2)
            size = openings[part] + (openings[part + 1] - openings[part]) * (step - part * steps) / steps
            self.touch([(WIDTH / 2 + x * size, HEIGHT * 0.52 + y * size) for x, y in hand], step == 0)
        self.lift(fingers, one_by_one)

    def close(self) -> None:
        """Take it away."""
        fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        os.close(self.fd)


def main() -> None:
    """Every move in order."""
    pad = Touchpad()
    try:
        for move in sys.argv[1:]:
            if move[0] in "pP":
                fingers, *openings = move[1:].split(":")
                pad.pinch(int(fingers), [float(one) for one in openings], move[0] == "P")
            elif ":" in move:
                fingers, dx, dy = move.split(":")
                pad.swipe(int(fingers), float(dx), float(dy))
            else:
                time.sleep(float(move))
    finally:
        pad.close()


if __name__ == "__main__":
    main()
