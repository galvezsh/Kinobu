"""Willow's settings (voice.json), the voices it can speak with, and its language."""

import json
import os
import shutil

from gi.repository import GLib

from kinobu.apps.i18n import language, texts

CONFIG = os.path.join(GLib.get_user_config_dir(), "kinobu", "voice.json")

# Voice engines, lightest first: id -> (name, tier key, [(voice id, label key)])
# Voices: (id, label key, f/m, language). Each language shows its own, English for the rest.
ENGINES = {
    "piper": ("Piper", "tier_piper", [("davefx", "v_davefx", "m", "es"), ("joe", "v_joe", "m", "en"),
                                      ("kristin", "v_kristin", "f", "en")]),
    "kokoro": ("Kokoro", "tier_kokoro", [("em_santa", "v_santa", "m", "es"), ("ef_dora", "v_dora", "f", "es"),
                                         ("em_alex", "v_alex", "m", "es"), ("af_heart", "v_heart", "f", "en"),
                                         ("af_bella", "v_bella", "f", "en"), ("am_michael", "v_michael", "m", "en"),
                                         ("am_fenrir", "v_fenrir", "m", "en")]),
}
VOICE_LANGS = {"es", "en"}               # languages with their own voices so far
# How Willow answers: mode -> (model, effort). "custom" is the person's own pair. Automatic is Quick
# until it learns to pass a question on (specs/willow/plan.md, "Automatic")
MODES = {"automatic": ("haiku", "low"), "quick": ("haiku", "low"), "balanced": ("sonnet", "medium"),
         "deep": ("opus", "high")}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
CUSTOM = {"model": "haiku", "effort": "high"}
# `power` is what Kinobu 0.5 had in place of `mode`: how each one is read
POWERS = {"quick": "automatic", "smart": "custom", "strong": "balanced"}
DEFAULTS = {"engine": "kokoro", "voice": "em_santa", "continuous": True, "power": "quick",
            "mode": "automatic", "custom": CUSTOM, "pay": "plan", "calendar": "",
            "claude_voice": False, "claude_voice_offered": False, "aloud": True, "keep_talks": True,
            "background_model": "sonnet", "background_effort": "medium",
            "persona": "", "idle_close": 60}
AGENT_NAMES = {"claude": "Claude Code"}

LANG = language()
TEXTS = texts("voice", LANG)                     # i18n/<language>.json, section "voice"
LANGUAGE_NAMES = {"en": "English", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian",
                  "pt": "Portuguese"}


def t(key: str) -> str:
    """A text of Willow in the desktop language."""
    return TEXTS.get(key, key)


def voices_for(engine: str) -> list[tuple[str, str]]:
    """(voice id, label) pairs of an engine in the desktop language."""
    lang = LANG if LANG in VOICE_LANGS else "en"
    return [(v, t(label)) for v, label, _g, vl in ENGINES[engine][2] if vl in (lang, "*")]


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
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump({**config, "power": power(config)}, f, ensure_ascii=False, indent=2)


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
