"""Willow's settings (voice.json), the voices it can speak with, and its language."""

import json
import os
import shutil
import tempfile
from collections.abc import Callable
from functools import lru_cache

from gi.repository import GLib

from kinobu.apps.i18n import language, texts

CONFIG = os.path.join(GLib.get_user_config_dir(), "kinobu", "voice.json")

# Voice engines, lightest first: id -> (name, tier key, [(voice id, label key)])
# Voices: (id, label key, f/m, language). Each language shows its own, English for the rest. Kokoro's are all in one file
ENGINES = {
    "piper": ("Piper", "tier_piper", [("davefx", "v_davefx", "m", "es"), ("joe", "v_joe", "m", "en"),
                                      ("kristin", "v_kristin", "f", "en")]),
    "kokoro": ("Kokoro", "tier_kokoro", [("em_santa", "v_santa", "m", "es"), ("ef_dora", "v_dora", "f", "es"),
                                         ("em_alex", "v_alex", "m", "es"), ("af_heart", "v_heart", "f", "en"),
                                         ("af_bella", "v_bella", "f", "en"), ("am_michael", "v_michael", "m", "en"),
                                         ("am_fenrir", "v_fenrir", "m", "en"), ("ff_siwis", "v_siwis", "f", "fr"),
                                         ("if_sara", "v_sara", "f", "it"), ("im_nicola", "v_nicola", "m", "it"),
                                         ("pf_dora", "v_dora", "f", "pt"), ("pm_alex", "v_alex", "m", "pt"),
                                         ("pm_santa", "v_santa", "m", "pt")]),
}
# How Willow answers: mode -> (model, effort). "custom" is the person's own pair. Automatic is Quick
# that passes on by itself what is beyond it (`claude.Talk.think`)
MODES = {"automatic": ("haiku", "low"), "quick": ("haiku", "low"), "balanced": ("sonnet", "medium"),
         "deep": ("opus", "high")}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
CUSTOM = {"model": "haiku", "effort": "high"}
# `power` is what Kinobu 0.5 had in place of `mode`: how each one is read
POWERS = {"quick": "automatic", "smart": "custom", "strong": "balanced"}
DEFAULTS = {"engine": "kokoro", "voice": "em_santa", "continuous": True, "power": "quick",
            "mode": "automatic", "custom": CUSTOM, "pay": "plan", "calendar": "",
            "aloud": True, "persona": "", "idle_close": 60}
AGENT_NAMES = {"claude": "Claude Code"}

LANG = language()
TEXTS = texts("voice", LANG)                     # i18n/<language>.json, section "voice"
LANGUAGE_NAMES = {"en": "English", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian",
                  "pt": "Portuguese"}


def t(key: str) -> str:
    """A text of Willow in the desktop language."""
    return TEXTS.get(key, key)


@lru_cache
def texts_of(lang: str) -> dict[str, str]:
    """Willow's texts in another language."""
    return texts("voice", lang)


def words(key: str, lang: str) -> tuple[str, str]:
    """A list of words that the person may say, in the desktop language and in the one they are speaking."""
    return t(key), texts_of(lang).get(key, "")


def voices_for(engine: str) -> list[tuple[str, str]]:
    """(voice id, label) pairs of an engine in the desktop language."""
    voices = ENGINES[engine][2]
    lang = LANG if LANG in {vl for *_, vl in voices} else "en"
    return [(v, t(label)) for v, label, _g, vl in voices if vl == lang]


def voice_in(config: dict, lang: str) -> tuple[str, str] | None:
    """(engine, voice) to say something in that language: the one chosen if it is the desktop's or the voice's own; if not, one of
    Kokoro's, which is always there, of the same gender if it has it. None if nobody speaks it."""
    chosen, kokoro = config["voice"], ENGINES["kokoro"][2]
    if lang == LANG or any(v == chosen and vl == lang for _name, _tier, voices in ENGINES.values() for v, _l, _g, vl in voices):
        return config["engine"], chosen
    own = sorted((g != ("f" if female(chosen) else "m"), n, v) for n, (v, _l, g, vl) in enumerate(kokoro) if vl == lang)
    return ("kokoro", own[0][2]) if own else None


def female(voice: str) -> bool:
    """True for a woman's voice."""
    genders = {v: g for _name, _tier, voices in ENGINES.values() for v, _l, g, _vl in voices}
    return genders.get(voice) == "f"


def power(config: dict) -> str:
    """What Kinobu 0.5 reads in place of the mode (`kinobu rollback`)."""
    return "strong" if config["mode"] in ("balanced", "deep") else "quick"


def model(config: dict) -> tuple[str, str]:
    """(model, effort) of the mode chosen."""
    if config["mode"] == "custom":
        return config["custom"]["model"], config["custom"]["effort"]
    return MODES[config["mode"]]


def valid_custom(custom: object) -> bool:
    """True when it names a model and an effort that exists."""
    return (isinstance(custom, dict) and isinstance(custom.get("model"), str) and bool(custom["model"])
            and custom.get("effort") in EFFORTS)


def same_kind(value: object, other: object) -> bool:
    """Whether a value of the file, which a hand may have written, is of the kind that it has to be."""
    number = isinstance(other, int) and not isinstance(other, bool)
    return isinstance(value, int | float) and not isinstance(value, bool) if number else type(value) is type(other)


def load() -> dict:
    """voice.json over the defaults. One of Kinobu 0.5 has no `mode`: it comes from its `power`."""
    config, saved = dict(DEFAULTS), {}
    try:
        with open(CONFIG, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        pass
    if not isinstance(saved, dict):
        saved = {}
    saved = {name: value for name, value in saved.items() if name not in DEFAULTS or same_kind(value, DEFAULTS[name])}
    config.update(saved)
    if config["engine"] not in ENGINES:
        config["engine"] = DEFAULTS["engine"]
    if "mode" not in saved:
        config["mode"] = POWERS.get(config["power"], DEFAULTS["mode"])
    elif config["mode"] not in (*MODES, "custom"):
        config["mode"] = DEFAULTS["mode"]
    config["custom"] = dict(config["custom"] if valid_custom(config["custom"]) else CUSTOM)
    config["power"] = power(config)
    ids = [v for v, _label in voices_for(config["engine"])]
    if config["voice"] not in ids:                     # e.g. a Spanish voice on an English desktop
        config["voice"] = ids[0]
    return config


def save(config: dict) -> None:
    """Writes voice.json, with the `power` that Kinobu 0.5 reads."""
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    write_whole(CONFIG, json.dumps({**config, "power": power(config)}, ensure_ascii=False, indent=2))


def keep(config: dict, tell: Callable[[str, str], object]) -> None:
    """The same for the talk, which goes on: what could not be written (a full disk) counts until Willow ends, and that is told."""
    try:
        save(config)
    except OSError:
        tell("failed", t("not_kept"))


def write_whole(path: str, text: str) -> None:
    """A file of the person's with another content, that only they can read: all of it is on the disk before it takes the place
    of the one of before. OSError, and that one is still there."""
    path = os.path.realpath(path)              # it may be a link to where they keep it
    number, new = tempfile.mkstemp(dir=os.path.dirname(path), prefix=f".{os.path.basename(path)}.")
    try:
        with open(number, "w", encoding="utf-8", errors="surrogateescape") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, path)
    except OSError:
        os.unlink(new)
        raise


def agent_path() -> str | None:
    """The default agent's program: the one chosen in Kinobu, or Claude Code."""
    try:
        with open(os.path.join(GLib.get_user_config_dir(), "kinobu", "agent"), encoding="utf-8") as f:
            path = f.read().strip()
    except OSError:
        path = ""
    return path if os.access(path, os.X_OK) else shutil.which("claude")


def agent_name() -> str:
    """Its name, as people know it."""
    path = agent_path() or ""
    return AGENT_NAMES.get(os.path.basename(path), os.path.basename(path) or "?")
