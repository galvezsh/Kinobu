"""Willow's changes to the person's files: move, rename, throw away (always to the trash) and a new note. The card shows exactly
what will be done; nothing is ever written over, and each thing can be put back while nobody has touched it since."""

import ctypes
import os
import re
import shutil
from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from gi.repository import Gio, GLib

from kinobu.willow.files import FOLDERS, PROFILES, clean, forbidden, own_folder, reach, reachable, secret
from kinobu.willow.settings import t
from kinobu.willow.tools import ASK, DO, Done, Plan, Refused, Tool, from_outside, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

TOGETHER = 500                                 # things of one order
LONGEST = 200                                  # bytes of a name; a disk takes 255
KEEP = Gio.FileCopyFlags.NOFOLLOW_SYMLINKS | Gio.FileCopyFlags.ALL_METADATA
SAME_DISK = KEEP | Gio.FileCopyFlags.NO_FALLBACK_FOR_MOVE
CHANGED = "it changed since"


class Not(Exception):
    """One thing that was not done, and why."""


class Both(Exception):
    """It is where it goes, whole, and part of it is still where it was too."""


@dataclass(frozen=True)
class Step:
    """One file or folder, and where it goes: None is the trash."""

    path: Path
    to: Path | None
    name: str                                  # the one it would have there, if nothing had it
    was: tuple


def is_folder(path: Path) -> bool:
    """A folder itself, and not a shortcut to one."""
    return path.is_dir() and not path.is_symlink()


def identity(path: Path) -> tuple:
    """What tells that it is the same one, untouched. A folder is itself whatever came into it, and a shortcut whatever it leads to."""
    about = path.lstat()
    same = about.st_dev, about.st_ino
    return same if is_folder(path) else (*same, about.st_size, about.st_mtime_ns)


def why(error: Exception) -> str:
    """The cause, in a few words."""
    if isinstance(error, PermissionError) or isinstance(error, GLib.Error) and error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.PERMISSION_DENIED):
        return "there is no permission"
    if isinstance(error, GLib.Error):
        return "the disk is full" if error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.NO_SPACE) else error.message
    return (error.strerror or str(error)) if isinstance(error, OSError) else str(error)


def split(name: str, folder: bool) -> tuple[str, str]:
    """A name and its ending (".tar.gz" is one)."""
    end = None if folder else re.search(r"(\.tar)?\.\w{1,10}$", name)
    return (name[:end.start()], end[0]) if end and end.start() else (name, "")


def free(to: Path, folder: bool, taken: Iterable[Path] = ()) -> Path:
    """The same place, or with " (2)", " (3)"… if something has that name."""
    name, end = split(to.name, folder)
    number, place = 1, to
    while os.path.lexists(place) or place in taken:
        number += 1
        place = to.with_name(f"{name} ({number}){end}")
    return place


# --- Moving one thing, the trash -------------------------------------------------------------------------
def moved(path: Path, to: Path) -> None:
    """Takes it there, to another disk too. Never over something. `Not` if it could not be, and then it is where it was."""
    try:
        Gio.File.new_for_path(str(path)).move(Gio.File.new_for_path(str(to)), SAME_DISK, None, None)
    except GLib.Error as error:
        if not error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.NOT_SUPPORTED):
            raise Not(why(error)) from error
        try:
            across(path, to)
        except OSError as failure:
            raise Not(why(failure)) from failure


def all_of(path: Path) -> dict[Path, tuple]:
    """It and all that there is in it, each folder before what it has, with what tells that nobody has touched it."""
    def fail(error: OSError) -> None:
        """A folder that cannot be looked at is not an empty one."""
        raise error
    found = {path: identity(path)}
    if is_folder(path):
        for top, folders, names in os.walk(path, onerror=fail):
            found.update({place: identity(place) for place in (Path(top, name) for name in (*folders, *names))})
    return found


def taken_away(was: dict[Path, tuple]) -> bool:
    """Deletes those things, and only as they were: what somebody saved since stays. False if some of it is still there."""
    whole = True
    for place, same in reversed(was.items()):
        try:
            if identity(place) != same:
                raise Not(CHANGED)
            if is_folder(place):
                place.rmdir()                  # it fails if something came into it
            else:
                place.unlink()
        except (OSError, Not):
            whole = False
    return whole


def written(place: Path) -> None:
    """Waits until that disk has all that it was given: a USB stick is pulled out as soon as it is heard that it is done."""
    number = os.open(place, os.O_RDONLY)
    try:
        if ctypes.CDLL(None, use_errno=True).syncfs(number):
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
    finally:
        os.close(number)


def across(path: Path, to: Path) -> None:
    """To another disk: whole there, and written, before it goes from here. Copying takes its time, and somebody may be working in it:
    then it is not moved."""
    was = all_of(path)
    if not all(os.access(place, os.W_OK | os.X_OK) for place in (path.parent, *filter(is_folder, was))):
        raise Not("there is no permission to take all of it away from where it is")          # so it is not even copied
    try:
        if is_folder(path):
            shutil.copytree(path, to, symlinks=True)
        else:
            Gio.File.new_for_path(str(path)).copy(Gio.File.new_for_path(str(to)), KEEP, None, None)
        written(to.parent)
        copy = all_of(to)
    except (OSError, shutil.Error, GLib.Error) as error:
        if isinstance(error, FileExistsError) or isinstance(error, GLib.Error) and error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.EXISTS):
            raise Not("something else has its name there now") from error        # it came meanwhile: it is somebody else's
        shutil.rmtree(to, ignore_errors=True) if is_folder(to) else to.unlink(missing_ok=True)
        raise Not("not all of it could be copied to the other disk") from error
    try:
        same = all_of(path) == was
    except OSError:
        same = False
    if not same:
        taken_away(copy)
        raise Not("something in it was saved while it was being copied, so it was left where it was: it can be moved when nobody is using it")
    if not taken_away(was):
        raise Both


def throw(path: Path) -> None:
    """To the trash of its disk."""
    Gio.File.new_for_path(str(path)).trash(None)


def trashes(path: Path) -> list[Path]:
    """Where its disk may have its trash (freedesktop.org's rules)."""
    top = path
    while not top.is_mount():
        top = top.parent
    number = os.getuid()
    return [Path(GLib.get_user_data_dir()) / "Trash", top / ".Trash" / str(number), top / f".Trash-{number}"]


def in_trash(path: Path, was: tuple) -> Path | None:
    """What was thrown away from there, in the trash: it is still the same one."""
    for trash in trashes(path):
        try:
            with os.scandir(trash / "files") as there:
                for entry in there:
                    if entry.inode() == was[1] and identity(Path(entry.path)) == was:
                        return Path(entry.path)
        except OSError:
            continue
    return None


def thrown(path: Path) -> Path | None:
    """Throws it away, and where it is now. `Not` if that disk has no trash: it is never deleted."""
    was = identity(path)
    above = path.parent
    try:
        throw(path)
    except GLib.Error as error:
        if error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.NOT_SUPPORTED):
            raise Not("that disk has no trash, and Willow deletes nothing for good") from error
        raise Not(why(error)) from error
    return in_trash(above, was)


def forget(place: Path) -> None:
    """The trash's own note of something that is no longer in it."""
    (place.parent.parent / "info" / f"{place.name}.trashinfo").unlink(missing_ok=True)


def renamed(desk: "Desk", old: Path, new: Path) -> None:
    """The short names that the model has go on being of the same files."""
    def moved(thing: object) -> tuple[str, Path] | None:
        """Where it is now."""
        if not isinstance(thing, Path) or not thing.is_relative_to(old):
            return None
        now = new / thing.relative_to(old)
        return str(now), now
    desk.names.move(moved)


# --- Doing and undoing ----------------------------------------------------------------------------------
def failures(failed: list[tuple[str, str]]) -> str:
    """What was not done, for the model."""
    return from_outside("files", "\n".join(f"{clean(name)}: {cause}" for name, cause in failed[:20])
                        + (f"\nand {len(failed) - 20} more" if len(failed) > 20 else ""))


def unmake(folders: list[Path]) -> None:
    """The folders that were made go, the last one first, while nothing is in them."""
    with suppress(OSError):
        for folder in reversed(folders):
            folder.rmdir()


def back(desk: "Desk", done: list[tuple[Path, Path | None, tuple]], made: list[Path]) -> Callable[[], str]:
    """The undo: each one to its place, the last one first, if it is as Willow left it and its place is free."""
    def undo() -> str:
        """`Refused` if there is none that can go back."""
        failed, half = [], []
        for path, now, was in reversed(done):
            try:
                if now is None or not os.path.lexists(now):
                    raise Not("it is not where Willow left it")
                if identity(now) != was:
                    raise Not(CHANGED)
                if os.path.lexists(path):
                    raise Not("something else has its name there now")
                if not path.parent.is_dir():
                    raise Not("the folder where it was is gone")
                try:
                    moved(now, path)
                except Both:
                    half.append((path.name, "it is back, whole, and part of it could not be taken away from where Willow had left it"))
            except (Not, OSError) as error:
                failed.append((path.name, why(error)))
                continue
            if now.parent.name == "files" and now.parent.parent in trashes(path.parent):
                forget(now)
            renamed(desk, now, path)
        unmake(made)
        if len(failed) == len(done):
            raise Refused(f"Nothing was touched:\n{failures(failed)}", outside=True)
        return f"{len(done) - len(failed)} of {len(done)} are back in their place." + (f" Not these:\n{failures(failed)}" if failed else "") \
            + (f" These are in both places; tell the person:\n{failures(half)}" if half else "")
    return undo


def carried(step: Step, half: list[tuple[str, str]]) -> Path | None:
    """One of them, if it is still what the card said: its new place, or the one it has in the trash (None if that is not known).
    `half`: the ones that are in both places."""
    if step.path.parent.resolve(strict=True) != step.path.parent or identity(step.path) != step.was:
        raise Not(CHANGED)
    if step.to is None:
        return thrown(step.path)
    if not step.to.parent.is_dir() or step.to.parent.resolve() != step.to.parent or forbidden(step.to):
        raise Not("where it goes changed since")
    place = step.to if not os.path.lexists(step.to) else free(step.to.with_name(step.name), step.path.is_dir())
    try:
        moved(step.path, place)
    except Both:
        half.append((step.path.name, "it is whole in its new place, and part of it could not be taken away from the old one"))
    return place


def carry_out(desk: "Desk", steps: list[Step], new: Path | None) -> Done:
    """Does what the card said, and nothing else. One that cannot be does not stop the others. `new`: the folder to be made."""
    done: list[tuple[Path, Path | None, tuple]] = []
    made: list[Path] = []
    failed: list[tuple[str, str]] = []
    half: list[tuple[str, str]] = []
    try:
        if new:
            missing = [one for one in (new, *new.parents) if not one.exists()]
            for folder in reversed(missing):
                folder.mkdir()
                made.append(folder)
    except OSError as error:
        unmake(made)
        raise Refused(f"That folder could not be made: {why(error)}. Nothing was moved.") from error
    for step in steps:
        try:
            place = carried(step, half)
            done.append((step.path, place, identity(place) if place else ()))
        except (Not, OSError) as error:
            failed.append((step.path.name, "it is no longer there" if isinstance(error, FileNotFoundError) else why(error)))
            continue
        if place:
            renamed(desk, step.path, place)
    if not done:
        unmake(made)
        raise Refused(f"Nothing was done:\n{failures(failed)}", outside=True)
    where = "in the trash" if steps[0].to is None else "done"
    text = f"{len(done)} of {len(steps)} {where}." + (f" Not these, which are where they were; tell the person:\n{failures(failed)}" if failed else "")
    if half:
        text += f" These are in both places; tell the person:\n{failures(half)}"
    return Done(text, back(desk, done, made), outside=bool(failed or half))


# --- The tools ---------------------------------------------------------------------------------------------
def unread(folder: Path) -> int:
    """How many things inside are of those that Willow never reads."""
    number = 0
    for place, folders, names in os.walk(folder):
        read = [name for name in folders if not (secret(name) or name == PROFILES and forbidden(Path(place) / name))]
        number += sum(map(secret, names)) + len(folders) - len(read)
        folders[:] = read
    return number


def chosen(desk: "Desk", paths: list[str]) -> list[Path]:
    """The real files and folders, and shortcuts themselves, each one once, and not those inside a folder that goes whole."""
    if not paths or len(paths) > TOGETHER:
        raise Refused(f"From 1 to {TOGETHER} files or folders at a time. Nothing was done.")
    real = list(dict.fromkeys(reach(desk, path, itself=True) for path in paths))
    # Documents may be a shortcut to another disk: neither it nor where it leads
    theirs = Path.home(), *map(Path, filter(None, map(own_folder, FOLDERS)))
    own = {one for place in theirs for one in (place.resolve(), place.parent.resolve() / place.name)}
    for path in real:
        if any(one.is_relative_to(path) for one in own) or path.is_mount():
            raise Refused("The person's home and its own folders (Documents, Downloads…) are neither moved nor thrown away. Nothing was done.")
    return [path for path in real if not any(other in path.parents for other in real)]


def target(desk: "Desk", to: str) -> tuple[Path, bool]:
    """The folder where things go, and whether it has to be made."""
    to = to.strip()
    try:
        return reach(desk, own_folder(to) or to), False
    except Refused:
        place = Path(to).expanduser()
        if not place.is_absolute():
            raise Refused("Where they go is a folder: downloads, documents…, its id, or its whole path (a new one too). Nothing was done.") from None
    try:
        place = place.resolve()
    except (OSError, RuntimeError) as error:
        raise Refused("There is no such place. Nothing was done.") from error
    above = next(one for one in place.parents if one.exists())
    reachable(str(above))                      # `Refused` where nothing may be written
    if forbidden(place) or os.path.lexists(place):
        raise Refused("There is no such place. Nothing was done.")
    return place, True


def new_name(path: Path, to: str) -> Path:
    """Where it stays with another name, which keeps its ending."""
    name = to.strip()
    end = split(path.name, path.is_dir())[1]
    if end and not name.lower().endswith(end.lower()):
        name += end
    if not name or "/" in name or name in (".", "..") or clean(name) != name or len(name.encode()) > LONGEST:
        raise Refused("That is not a name: only the new name goes in to, with no folder. Nothing was done.")
    place = path.with_name(name)
    if forbidden(place):
        raise Refused("Nothing can have that name. Nothing was done.")
    if name == path.name:
        raise Refused("It is already called so. Nothing was done.")
    return place


def gathered(desk: "Desk", found: list[Path], to: str) -> tuple[Path, bool, dict[Path, Path]]:
    """Into a folder: which one, whether it is to be made, and the place of each one there."""
    folder, missing = target(desk, to)
    if not missing and not folder.is_dir():
        raise Refused("Where they go is not a folder. Nothing was done.")
    if any(folder == path or folder.is_relative_to(path) for path in found):
        raise Refused("A folder cannot go inside itself. Nothing was done.")
    places: dict[Path, Path] = {}
    for path in found:
        if path.parent != folder:
            places[path] = free(folder / path.name, path.is_dir(), places.values())
    if not places:
        raise Refused("They are already there. Nothing was done.")
    return folder, missing, places


def card_line(path: Path, place: Path | None) -> tuple[str, ...]:
    """One of them in the card: its name, and the new one if it changes, where it is, and what has to be known of it."""
    inside = unread(path) if is_folder(path) else 0
    return (clean(path.name) + (f" → {clean(place.name)}" if place and place.name != path.name else ""), clean(str(path.parent)),
            t("files_shortcut") if path.is_symlink() else t("files_unread").format(count=inside) if inside else "")


def files_change(desk: "Desk", do: str, paths: list[str], to: str = "") -> Plan:
    """Looks at all of it before asking: what the card says is what is done."""
    found = chosen(desk, paths)
    new, named, key, where = None, None, do, ""
    lines: list[str | tuple[str, ...]] = []
    if do == "trash":
        places = dict.fromkeys(found)
    elif do == "rename":
        if len(found) > 1:
            raise Refused("One at a time is renamed. Nothing was done.")
        named = new_name(found[0], to)
        places = {found[0]: free(named, found[0].is_dir())}
        where = places[found[0]].name
    else:
        folder, missing, places = gathered(desk, found, to)
        new = folder if missing else None
        key, where = "move", folder.name or str(folder)
        # There may be two folders of that name, one of them shared
        lines.append(t("files_new_folder").format(name=clean(str(folder))) if new else f"→ {clean(str(folder))}")
    try:
        steps = [Step(path, place, named.name if named else path.name, identity(path)) for path, place in places.items()]
    except OSError as error:
        raise Refused(f"One of them cannot be looked at: {why(error)}. Nothing was done.") from error
    lines += [card_line(path, place) for path, place in places.items()]
    one = len(steps) == 1
    words = {"name": clean(steps[0].path.name)[:80], "count": len(steps), "to": clean(where)[:80]}
    return Plan(lambda _choice: carry_out(desk, steps, new), t(f"ask_{key}_one" if one else f"ask_{key}_many").format(**words), tuple(lines),
                what=t(f"what_{key}_one" if one else f"what_{key}_many").format(**words), can_undo=True)


def note_new(desk: "Desk", title: str, text: str) -> Plan:
    """A text file in Documents."""
    name = " ".join(clean(title).replace("�", " ").replace("/", "-").split()).lstrip(". ")
    while len(name.encode()) > LONGEST:
        name = name[:-1]
    name = name.removesuffix(".txt").strip()
    folder = Path(own_folder("documents") or Path.home()).resolve()
    if not name or not text.strip() or forbidden(folder / f"{name}.txt"):
        raise Refused("A note has a title, which is its name, and a text. Nothing was done.")

    def run(_choice: str) -> Done:
        """Never over another one."""
        try:
            folder.mkdir(exist_ok=True)
            place = free(folder / f"{name}.txt", False)
            with place.open("x", encoding="utf-8") as file:
                try:
                    file.write(text.rstrip() + "\n")
                    file.flush()
                    os.fsync(file.fileno())
                except OSError:                # the disk is full: half a note is none
                    place.unlink()
                    raise
        except OSError as error:
            raise Refused(f"The note could not be written: {why(error)}.") from error
        was = identity(place)

        def undo() -> str:
            """To the trash, if it is as it was written."""
            try:
                if identity(place) != was:
                    raise Refused("The note changed since it was written. Nothing was touched.")
                thrown(place)
            except (OSError, Not) as error:
                raise Refused(f"The note was not thrown away: {why(error)}.") from error
            return "The note is in the trash."
        return Done(f"It is written: {desk.names.of('f', str(place), place)} · {place}", undo)
    return Plan(run, t("what_note").format(title=name), (text,))


WORDS = {"type": "string"}
TOOLS = (
    Tool("files_change", "Move, rename or throw away (to the trash) files and folders of the person's, all those of one order in one call. "
         "paths: their ids in files_find, or whole paths; look for them first, and take only the ones that were asked for. to: for move, "
         "the folder (downloads, documents…, its id or its whole path; it is made if it is not there); for rename, the new name. "
         "A shortcut is changed itself, not what it leads to. The window shows the list and asks.",
         takes(("do", "paths"), do={"type": "string", "enum": ["move", "rename", "trash"]}, paths={"type": "array", "items": WORDS}, to=WORDS),
         ASK, files_change),
    Tool("note_new", "Write a note that the person dictates or asks for: a new text file in their Documents.",
         takes(("title", "text"), title=WORDS, text=WORDS), DO, note_new),
)
