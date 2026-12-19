"""Files: read anything, write system files (sudo only when needed) and user files, only on change.

Every path given here is the real absolute path; `root` maps it (tests use a temporary root).
"""

import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from kinobu import APP_ID
from kinobu.errors import E_FILE, KinobuError
from kinobu.system.ledger import Ledger, merge
from kinobu.system.proc import Proc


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
        """The real location of an absolute path (under the root in tests; the run's temp folder is real)."""
        path = Path(path)
        if self.root == Path("/") or (self.tmp is not None and path.is_relative_to(self.tmp)):
            return path
        return self.root / path.relative_to("/")

    def temp_dir(self) -> Path:
        """The run's own temporary folder (created on first use, removed by the runner)."""
        if self.tmp is None:
            self.tmp = Path(tempfile.mkdtemp(prefix=f"{APP_ID}-"))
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
        """A text file's content, `default` when it cannot be read."""
        try:
            return self.p(path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return default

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
        """Around a command that makes a file or a folder by itself: it is written down when it ends well."""
        before = self._before(path)
        yield
        self._note(kind, path, before, user)

    def _forget(self, path: str | Path) -> None:
        """A path Kinobu removed leaves the list."""
        for kind in ("file", "tree", "link"):
            item = self.ledger.find(kind, str(path))
            if item is not None:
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

    def _sys(self, target: str | Path, argv: list[str]) -> None:
        """Run a command on system files with sudo (only used when the target is not writable)."""
        self.proc.run(argv, root=True, live=False)

    def put(self, path: str | Path, data: str | bytes, mode: int = 0o644) -> bool:
        """Write a system file when its content differs; True when it changed."""
        if not self.system_writes:
            return False
        raw = data.encode() if isinstance(data, str) else data
        real = self.p(path)
        if self.read_bytes(path) == raw and self._mode(real) == mode:
            return False
        before = self._before(path)
        if self.writable(path):
            real.parent.mkdir(parents=True, exist_ok=True)
            tmp = real.with_name(f".{real.name}.{APP_ID}-new")
            tmp.write_bytes(raw)
            os.chmod(tmp, mode)
            os.replace(tmp, real)
        else:
            tmp = self.temp_file(f"put-{os.getpid()}-{real.name}")
            tmp.write_bytes(raw)
            self._sys(path, ["install", "-D", "-m", f"{mode:o}", str(tmp), str(real)])
            tmp.unlink(missing_ok=True)
        self._note("file", path, before, user=False, sha256=hashlib.sha256(raw).hexdigest())
        return True

    def put_lasting(self, path: str | Path, data: str | bytes, mode: int, *, user: bool) -> None:
        """Write a file that a power cut cannot leave empty: it is on the disk before it takes its name, so there is
        always the old one or the new one."""
        new = f"{path}.new"
        (self.put_user if user else self.put)(new, data, mode=mode)
        self._flush(self.p(new))
        if user or self.writable(path):
            os.replace(self.p(new), self.p(path))
        else:
            self._sys(path, ["mv", "-f", str(self.p(new)), str(self.p(path))])
        self._flush(self.p(path).parent)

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
            self._sys(path, ["mkdir", "-p", str(self.p(path))])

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

    def install_tree(self, source: Path, path: str | Path) -> None:
        """Copy a folder into place whole: next to it first, then swapped in (readable by everyone) once the disk has
        it, or a power cut would leave its files empty. In a system folder the copy is root's: the source is often the
        user's own, and root runs some of it."""
        if not self.system_writes:
            return
        before = self._before(path)
        real = self.p(path)
        new = real.with_name(real.name + ".new")
        if self.writable(Path(path).parent):
            shutil.rmtree(new, ignore_errors=True)
            shutil.copytree(source, new, symlinks=True)
            for folder, _dirs, files in os.walk(new):
                os.chmod(folder, 0o755)
                for name in files:
                    file = Path(folder) / name
                    if not file.is_symlink():
                        os.chmod(file, 0o755 if os.access(file, os.X_OK) else 0o644)
            self.proc.run(["sync"], check=False, live=False)
            if real.is_symlink() or real.is_file():
                real.unlink()
            elif real.exists():
                old = real.with_name(real.name + ".old")
                shutil.rmtree(old, ignore_errors=True)
                os.replace(real, old)
                shutil.rmtree(old, ignore_errors=True)
            os.replace(new, real)
        else:
            self._sys(path, ["rm", "-rf", str(new)])
            self._sys(path, ["mkdir", "-p", str(real.parent)])
            self._sys(path, ["cp", "-dR", "--preserve=mode,timestamps", str(source), str(new)])
            self._sys(path, ["chmod", "-R", "u=rwX,go=rX", str(new)])
            self.proc.run(["sync"], check=False, live=False)
            self._sys(path, ["rm", "-rf", str(real)])
            self._sys(path, ["mv", str(new), str(real)])
        self._note("tree", path, before, user=False)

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
        raw = data.encode() if isinstance(data, str) else data
        self._note("file", path, before, user=True, sha256=hashlib.sha256(raw).hexdigest())
        return True

    def _write_user(self, path: str | Path, data: str | bytes, mode: int | None = None) -> bool:
        """put_user without writing it down (a file that is the user's, only changed)."""
        raw = data.encode() if isinstance(data, str) else data
        real = self.p(path)
        if self.read_bytes(path) == raw and (mode is None or self._mode(real) == mode):
            return False
        real.parent.mkdir(parents=True, exist_ok=True)
        tmp = real.with_name(f".{real.name}.{APP_ID}-new")
        tmp.write_bytes(raw)
        if mode is not None:
            os.chmod(tmp, mode)
        elif real.exists():
            os.chmod(tmp, self._mode(real) or 0o644)
        os.replace(tmp, real)
        return True

    def remove_user(self, path: str | Path) -> bool:
        """Remove a user file, link or folder; True when something was there."""
        real = self.p(path)
        self._forget(path)
        if real.is_dir() and not real.is_symlink():
            shutil.rmtree(real)
            return True
        if real.exists() or real.is_symlink():
            real.unlink()
            return True
        return False

    def link_user(self, target: str, path: str | Path) -> bool:
        """Point a user link at target; True when it changed."""
        real = self.p(path)
        if self.read_link(path) == target:
            return False
        before = self._before(path)
        real.parent.mkdir(parents=True, exist_ok=True)
        if real.is_symlink() or real.is_file():
            real.unlink()
        os.symlink(target, real)
        self._note("link", path, before, user=True, target=target)
        return True

    def block(self, path: str | Path, begin: str, end: str, content: str) -> bool:
        """Add or replace a marked block at the end of a user file; a backup is kept on change."""
        old = self.read_text(path)
        text = self.with_block(path, begin, end, content)
        if text == old:
            return False
        before = self._before(path)
        if old:
            self._write_user(f"{path}.{APP_ID}.bak", old)
        self._write_user(path, text)
        if before is not None:
            self.ledger.record("block", str(path), user=True, begin=begin, end=end, created=not before["there"],
                               made=before["made"])
        return True

    def with_block(self, path: str | Path, begin: str, end: str, content: str) -> str:
        """The text a user file would have with the marked block (nothing is written): replaced where it
        is, so lines the user added after it stay after it; added at the end when it is not there."""
        old = self.read_text(path)
        block = [begin, *content.split("\n"), end]
        kept, skip, placed = [], False, False
        for line in old.splitlines():
            if line == begin:
                skip = True
                if not placed:
                    kept += block
                    placed = True
            if not skip:
                kept.append(line)
            if line == end:
                skip = False
        if not placed:
            kept += block
        return "\n".join(kept) + "\n"

    def without_block(self, path: str | Path, begin: str, end: str, instead: str = "") -> str:
        """The text a user file would have without the marked block (nothing is written), or with these lines
        in its place; everything else as it is."""
        out, skip = [], False
        for line in self.read_text(path).splitlines(keepends=True):
            if line.rstrip("\n") == begin:
                skip = True
                out += [instead + "\n"] if instead else []
                instead = ""
            if not skip:
                out.append(line)
            if line.rstrip("\n") == end:
                skip = False
        return "".join(out)

    def prune_made(self, path: str | Path, made: str) -> None:
        """Remove the folders above a path that were made for it, up to `made`, while they are empty."""
        folder = Path(path).parent
        while made and folder.is_relative_to(made) and self.is_dir(folder) and not self.listdir(folder):
            if self.writable(folder.parent):
                self.p(folder).rmdir()
            else:
                self._sys(folder, ["rmdir", str(self.p(folder))])
            folder = folder.parent

    def edit_json(self, path: str | Path, change: Callable[[dict], dict], record: bool = True) -> bool | None:
        """Apply change() to a user JSON file (created when missing); a backup is kept on change. The keys it
        changed are written down, but with record=False (a file that belongs to a program).

        Returns True when it changed, False when it was already so, None when the file is not plain
        JSON (comments) and was left alone.
        """
        old_text = self.read_text(path)
        if old_text.strip():
            try:
                data = json.loads(old_text)
            except json.JSONDecodeError:
                return None
            if not isinstance(data, dict):
                return None
        else:
            data = {}
        old = json.dumps(data, sort_keys=True)
        new = change(json.loads(old))
        if json.dumps(new, sort_keys=True) == old and old_text.strip():
            return False
        before = self._before(path) if record else None
        if old_text.strip():
            self._write_user(f"{path}.{APP_ID}.bak", old_text)
        self._write_user(path, json.dumps(new, indent=2, ensure_ascii=False) + "\n")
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

    def require(self, path: str | Path, what: str) -> str:
        """A file's text, or an error naming what is missing."""
        text = self.read_text(path, default="\0")
        if text == "\0":
            raise KinobuError(E_FILE, f"{what} is missing ({path})", "get the whole Kinobu folder again")
        return text
