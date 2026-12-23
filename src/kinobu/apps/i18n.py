"""The texts of the apps. Every one lives in i18n/<language>.json, with a section for each app ("welcome", "voice"…); a language or
a text that is missing is in English. The files are read in place, from the running version's files/i18n."""

import json
import os
import re

from kinobu.paths import files_dir

FOLDERS = (str(files_dir() / "i18n"),)


def language() -> str:
    """The desktop language as a two-letter code (en when unknown)."""
    raw = (os.environ.get("LANGUAGE") or os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES")
           or os.environ.get("LANG") or "en")
    return re.split(r"[_.:@]", raw)[0] or "en"


def texts(section: str, lang: str | None = None) -> dict[str, str]:
    """The texts of one app: English first, then the desktop language on top of it."""
    folder = next((f for f in FOLDERS if os.path.isdir(f)), FOLDERS[0])
    out = {}
    for code in dict.fromkeys(("en", lang or language())):
        try:
            with open(os.path.join(folder, code + ".json"), encoding="utf-8") as f:
                out.update(json.load(f).get(section, {}))
        except (OSError, ValueError):
            pass
    return out
