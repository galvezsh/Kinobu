"""Files: read anything, write system files (sudo only when needed) and user files, only on change.

Every path given here is the real absolute path; `root` maps it (tests use a temporary root).
"""

import copy
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, nullcontext, suppress
from pathlib import Path

from kinobu import APP_ID
from kinobu.errors import E_CHECKSUM, E_FILE, KinobuError
from kinobu.system.ledger import Ledger, merge
from kinobu.system.proc import Proc

# How root writes a file that comes by its input. -D also when the folder is there: without it Ubuntu's install (uutils 0.10.0)
# does not know how to write over a file that is there already
INSTALL = ("install", "-D", "-m")

BIG_TMP, DAY = "/var/tmp", 86400


def as_text(raw: bytes) -> str:
    """Bytes as text that goes back the same (as_bytes): what is not UTF-8 in a file of the person's is kept, not lost."""
    return raw.decode("utf-8", "surrogateescape")


def as_bytes(data: str | bytes) -> bytes:
    """What is written."""
    return data.encode("utf-8", "surrogateescape") if isinstance(data, str) else data


def sha256_of(path: Path) -> str:
    """The SHA-256 of a file, in hex."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --- Kinobu's block in a file of the person's ---
def lines_of(text: str) -> list[str]:
    """The lines with their ends. Only a line feed ends one: a page break or a carriage return is part of the person's."""
    return re.findall(r"[^\n]*\n|[^\n]+", text)


def marked(lines: list[str], begin: str, end: str, content: Iterable[str] = ()) -> list[tuple[int, int]]:
    """Where the marked blocks are: (its first line, the line after its last one). A begin whose end somebody took out is not
    a block, because what comes after it may be the person's: with `content`, its line and all of ours, or its line alone when
    they are not the same any more (some of them would leave half a statement, and the shell reads no further)."""
    plain = [line.rstrip("\r\n") for line in lines]
    spans, ours = [], list(content)
    for at in (i for i, line in enumerate(plain) if line == begin):
        close = next((i for i in range(at + 1, len(plain)) if plain[i] in (begin, end)), len(plain))
        if close < len(plain) and plain[close] == end:
            spans.append((at, close + 1))
        elif ours:
            whole = plain[at + 1:at + 1 + len(ours)] == ours
            spans.append((at, at + 1 + (len(ours) if whole else 0)))
    return spans


def cut(lines: list[str], spans: list[tuple[int, int]], instead: str) -> str:
    """The text without those lines, with `instead` where the first ones were."""
    out, at = [], 0
    for first, after in spans:
        out += [*lines[at:first], instead]
        at, instead = after, ""
    return "".join([*out, *lines[at:]])


def json_changes(old: dict, new: dict, prefix: str = "") -> Iterator[tuple[str, object, object]]:
    """What differs between two JSON objects, going down through them: ("hooks.Stop", before, after), None
    for what is not there."""
    for key in [*old, *(k for k in new if k not in old)]:
        before, after, name = old.get(key), new.get(key), prefix + key
        sides = [side for side in (before, after) if side is not None]
        if sides and all(isinstance(side, dict) for side in sides):
            yield from json_changes(before or {}, after or {}, name + ".")
        elif before != after:
            yield name, before, after


def json_text(data: dict, old: str) -> str:
    """A JSON object as it is written, with the indentation the file had."""
    found = re.search(r'^([ \t]+)"', old, re.M)
    return json.dumps(data, indent=found[1] if found else 2, ensure_ascii=False) + "\n"


class Files:
    """File access for the blocks; system writes are no-ops when the run may not write the system."""

    def __init__(self, proc: Proc, root: Path = Path("/"), system_writes: bool = True) -> None:
        """The command runner (sudo), the root the paths live under, and whether system writes happen."""
        self.proc = proc
        self.root = root
        self.system_writes = system_writes
        self.tmp: Path | None = None
        self.ledger = Ledger(self)

    # --- paths ---
    def p(self, path: str | Path) -> Path:
        """The real location of an absolute path (under the root in tests; the run's temp folder is real, and so is one that was asked for before)."""
        path = Path(path)
        if self.root == Path("/") or path.is_relative_to(self.root) or (self.tmp is not None and path.is_relative_to(self.tmp)):
            return path
        return self.root / path.relative_to("/")

    def temp_dir(self) -> Path:
        """The folder for what is only for now (created on first use, removed after each step). On the disk: /tmp is memory, and
        an unpacked Java is a gigabyte of it."""
        if self.tmp is None:
            base = BIG_TMP if self.root == Path("/") and os.access(BIG_TMP, os.W_OK) else None
            for left in Path(base).glob(f"{APP_ID}-*") if base else ():            # a power cut left it there
                with suppress(OSError):
                    if left.lstat().st_uid == os.getuid() and time.time() - left.lstat().st_mtime > DAY:
                        shutil.rmtree(left)
            self.tmp = Path(tempfile.mkdtemp(prefix=f"{APP_ID}-", dir=base))
        return self.tmp

    def temp_file(self, name: str) -> Path:
        """A path inside the run's temporary folder (not created)."""
        return self.temp_dir() / name

    def cleanup(self) -> None:
        """Remove the temporary folder."""
        if self.tmp is not None:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.tmp = None

    # --- reading ---
    def exists(self, path: str | Path) -> bool:
        """True when the path exists (a broken link counts as existing)."""
        real = self.p(path)
        return real.exists() or real.is_symlink()

    def is_dir(self, path: str | Path) -> bool:
        """True for a folder."""
        return self.p(path).is_dir()

    def is_file(self, path: str | Path) -> bool:
        """True for a file."""
        return self.p(path).is_file()

    def size(self, path: str | Path) -> int:
        """How many bytes a file has, 0 when there is none."""
        real = self.p(path)
        return real.stat().st_size if real.is_file() else 0

    def stamp(self, path: str | Path) -> tuple[int, ...]:
        """What changes when somebody writes there; nothing when it cannot be seen."""
        try:
            seen = self.p(path).stat()
        except OSError:
            return ()
        return seen.st_ino, seen.st_size, seen.st_mtime_ns

    def is_link(self, path: str | Path) -> bool:
        """True for a symbolic link."""
        return self.p(path).is_symlink()

    def read_link(self, path: str | Path) -> str:
        """Where a link points, "" when it is not one."""
        try:
            return os.readlink(self.p(path))
        except OSError:
            return ""

    def read_text(self, path: str | Path, default: str = "") -> str:
        """A text file's content, `default` when it cannot be read (see as_text)."""
        raw = self.read_bytes(path)
        return default if raw is None else as_text(raw)

    def theirs(self, path: str | Path) -> str:
        """The text of a file of the person's that is about to be changed in place, "" without one. One that is there and
        cannot be read stops here: it would be written over as if it were empty."""
        if self.p(path).exists() and self.read_bytes(path) is None:
            raise KinobuError(E_FILE, f"{path} is there but it cannot be read, so it was left as it is",
                              f"look at whose it is: ls -ld {path}")
        return self.read_text(path)

    def read_object(self, path: str | Path) -> dict | None:
        """What a JSON file has ({} when it is missing or empty), None when it is not plain JSON (it has comments) or not an
        object: `edit_json` leaves that one alone."""
        try:
            data = json.loads(self.read_text(path).strip() or "{}")
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    def read_bytes(self, path: str | Path) -> bytes | None:
        """A file's bytes, None when it cannot be read."""
        try:
            return self.p(path).read_bytes()
        except OSError:
            return None

    def listdir(self, path: str | Path) -> list[str]:
        """Names in a folder, sorted; [] when it is missing."""
        try:
            return sorted(os.listdir(self.p(path)))
        except OSError:
            return []

    def glob(self, folder: str | Path, pattern: str) -> list[Path]:
        """Real-path matches of a pattern inside a folder, as absolute paths (unmapped)."""
        base = self.p(folder)
        return sorted(Path(folder) / m.relative_to(base) for m in base.glob(pattern))

    # --- the list of what Kinobu installs (ledger.py) ---
    def _before(self, path: str | Path) -> dict | None:
        """What was at a path before it is written: if it was there, and the topmost folder that is missing
        and will be made for it. None when the path is not written down."""
        if not self.ledger.keeps(path):
            return None
        made, folder = "", Path(path).parent
        while not self.exists(folder) and folder != folder.parent:
            made, folder = str(folder), folder.parent
        return {"there": self.exists(path), "made": made}

    def _note(self, kind: str, path: str | Path, before: dict | None, user: bool, **data) -> None:
        """Write down a path that was just written."""
        if before is not None:
            self.ledger.record(kind, str(path), user=user, **before, **data)

    @contextmanager
    def noted(self, kind: str, path: str | Path, user: bool) -> Iterator[None]:
        """Around a command that makes a file or a folder by itself: it is written down before it starts (Ledger.announced)."""
        before = self._before(path)
        with nullcontext() if before is None else self.ledger.announced(kind, [str(path)], user=user, arrived=self.exists, **before):
            yield

    @contextmanager
    def beside(self, path: str | Path) -> Iterator[Path]:
        """Around a command that makes a folder of the user's by itself: it makes it next to its place, and it only takes it when
        it is whole and on the disk, or one that was cut would be taken for good. It is written down then."""
        real = self.p(path)
        new = real.with_name(real.name + ".new")
        shutil.rmtree(new, ignore_errors=True)
        with self.noted("tree", path, user=True):
            yield new
            self.on_disk(new)
            os.replace(new, real)

    def _forget(self, path: str | Path) -> None:
        """A path Kinobu removed leaves the list; one that is being put back leaves it when all of it is done (`remove.put_back`)."""
        for kind in ("file", "tree", "link"):
            item = self.ledger.find(kind, str(path))
            if item is not None and not self.ledger.silent:
                self.ledger.drop(item)

    # --- system files ---
    def writable(self, path: str | Path) -> bool:
        """True when the nearest existing folder above the path accepts writes without sudo."""
        real = self.p(path)
        while not real.exists() and real != real.parent:
            real = real.parent
        if not real.is_dir():
            real = real.parent
        return os.access(real, os.W_OK)

    def _sys(self, target: str | Path, argv: list[str], **kwargs) -> None:
        """Run a command on system files with sudo (only used when the target is not writable)."""
        self.proc.run(argv, root=True, live=False, **kwargs)

    def put(self, path: str | Path, data: str | bytes, mode: int = 0o644) -> bool:
        """Write a system file when its content differs; True when it changed."""
        if not self.system_writes:
            return False
        raw, real = as_bytes(data), self.p(path)
        if self.read_bytes(path) == raw and self._mode(real) == mode:
            return False
        before = self._before(path)
        if self.writable(path):
            real.parent.mkdir(parents=True, exist_ok=True)
            tmp = real.with_name(f".{real.name}.{APP_ID}-new")
            tmp.write_bytes(raw)
            os.chmod(tmp, mode)
            os.replace(tmp, real)
        else:                               # by the input: a file of the person's could be changed before root reads it
            self._folders(real.parent)
            self._sys(path, [*INSTALL, f"{mode:o}", "/dev/stdin", str(real)], input=as_text(raw))
        self._note("file", path, before, user=False, sha256=hashlib.sha256(raw).hexdigest())
        return True

    def hand_over(self, source: Path, path: str | Path, sha256: str) -> None:
        """A copy of a file of the run's temporary folder as root's, and only if it is still the one that was checked: anything of
        the person's could change it there, and APT may wait an hour for another program before it reads it."""
        real = self.p(path)
        if self.writable(path):
            real.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, real)
        else:
            self._folders(real.parent)
            with open(source, "rb") as file:              # opened by us: root would follow a link to what only it can read
                self._sys(path, [*INSTALL, "644", "/dev/stdin", str(real)], stdin=file)
        if sha256_of(real) != sha256.lower():
            self.remove(path)
            raise KinobuError(E_CHECKSUM, f"{source.name} is not the one that was checked any more: it was not used")

    def put_lasting(self, path: str | Path, data: str | bytes, mode: int, *, user: bool) -> None:
        """Write a file that a power cut cannot leave empty: it is on the disk before it takes its name, so there is
        always the old one or the new one."""
        new = f"{path}.new"
        (self.put_user if user else self.put)(new, data, mode=mode)
        self._flush(self.p(new))
        self.set_aside(new, path, user=user)
        self._flush(self.p(path).parent)

    def set_aside(self, path: str | Path, new: str | Path, *, user: bool) -> None:
        """Give a file another name, whatever is in it."""
        if user or self.writable(path):
            os.replace(self.p(path), self.p(new))
        else:
            self._sys(path, ["mv", "-fT", str(self.p(path)), str(self.p(new))])

    def _flush(self, real: Path) -> None:
        """A file or a folder, on the disk now."""
        with suppress(OSError):                    # a disk that cannot be told so writes it when it can
            fd = os.open(real, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    def _mode(self, real: Path) -> int | None:
        """A file's permission bits, None when missing."""
        try:
            return real.stat().st_mode & 0o7777
        except OSError:
            return None

    def mkdir(self, path: str | Path) -> None:
        """Create a system folder (and its parents)."""
        if not self.system_writes or self.is_dir(path):
            return
        if self.writable(path):
            self.p(path).mkdir(parents=True, exist_ok=True)
        else:
            self._folders(self.p(path))

    def _folders(self, real: Path) -> None:
        """A system folder made by root, with the ones above that are missing, for everybody to read: a computer with a strict
        umask of its own would close them, also to the login screen."""
        missing = [str(folder) for folder in (real, *real.parents) if not os.path.exists(folder)]
        if missing:
            self._sys(real, ["mkdir", "-p", str(real)])
            self._sys(real, ["chmod", "755", *missing])

    def remove(self, path: str | Path) -> bool:
        """Remove a system file, link or folder; True when something was there."""
        if not self.system_writes or not self.exists(path):
            return False
        real = self.p(path)
        if self.writable(Path(path).parent):
            if real.is_dir() and not real.is_symlink():
                shutil.rmtree(real)
            else:
                real.unlink()
        else:
            self._sys(path, ["rm", "-rf", str(real)])
        self._forget(path)
        return True

    def on_disk(self, path: str | Path) -> None:
        """Wait until what was written at a path is on its disk, and on no other: a USB stick being copied to would be minutes."""
        self.proc.run(["sync", "-f", str(self.p(path))], check=False, live=False)

    def install_tree(self, source: Path, path: str | Path) -> None:
        """Copy a folder into place whole: next to it first, then swapped in (readable by everyone) once the disk has
        it, or a power cut would leave its files empty. The old one is only moved until then: deleting it takes longer than a
        name, and a cut there would leave none. In a system folder the copy is root's, that runs some of it; the source is often the
        user's own, and root does not read there: a link that waits for it would have it copy, or open to all, what only it can see."""
        if not self.system_writes:
            return
        real = self.p(path)
        new, old = real.with_name(real.name + ".new"), real.with_name(real.name + ".old")
        with self.noted("tree", path, user=False):
            if self.writable(Path(path).parent):
                self._copy_tree(source, real, new, old)
                return
            self._sys(path, ["rm", "-rf", str(new), str(old)])
            self._folders(new)
            try:
                self.proc.feed(["tar", "-C", str(source), "-cf", "-", "."],
                               ["tar", "-C", str(new), "-xf", "-", "--no-same-owner", "--no-same-permissions"], root=True)
            except KinobuError:
                with suppress(KinobuError):
                    self._sys(path, ["rm", "-rf", str(new)])
                raise
            self._sys(path, ["chmod", "-R", "u=rwX,go=rX", str(new)])
            self.on_disk(new)
            if self.exists(path):
                self._sys(path, ["mv", "-T", str(real), str(old)])
            self._sys(path, ["mv", "-T", str(new), str(real)])
            self._sys(path, ["rm", "-rf", str(old)])

    def unpack(self, archive: str | Path, sha256: str, path: str | Path) -> None:
        """What is inside an archive of programs, in a system folder and for everybody to read. Root does not read the archive, that is
        the person's: it is given it, and what it was given has to be what was checked."""
        real, root = self.p(path), not self.writable(path)
        if root:
            self._folders(real)
        else:
            real.mkdir(parents=True, exist_ok=True)
        with self.proc.ui.live(lambda: "unpacking…"):
            given = self.proc.pour(self.p(archive), ["tar", "-C", str(real), "--zstd", "-xf", "-", "--no-same-owner", "--no-same-permissions"], root=root)
        if given != sha256.lower():
            raise KinobuError(E_CHECKSUM, f"{Path(archive).name} is not the one that was checked any more: it was not used")
        self.proc.run(["chmod", "-R", "u=rwX,go=rX", str(real)], root=root, live=False)

    def _copy_tree(self, source: Path, real: Path, new: Path, old: Path) -> None:
        """install_tree where nobody's permission is needed (a PREFIX of the user's)."""
        shutil.rmtree(new, ignore_errors=True)
        shutil.copytree(source, new, symlinks=True)
        for folder, _dirs, files in os.walk(new):
            os.chmod(folder, 0o755)
            for name in files:
                file = Path(folder) / name
                if not file.is_symlink():
                    os.chmod(file, 0o755 if os.access(file, os.X_OK) else 0o644)
        self.on_disk(new)
        if real.is_symlink() or real.is_file():
            real.unlink()
        elif real.exists():
            shutil.rmtree(old, ignore_errors=True)
            os.replace(real, old)
        os.replace(new, real)
        shutil.rmtree(old, ignore_errors=True)

    def link(self, target: str, path: str | Path) -> bool:
        """Point a system link at target (swapped in whole); True when it changed."""
        if not self.system_writes or self.read_link(path) == target:
            return False
        before = self._before(path)
        real = self.p(path)
        new = real.with_name(real.name + ".new")
        if self.writable(Path(path).parent):
            real.parent.mkdir(parents=True, exist_ok=True)
            if new.is_symlink() or new.exists():
                new.unlink()
            os.symlink(target, new)
            os.replace(new, real)
        else:
            self._sys(path, ["ln", "-sfn", target, str(new)])
            self._sys(path, ["mv", "-T", str(new), str(real)])
        self._note("link", path, before, user=False, target=target)
        return True

    # --- user files ---
    def put_user(self, path: str | Path, data: str | bytes, mode: int | None = None) -> bool:
        """Write a file of the user's when its content differs; True when it changed."""
        before = self._before(path)
        if not self._write_user(path, data, mode):
            return False
        self._note("file", path, before, user=True, sha256=hashlib.sha256(as_bytes(data)).hexdigest())
        return True

    def change_theirs(self, path: str | Path, data: str | bytes) -> bool:
        """Write a file that is the person's with a part of it changed; True when it did. A link of theirs (who keeps their
        settings in a folder of their own) stays a link, and a power cut leaves the old one or the new one. Nothing is
        written down here."""
        return self._write_user(path, data, whole=False)

    def _write_user(self, path: str | Path, data: str | bytes, mode: int | None = None, whole: bool = True) -> bool:
        """put_user without writing it down. Its permissions are the ones it had, also while it is written."""
        raw, real = as_bytes(data), self.p(path)
        if self.read_bytes(path) == raw and (mode is None or self._mode(real) == mode):
            return False
        if not whole:
            real = self._followed(real)
        real.parent.mkdir(parents=True, exist_ok=True)
        tmp, mode = real.with_name(f".{real.name}.{APP_ID}-new"), self._mode(real) if mode is None else mode
        if mode is not None:
            tmp.unlink(missing_ok=True)
            tmp.touch(0o600)
        tmp.write_bytes(raw)
        if mode is not None:
            os.chmod(tmp, mode)
        if not whole:
            self._flush(tmp)
        os.replace(tmp, real)
        return True

    def _followed(self, real: Path) -> Path:
        """Where a link of the person's leads, when it is a file that they can write; else the path as it is."""
        target = real.resolve()
        good = real.is_symlink() and target.is_file() and target.is_relative_to(self.root.resolve()) \
            and os.access(target, os.W_OK) and os.access(target.parent, os.W_OK)
        return target if good else real

    def remove_user(self, path: str | Path) -> bool:
        """Remove a user file, link or folder; True when something was there."""
        real, there = self.p(path), self.exists(path)
        if real.is_dir() and not real.is_symlink():
            shutil.rmtree(real)
        elif there:
            real.unlink()
        self._forget(path)
        return there

    def link_user(self, target: str, path: str | Path) -> bool:
        """Point a user link at target; True when it changed."""
        real = self.p(path)
        if self.read_link(path) == target:
            return False
        if real.is_dir() and not real.is_symlink():
            raise KinobuError(E_FILE, f"There is a folder of yours in {path}, where a link of Kinobu's goes",
                              "give it another name and run it again")
        before = self._before(path)
        real.parent.mkdir(parents=True, exist_ok=True)
        if real.is_symlink() or real.is_file():
            real.unlink()
        os.symlink(target, real)
        self._note("link", path, before, user=True, target=target)
        return True

    def block(self, path: str | Path, begin: str, end: str, content: str) -> bool:
        """Add or replace a marked block in a file of the person's; a backup is kept on change."""
        old, text = self.theirs(path), self.with_block(path, begin, end, content)
        if text == old:
            return False
        before = self._before(path)
        self._keep_copy(path, old)
        self.change_theirs(path, text)
        if before is not None:
            self.ledger.record("block", str(path), user=True, begin=begin, end=end, created=not before["there"],
                               made=before["made"])
        return True

    def _keep_copy(self, path: str | Path, old: str) -> None:
        """A copy of a file of the person's before it is changed, for whoever could read it and nobody else."""
        if old:
            self._write_user(f"{path}.{APP_ID}.bak", old, self._mode(self.p(path)))

    def with_block(self, path: str | Path, begin: str, end: str, content: str) -> str:
        """The text a user file would have with the marked block (nothing is written): replaced where it
        is, so lines the user added after it stay after it; added at the end when it is not there."""
        lines, ours = lines_of(self.theirs(path)), content.split("\n")
        spans = marked(lines, begin, end, ours)
        if not spans:
            if lines and not lines[-1].endswith("\n"):
                lines[-1] += "\n"
            spans = [(len(lines), len(lines))]
        return cut(lines, spans, "".join(f"{line}\n" for line in (begin, *ours, end)))

    def without_block(self, path: str | Path, begin: str, end: str, instead: str = "") -> str:
        """The text a user file would have without the marked block (nothing is written), or with these lines
        in its place; everything else as it is."""
        lines = lines_of(self.theirs(path))
        return cut(lines, marked(lines, begin, end), f"{instead}\n" if instead else "")

    def open_block(self, path: str | Path, begin: str, end: str) -> bool:
        """True when a block has lost the mark of its end: nobody knows any more what is Kinobu's."""
        lines = lines_of(self.theirs(path))
        return sum(line.rstrip("\r\n") == begin for line in lines) > len(marked(lines, begin, end))

    def prune_made(self, path: str | Path, made: str, *, user: bool) -> None:
        """Remove the folders above a path that were made for it, up to `made`, while they are empty; for something of the
        person's, only the ones that they could remove themselves."""
        for folder in self.made_for(path, made):
            if self.listdir(folder) or user and not self.writable(folder.parent):
                return
            if self.writable(folder.parent):
                self.p(folder).rmdir()
            else:
                self._sys(folder, ["rmdir", str(self.p(folder))])

    def made_for(self, path: str | Path, made: str) -> list[Path]:
        """The folders that were made for a path, up to `made`, and are still there, the nearest one first."""
        return [f for f in Path(path).parents if made and f.is_relative_to(made) and self.is_dir(f) and not self.is_link(f)]

    def edit_json(self, path: str | Path, change: Callable[[dict], dict], record: bool = True) -> bool | None:
        """Apply change() to a user JSON file (created when missing); a backup is kept on change. The keys it
        changed are written down, but with record=False (a file that belongs to a program).

        Returns True when it changed, False when it was already so, None when the file is not plain
        JSON (comments) and was left alone.
        """
        old_text = self.theirs(path)
        if old_text.strip():
            try:
                data = json.loads(old_text)
            except json.JSONDecodeError:
                return None
            if not isinstance(data, dict):
                return None
        else:
            data = {}
        new = change(copy.deepcopy(data))
        if json.dumps(new, sort_keys=True) == json.dumps(data, sort_keys=True) and old_text.strip():
            return False
        before = self._before(path) if record else None
        self._keep_copy(path, old_text.strip() and old_text)
        self.change_theirs(path, json_text(new, old_text))
        if before is not None:
            self._note_json(path, before, data, new)
        return True

    def _note_json(self, path: str | Path, before: dict, old: dict, new: dict) -> None:
        """Write down the keys of a JSON file that changed: what they were and are, or, in the lists shared
        with the user (the hooks), what Kinobu added and took out."""
        item = self.ledger.record("json", str(path), user=True, created=not before["there"], made=before["made"])
        if item is None:
            return
        keys = item.data.setdefault("keys", {})
        for name, was, now in json_changes(old, new):
            if name.startswith("hooks.") and isinstance(was or [], list) and isinstance(now or [], list):
                merge(keys.setdefault(name, {}), was or [], now or [])
            else:
                keys.setdefault(name, {"was": was})["now"] = now

