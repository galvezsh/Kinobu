"""The texts of the apps. Every one lives in i18n/<language>.json, with a section for each app ("welcome", "voice"…); a language or
a text that is missing is in English. The files are read in place, from the running version's files/i18n."""

import json
import os
import re

from kinobu.paths import files_dir

FOLDERS = (str(files_dir() / "i18n"),)


def language() -> str:
    """The desktop language as a two-letter code: of those that the person reads, in their order (`LANGUAGE`: "ca:es:en"), the first one that
    Kinobu speaks; their first one if there is none (en when unknown)."""
    raw = next((os.environ[v] for v in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(v)), "")
    theirs = [code for one in raw.split(":") if (code := re.split(r"[_.@]", one)[0]) not in ("", "C", "POSIX")]
    return next((code for code in theirs if any(os.path.isfile(os.path.join(folder, f"{code}.json")) for folder in FOLDERS)), theirs[0] if theirs else "en")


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
