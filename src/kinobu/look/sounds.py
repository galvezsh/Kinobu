"""The sounds of the session: Kinobu's, the person's own, or none."""

import os

from kinobu.look.base import DATA, FILES, ThemeError, files_in, say, unlink
from kinobu.look.choice import (
    SOUND_KEYS,
    SOUND_MAX_MB,
    alone,
    copy_in,
    look_to_change,
    read_look,
    taken,
    write_look,
)

KINOBU_SOUNDS = os.path.join(FILES, "branding", "sounds")
# Kinobu's sound when the session starts and ends (kinobu-launch sound login|logout), the user's
# own, or none: chosen in Seasons and kept in look.toml. A file of the user's is copied into
# ~/.local/share/kinobu/sounds, so it keeps playing when the original is moved or deleted.
SOUND_TYPES = (".oga", ".ogg", ".opus", ".wav", ".flac", ".mp3")   # what pw-play reads
OWN_SOUNDS = os.path.join(DATA, "kinobu", "sounds")


def kinobu_sound(which):
    """The file of one of Kinobu's sounds."""
    return os.path.join(KINOBU_SOUNDS, f"{which}.oga")


def own_sound(which):
    """The user's own sound kept for login or logout (the copy), or ""."""
    folder = os.path.join(OWN_SOUNDS, which)
    try:
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith(SOUND_TYPES))
    except OSError:
        return ""
    return os.path.join(folder, files[0]) if files else ""


def sound_choice(which, look=None):
    """"kinobu", "off" or "own": what plays for login or logout (an own sound whose file is gone
    falls back to Kinobu's)."""
    value = (look or read_look())[SOUND_KEYS[which]]
    if value == "off":
        return "off"
    return "own" if value and os.path.isfile(value) else "kinobu"


def sound_file(which):
    """The file to play for login or logout, or "" when the user turned it off."""
    choice = sound_choice(which)
    if choice == "off":
        return ""
    return read_look()[SOUND_KEYS[which]] if choice == "own" else kinobu_sound(which)


def pick_sound(which, value):
    """Login or logout: "kinobu" (Kinobu's sound), "off", "own" (the copy kept before) or an audio
    file, copied into the user's folder. Nothing else changes, so no theme is applied again."""
    if which not in SOUND_KEYS:
        raise ThemeError("a session sound is login or logout")
    if value in ("kinobu", "theme", ""):
        chosen = ""
    elif value == "off":
        chosen = "off"
    elif value == "own":
        chosen = own_sound(which)
        if not chosen:
            raise ThemeError(say("no_own_sound"))
    else:
        name, raw = taken(os.path.expanduser(value), SOUND_MAX_MB)
        if not name.lower().endswith(SOUND_TYPES):
            raise ThemeError(say("not_a_sound", kinds=", ".join(SOUND_TYPES)))
        look_to_change()                       # before anything is written: it may not be possible
        chosen = copy_in(os.path.join(OWN_SOUNDS, which), name, raw)
    with alone():
        write_look({**look_to_change(), SOUND_KEYS[which]: chosen})
    if chosen not in ("", "off"):              # the new one is in its place, and in the look: the others go
        folder = os.path.dirname(chosen)
        for one in files_in(folder):
            if os.path.join(folder, one) != chosen:
                unlink(os.path.join(folder, one))
    return []
