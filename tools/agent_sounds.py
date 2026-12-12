#!/usr/bin/env python3
"""Draws the sounds of the agents' notices from code, with the wood of tools/login_sound.py:

    python3 tools/agent_sounds.py          # files/branding/sounds/agent-*.oga

The number of notes says what happened (the author, 2026-12-12): three quick ones up, finished; three quick ones
down, failed; two, like a question ("what do I do?"), it waits for an answer; one ("hey, listen"), it needs
permission. Nearly dry and all equally loud, to be heard from a distance."""
import math
import pathlib

import login_sound as ls

OUT = pathlib.Path(__file__).resolve().parent.parent / "files" / "branding" / "sounds"
D4, F4, A4, D5, A5, B5, D6 = 293.66, 349.23, 440.0, 587.33, 880.0, 987.77, 1174.66
SOUNDS = {                             # the notes (start in seconds, pitch) and how fast they die
    "finished": (((0.0, D5), (0.11, A5), (0.22, D6)), 6.5),
    "failed": (((0.0, A4), (0.11, F4), (0.22, D4)), 6.5),
    "answer": (((0.0, A5), (0.20, B5)), 6.5),
    "permission": (((0.0, A5),), 4.5),
}
ROOMS = ([(0.0297, 0.6), (0.0371, 0.58), (0.0411, 0.56), (0.0437, 0.54)],      # left and right
         [(0.0311, 0.6), (0.0359, 0.58), (0.0423, 0.56), (0.0449, 0.54)])
SECONDS, FADE = 0.9, 0.12
LOUD, TOP = -17.0, -3.0                # dB: the loudest tenth of a second (Ubuntu's "complete": -16.6) and the peak


def decibels(value):
    """A level from 0 to 1 in dB."""
    return 20 * math.log10(value)


def sound(notes, decay):
    """One sound, left and right."""
    track = ls.silence(SECONDS)
    for start, pitch in notes:
        ls.add(track, ls.note(pitch, SECONDS - start, ls.MARIMBA, attack=0.003, decay=decay), start, 0.3)
    sides = [ls.reverb(track, room, mix=0.06) for room in ROOMS]
    window = ls.RATE // 10
    loud = max(math.sqrt(sum(v * v for v in sides[0][i:i + window]) / window)
               for i in range(0, len(track) - window, window // 2))
    top = max(abs(v) for side in sides for v in side)
    gain = 10 ** (min(LOUD - decibels(loud), TOP - decibels(top)) / 20)
    fade = int(FADE * ls.RATE)
    return [[v * gain * min(1.0, (len(side) - i) / fade) for i, v in enumerate(side)] for side in sides]


if __name__ == "__main__":
    for name, drawn in SOUNDS.items():
        ls.encode(OUT / f"agent-{name}.oga", *sound(*drawn))
