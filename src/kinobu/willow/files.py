"""The person's files: which ones Willow may touch at all (specs/willow/plan.md, "What is never read"), finding one and
reading it."""

import contextlib
import os
import re
import subprocess
import time
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from fnmatch import fnmatch
from pathlib import Path
from typing import TYPE_CHECKING

from gi.repository import Gio, GLib

from kinobu import unseen
from kinobu.willow import documents
from kinobu.willow.tools import LOOK, Done, Plan, Refused, Tool, from_outside, plain, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

DISKS = ("/media", "/run/media", "/mnt")
SECRETS = ("*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.kdb", "*.kdbx", "*.ppk", "*.ovpn", "*.jks", "*.keystore",
           "id_rsa*", "id_ed25519*", "id_ecdsa*", "id_dsa*")
FOLDERS = {"desktop": "DESKTOP", "documents": "DOCUMENTS", "downloads": "DOWNLOAD", "music": "MUSIC", "pictures": "PICTURES",
           "public": "PUBLIC_SHARE", "templates": "TEMPLATES", "videos": "VIDEOS"}
PROFILES = "common"                            # in snap/*/: where browsers keep theirs
NOWHERE = "There is no such file or folder. Nothing was done."


def secret(name: str) -> bool:
    """True for a name that is never read, wherever it is."""
    return name.startswith(".") or any(fnmatch(name.lower(), one) for one in SECRETS)


def forbidden(path: Path) -> bool:
    """True for what is never read, opened nor moved. `path` is already resolved: a link does not get round it."""
    home = Path.home().resolve()
    root = next((one for one in (home, *map(Path, DISKS)) if path.is_relative_to(one)), None)
    if root is None:
        return True
    parts = path.relative_to(root).parts
    return (any(map(secret, parts))
            or root == home and parts[:1] == ("snap",) and parts[2:3] == (PROFILES,))


def reachable(text: str, itself: bool = False) -> Path:
    """The real path of a file or folder of the person's. One that is never read is said not to be there: that
    it is may tell something. `itself`: a shortcut is its own, in its place, and not what it leads to."""
    try:
        path = Path(text).expanduser()
        if path.is_absolute() and not forbidden(real := path.resolve(strict=True)):
            own = path.parent.resolve() / path.name
            if not itself or not own.is_symlink():
                return real
            if not forbidden(own):
                return own
    except (OSError, RuntimeError, ValueError):
        pass
    raise Refused(NOWHERE)


def own_folder(what: str) -> str | None:
    """The path of Downloads, Documents…, called in English or as this computer calls it."""
    for name, key in FOLDERS.items():
        path = GLib.get_user_special_dir(getattr(GLib.UserDirectory, f"DIRECTORY_{key}"))
        if path and Path(path) != Path.home() and plain(what) in (name, plain(Path(path).name)):
            return path
    return None


def reach(desk: "Desk", text: str, itself: bool = False) -> Path:
    """The same, also by the short name that `files_find` gave it."""
    return reachable(str(desk.names.thing(text.strip(), Path) or text), itself)


def launch(uri: str) -> None:
    """Opens an address or a file with its app."""
    try:
        Gio.AppInfo.launch_default_for_uri(uri, None)
    except GLib.Error as error:
        raise Refused(f"It could not be opened: {error.message}") from error


# --- Finding -------------------------------------------------------------------------------------------
LISTED = 100                                   # files that the model is told of
LOOKED = 3.0                                   # seconds going through the folders
INSIDE = 2.0                                   # and opening Word's and LibreOffice's files, which GNOME's index does not
QUERY = 'SELECT ?url {{ ?what fts:match "{}*" ; nie:isStoredAs ?file . ?file nie:url ?url }} LIMIT 5000'
HEAVY = ("node_modules", "__pycache__", "site-packages")       # what programs keep by the thousand
KINDS = {
    "picture": (), "video": (), "music": (),   # by their content type
    "pdf": (".pdf",),
    "document": (".pdf", ".doc", ".docx", ".docm", ".odt", ".ott", ".rtf", ".txt", ".md", ".epub"),
    "spreadsheet": (".xls", ".xlsx", ".xlsm", ".ods", ".csv"),
    "presentation": (".ppt", ".pptx", ".pptm", ".odp"),
    "installer": (".deb", ".rpm", ".appimage", ".run", ".flatpakref", ".flatpak", ".snap", ".exe", ".msi"),
    "compressed": (".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".xz", ".bz2", ".zst"),
    "folder": (),
}
TYPES = {"picture": "image/", "video": "video/", "music": "audio/"}


@dataclass
class Found:
    """A file or a folder, and the words that it has."""

    path: Path
    folder: bool
    size: int
    when: float
    words: set[str] = field(default_factory=set)
    named: int = 0                             # how many of them are in its name
    to: Path | None = None                     # where it leads, if it is a shortcut


def bare(text: str) -> str:
    """Without accents nor capitals, to compare."""
    return "".join(one for one in unicodedata.normalize("NFKD", text) if not unicodedata.combining(one)).lower()


def is_kind(name: str, folder: bool, kind: str) -> bool:
    """Whether a name is of that kind; with none asked for, everything is."""
    if not kind or folder or kind == "folder":
        return not kind or folder and kind == "folder"
    if kind in TYPES:
        return (Gio.content_type_guess(name, None)[0] or "").startswith(TYPES[kind])
    return name.lower().endswith(KINDS[kind])


def walk(top: Path, projects: bool, end: float) -> Iterator[Found]:
    """All that there is in a folder, what is never read aside. A shortcut is itself, in its place, and what it leads to is
    looked at once, for many people have their Documents on another disk. `projects`: those of `git` too. It stops at `end`."""
    seen, waiting = set(), [top]
    while waiting and time.monotonic() < end:
        folder = waiting.pop(0)
        try:
            folder = folder.resolve()
            about = folder.stat()
            if (about.st_dev, about.st_ino) in seen or forbidden(folder):
                continue
            seen.add((about.st_dev, about.st_ino))
            entries = list(os.scandir(folder))
        except (OSError, RuntimeError):
            continue
        if not projects and folder != top and any(entry.name == ".git" for entry in entries):
            continue
        for entry in entries:
            if secret(entry.name):
                continue
            path, to = folder / entry.name, None
            try:
                if entry.is_symlink():
                    to = Path(entry.path).resolve()
                if (to or entry.name == PROFILES) and forbidden(to or path):
                    continue
                about, inside = entry.stat(), entry.is_dir()
            except (OSError, RuntimeError):
                continue                       # a link to nowhere, or round and round
            if inside and entry.name not in HEAVY:
                waiting.append(to or path)
            if inside or entry.is_file():
                yield Found(path, inside, about.st_size, about.st_mtime, to=to)


def indexed(word: str) -> set[str]:
    """The files that GNOME's index says that have a word inside; none if there is no index. The word goes by the
    program's input, not in its line, and is only letters and numbers."""
    try:
        out = subprocess.run(("tinysparql", "query", "-b", "org.freedesktop.Tracker3.Miner.Files", "-f", "/dev/stdin"), input=QUERY.format(word),
                             capture_output=True, text=True, errors="replace", check=False, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {path for line in out.splitlines() if line.strip().startswith("file://")
            and (path := Gio.File.new_for_uri(line.strip()).get_path())}


def wanted(words: str) -> list[str]:
    """The words that count."""
    all_of_them = list(dict.fromkeys(re.findall(r"\w+", bare(words))))
    return ([word for word in all_of_them if len(word) > 2] or all_of_them)[:8]


def short(word: str) -> str:
    """"facturas" is also in "factura.pdf": the index does it by itself."""
    return word[:-1] if len(word) > 4 and word.endswith("s") else word


def day(text: str, after: int = 0) -> float | None:
    """A day as a moment, its start; or None with no day."""
    if not text:
        return None
    try:
        return (datetime.fromisoformat(text[:10]) + timedelta(days=after)).timestamp()
    except (ValueError, OverflowError) as error:
        raise Refused("The days are written as 2026-10-31.") from error


def named(top: Path, one: Found, words: list[str], inside: dict[str, set[str]]) -> None:
    """The words that a file has in its name or its place, or, as the index says, inside."""
    name, place = bare(one.path.name), bare(str(one.path.relative_to(top)) if one.path.is_relative_to(top) else one.path.name)
    for word in words:
        if short(word) in place:
            one.words.add(word)
            one.named += short(word) in name
        elif str(one.path) in inside[word]:
            one.words.add(word)


def opened(those: list[Found], words: list[str], stopped: Callable[[], bool]) -> None:
    """The words that office documents say, which the index does not read: the newest first, while there is time."""
    end = time.monotonic() + INSIDE
    for one in sorted((one for one in those if one.path.suffix.lower() in documents.OFFICE and len(one.words) < len(words)), key=lambda one: -one.when):
        if stopped() or time.monotonic() > end:
            break
        with contextlib.suppress(Refused):
            text = bare(documents.office(one.path, 200_000, end - time.monotonic()).text)
            one.words.update(word for word in words if short(word) in text)


def best_of(those: list[Found], words: list[str]) -> list[Found]:
    """Those with the most words, when that is half of them at least. A folder only for its own name: what is in it is there by itself."""
    those = [one for one in those if one.named or one.words and not one.folder]
    most = max((len(one.words) for one in those), default=0)
    return [one for one in those if len(one.words) == most and most * 2 >= len(words)]


def search(top: Path, words: list[str], kind: str, since: float | None, until: float | None,
           stopped: Callable[[], bool] = lambda: False) -> tuple[list[Found], bool]:
    """The files that fit, the best first: with all the words, between the name and what is inside, or, if none has them all,
    with most of them. And whether there was time for everything."""
    inside = {word: set() if stopped() else indexed(word) for word in words}
    end = time.monotonic() + LOOKED
    found: dict[Path, Found] = {}
    for one in walk(top, bool(words), end):
        if stopped():
            break
        fits = is_kind(one.path.name, one.folder, kind) and (words or kind or not one.folder)
        if fits and (since is None or one.when >= since) and (until is None or one.when < until) and one.path not in found:
            found[one.path] = one
            named(top, one, words, inside)
    whole, those = time.monotonic() < end, list(found.values())
    if words:
        opened(those, words, stopped)
        those = best_of(those, words)
    return sorted(those, key=lambda one: (-one.named, -one.when)), whole


def weight(size: int) -> str:
    """A size in words."""
    return GLib.format_size(size)


def clean(name: str) -> str:
    """A name in one line, with a mark for each sign of it that is not seen, or that turns it round."""
    return unseen.without(re.sub(r"[\t\n\r\u2028\u2029]", "�", name.encode(errors="replace").decode()), "�")


def files_find(desk: "Desk", words: str = "", kind: str = "", folder: str = "", since: str = "", until: str = "") -> Plan:
    """The person's files, by their name, what they say, their kind and their day."""
    top = reach(desk, own_folder(folder) or folder) if folder.strip() else Path.home().resolve()
    if not top.is_dir():
        raise Refused("That is a file and not a folder.")
    first, last, asked = day(since), day(until, 1), wanted(words)

    def run(_choice: str) -> Done:
        """Looks, and gives each one a short name, by folders."""
        found, whole = search(top, asked, kind, first, last, desk.mine.cancelled.is_set)
        part = "" if whole else "\n(There was no time to look at every folder: with a folder, all of it is looked at.)"
        if not found:
            return Done("There is none." + part, private=True)
        places = defaultdict(list)
        for one in found[:LISTED]:
            name = desk.names.of("f", str(one.path), one.path)
            places[one.path.parent].append(f"{name} · {clean(one.path.name)} · " + (
                f"shortcut to {clean(str(one.to))}" if one.to else "folder" if one.folder else
                f"{weight(one.size)} · {datetime.fromtimestamp(one.when):%Y-%m-%d %H:%M}"))
        lines = "\n".join(f"In {clean(str(place))}:\n" + "\n".join(some) for place, some in places.items())
        more = f"\n({len(found) - LISTED} more are not in the list.)" if len(found) > LISTED else ""
        some = f"\n(None has all the words; these have {len(found[0].words)} of the {len(asked)}.)" if asked and len(found[0].words) < len(asked) else ""
        return Done(f"{len(found)} found.\n{from_outside('files', lines)}{some}{more}{part}", private=True, outside=True)
    return Plan(run)


# --- Reading -------------------------------------------------------------------------------------------
def file_read(desk: "Desk", path: str) -> Plan:
    """What one file says."""
    real = reach(desk, path)
    if real.is_dir():
        raise Refused("That is a folder: look at what is in it with files_find and its folder.")
    if not real.is_file():
        raise Refused(NOWHERE)

    def run(_choice: str) -> Done:
        """Its text, or its picture."""
        inside = documents.content(real)
        text = inside.text or ("(What it has is in the picture.)" if inside.pictures else "(It is empty.)")
        more = "\n(There is more, which was not read.)" if inside.more else ""
        return Done(from_outside("file", f"{clean(real.name)}\n\n{text}") + more, private=True, outside=True, pictures=inside.pictures)
    return Plan(run)


WORDS = {"type": "string"}
TOOLS = (
    Tool("files_find", "Find the person's files: by words of their name or of what they say inside (a few, the ones that would be "
         "written there, in the language of the file), by kind, by folder (downloads, documents… or a whole path) and by day "
         "(since, until: 2026-10-31). With no words, the newest first. Each file comes with an id.",
         takes(words=WORDS, kind={"type": "string", "enum": list(KINDS)}, folder=WORDS, since=WORDS, until=WORDS), LOOK, files_find),
    Tool("file_read", "Read a file of the person's, by its id in files_find or its whole path: text, PDF, Word, Excel, LibreOffice, "
         "or see a picture. When you answer, say which file it was.", takes(("path",), path=WORDS), LOOK, file_read),
)
