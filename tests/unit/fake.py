"""FakeSystem: the machine for the unit tests. Files live under a temp root; no command really runs."""

import io
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kinobu.check import Hardware  # noqa: E402
from kinobu.engine.step import INSTALL, Ctx  # noqa: E402
from kinobu.errors import E_CHECKSUM, E_COMMAND, E_DOWNLOAD, KinobuError  # noqa: E402
from kinobu.paths import Paths  # noqa: E402
from kinobu.system import System  # noqa: E402
from kinobu.system.apt import Apt  # noqa: E402
from kinobu.system.dconf import Dconf  # noqa: E402
from kinobu.system.files import Files, sha256_of  # noqa: E402
from kinobu.system.net import Release  # noqa: E402
from kinobu.system.proc import Proc, Result  # noqa: E402
from kinobu.ui.term import Ui  # noqa: E402

HOME = "/home/tester"


class FakeProc(Proc):
    """Records every command; answers from rules (argv prefix → code, output, side effect)."""

    def __init__(self, ui: Ui) -> None:
        """No rules, no calls yet."""
        super().__init__(ui)
        self.calls: list[tuple[list[str], bool]] = []
        self.inputs: list[str] = []
        self.rules: list[tuple[tuple[str, ...], int, str, object]] = []
        self.commands: set[str] = set()
        self.in_path: Callable[[str], bool] = lambda name: False        # the ones that are there when their file is
        self.spawned: list[list[str]] = []
        self.sudo = False
        self.handler = None      # optional: argv → (code, out) or None (tests/unit/world.py)

    def on(self, *prefix: str, code: int = 0, out: str = "", effect=None) -> None:
        """Answer commands starting with prefix (the longest matching prefix wins; the same one again, another answer)."""
        self.rules = [*(rule for rule in self.rules if rule[0] != prefix), (prefix, code, out, effect)]

    def run(self, argv, *, root=False, live=True, check=True, capture=False, input=None, env=None,
            cwd=None, timeout=None, stdin=None) -> Result:
        """Record argv and answer it; unknown commands succeed silently."""
        argv = list(argv)
        self.calls.append((argv, root))
        self.inputs += [] if input is None else [input]
        best = None
        for rule in self.rules:
            prefix = rule[0]
            if tuple(argv[: len(prefix)]) == prefix and (best is None or len(prefix) > len(best[0])):
                best = rule
        code, out = 0, ""
        answer = self.handler(argv) if self.handler else None
        if answer is not None:
            code, out = answer
        elif best is not None:
            _, code, out, effect = best
            if effect is not None:
                effect(argv)
        if check and code != 0:
            raise KinobuError(E_COMMAND, f"{argv[0]} failed (exit code {code})")
        return Result(code, out if capture else "")

    def which(self, name: str):
        """Commands the test declared installed, or whose file is there."""
        return f"/usr/bin/{name}" if name in self.commands or self.in_path(name) else None

    def feed(self, source, argv, *, root=False) -> None:
        """Record both."""
        self.calls.append((list(source), False))
        self.run(argv, root=root)

    def pour(self, source, argv, *, root=False) -> str:
        """Record it, with a file that nobody changes meanwhile."""
        self.run(argv, root=root)
        return sha256_of(Path(source))

    def spawn(self, argv, env=None) -> None:
        """Record a background start."""
        self.spawned.append(list(argv))

    def sudo_start(self) -> None:
        """Pretend the password was given."""
        self.sudo = True

    def ran(self, *prefix: str) -> list[list[str]]:
        """The recorded commands that start with prefix."""
        return [argv for argv, _ in self.calls if tuple(argv[: len(prefix)]) == prefix]


class FakeNet:
    """Downloads write fixture bytes; chosen URLs fail or mismatch."""

    def __init__(self, files: Files) -> None:
        """No fixtures yet."""
        self.files = files
        self.data: dict[str, bytes] = {}
        self.json: dict[str, object] = {}
        self.text: dict[str, str] = {}
        self.fail: set[str] = set()
        self.bad: set[str] = set()
        self.gone: set[str] = set()
        self.got: list[str] = []

    def download(self, url, dest, sha256=None, resume=False) -> str:
        """Write the fixture to dest (or fail as the test asked)."""
        self.got.append(url)
        if url in self.fail:
            raise KinobuError(E_DOWNLOAD, f"{url} could not be downloaded")
        if url in self.bad:
            raise KinobuError(E_CHECKSUM, f"{url} did not match its checksum")
        real = self.files.p(dest)
        real.parent.mkdir(parents=True, exist_ok=True)
        real.write_bytes(self.data.get(url, b"fixture"))
        return sha256_of(real)

    def get_json(self, url):
        """The JSON fixture of url, None when there is none."""
        self.got.append(url)
        return self.json.get(url)

    def latest(self, repository):
        """The release that the JSON fixture of its address says."""
        url = f"https://api.github.com/repos/{repository}/releases/latest"
        data = self.get_json(url)
        return Release(data) if isinstance(data, dict) and data.get("tag_name") else Release({}) if url in self.gone else None

    def get_text(self, url):
        """The text fixture of url, None when there is none."""
        self.got.append(url)
        return self.text.get(url)


class FakeApt(Apt):
    """Packages as sets: installed ones and the ones the repositories have."""

    def __init__(self, proc, files, net) -> None:
        """Nothing installed; everything available unless listed in missing_from_repos."""
        super().__init__(proc, files, net, sleep=lambda s: None)
        self.pkgs: dict[str, str] = {}
        self.missing_from_repos: set[str] = set()
        self.deb_names: dict[str, str] = {}      # a downloaded .deb's file stem → its package
        self.deb_versions: dict[str, str] = {}   # the version of a package built on the computer
        self.automatic: set[str] = set()         # what Ubuntu or a dependency brought
        self.needs: dict[str, set[str]] = {}     # a package → the ones that cannot stay without it
        self.left: dict[str, str] = {}           # taken out, with their settings still there
        self.unused: set[str] = set()            # what autoremove takes
        self.in_the_way: set[str] = set()        # what the updates would take out
        self.brings: dict[str, str] = {}         # a package → a file that its script makes, which no package owns
        self.foreign: set[str] = set()           # the other architectures that are allowed
        self.along: dict[str, set[str]] = {}     # a package → what APT puts with it by itself

    def lock_holder(self):
        """Nobody holds apt."""
        return None

    def get(self, *args: str, must: bool = True) -> bool:
        """Record apt-get; install marks packages installed, remove/purge drops them."""
        if not self.proc.run(["apt-get", *args], root=True, check=must).ok:
            return False
        if args[0] == "install":
            for pkg in (a for a in args[1:] if not a.startswith("--")):
                name = Path(pkg).stem.split("_")[0] if pkg.endswith(".deb") else pkg
                name = self.deb_names.get(name, name)
                self.pkgs[name] = self.deb_versions.get(name, "1.0")
                self.automatic |= self.along.get(name, set()) - set(self.pkgs)
                self.pkgs.update(dict.fromkeys(self.along.get(name, ()), "1.0"))
                if name in self.brings:
                    self.files.p(self.brings[name]).parent.mkdir(parents=True, exist_ok=True)
                    self.files.p(self.brings[name]).write_text("x")
        elif args[0] in ("remove", "purge"):
            for pkg in self.simulate(*args):
                self.pkgs.pop(pkg, None)
        elif args[0] == "autoremove":
            for pkg in self.simulate(*args):
                self.pkgs.pop(pkg, None)
        return True

    def simulate(self, *args: str) -> set[str]:
        """The packages named and, from `needs`, the ones that go with them; a group "a+b" needs both."""
        if args[0] == "full-upgrade":
            return self.in_the_way & set(self.pkgs)
        if args[0] == "autoremove":
            return self.unused & set(self.pkgs)
        out = set(args[1:])
        while more := {p for key, ps in self.needs.items() if set(key.split("+")) <= out for p in ps} - out:
            out |= more
        return out & set(self.pkgs)

    def states(self, package: str) -> set[str]:
        """From the set, where what is of this computer's own has no more than its name."""
        return {"installed"} if package.removesuffix(":amd64") in self.pkgs else set()

    def all_there(self) -> set[str]:
        """The set."""
        return set(self.pkgs)

    def architectures(self) -> set[str]:
        """The set."""
        return set(self.foreign)

    def dpkg_architecture(self, action: str, arch: str) -> None:
        """Written in the set. dpkg takes none out while there is a package of it."""
        if action == "remove" and self.there_for(arch):
            raise KinobuError(E_COMMAND, f"dpkg: {arch} is in use")
        super().dpkg_architecture(action, arch)
        (self.foreign.add if action == "add" else self.foreign.discard)(arch)

    def manual(self) -> set[str]:
        """What nobody marked as automatic."""
        return set(self.pkgs) - self.automatic

    def version(self, package: str) -> str:
        """From the set."""
        return self.pkgs.get(package, "")

    def left_version(self, package: str) -> str:
        """What the test says."""
        return self.left.get(package, "")

    def candidate(self, package: str) -> bool:
        """Everything but missing_from_repos."""
        return package not in self.missing_from_repos

    def version_ge(self, a: str, b: str) -> bool:
        """Dotted numbers compared."""
        def parts(v):
            return [int(x) for x in "".join(c if c.isdigit() or c == "." else "." for c in v).split(".") if x]
        return parts(a) >= parts(b)

    def keys(self, key_file: Path) -> dict[str, bool]:
        """The fixture key's 'fingerprint' is its content, also once it is as APT wants it; one that has ended says so."""
        name, _, ended = key_file.read_text().strip().removeprefix("dearmored:").partition(" ")
        return {name: not ended}


class FakeDconf(Dconf):
    """The dconf database as a dict of key → value text."""

    def __init__(self, proc, ledger) -> None:
        """Empty database."""
        super().__init__(proc, ledger)
        self.db: dict[str, str] = {}

    def _read(self, key: str) -> str:
        """The value, "" when unset."""
        return self.db.get(key, "")

    def _change(self, changes: dict[str, str | None]) -> None:
        """Each into the dict: there is no bus."""
        for path, value in changes.items():
            self._unset(path) if value is None else self._set(path, value)

    def _set(self, key: str, value: str) -> None:
        """Into the dict, unless the real one would not know what it is."""
        if value in ("", "[]"):
            raise KinobuError(E_COMMAND, "dconf failed (exit code 2)", "unable to infer type")
        self.db[key] = value

    def _unset(self, path: str) -> None:
        """Remove a key or a folder."""
        for key in [k for k in self.db if k == path or (path.endswith("/") and k.startswith(path))]:
            del self.db[key]

    def dump(self, folder: str, must: bool = False) -> str:
        """Keyfile text of a folder."""
        groups: dict[str, list[str]] = {}
        for key, value in sorted(self.db.items()):
            if not key.startswith(folder):
                continue
            rest = key[len(folder):]
            group, _, name = rest.rpartition("/")
            groups.setdefault(group or "/", []).append(f"{name}={value}")
        return "\n".join(f"[{g}]\n" + "\n".join(lines) + "\n" for g, lines in groups.items())

    def available(self) -> bool:
        """Always a bus in tests."""
        return True


class FakeSystem(System):
    """System parts wired to fakes, files under a temporary root."""

    def __init__(self, root: Path, system_writes: bool = True) -> None:
        """Build the fakes (the ui writes into a buffer)."""
        self.ui = Ui(out=io.StringIO(), tty=False)
        self.proc = FakeProc(self.ui)
        self.files = Files(self.proc, root, system_writes)
        self.ledger = self.files.ledger
        self.home = Path(HOME)
        self.camera = ""
        self.net = FakeNet(self.files)
        self.apt = FakeApt(self.proc, self.files, self.net)
        self.dconf = FakeDconf(self.proc, self.ledger)

    def infrared(self) -> str:
        """The camera the test says."""
        return self.camera

    def howdys_camera(self) -> str:
        """The one in Howdy's settings, when it is that one."""
        said = f"device_path = {self.camera}\n" in self.files.read_text("/etc/howdy/config.ini")
        return self.camera if self.camera and said and self.files.exists(self.camera) else ""

    def output(self) -> str:
        """Everything printed so far."""
        return self.ui.out.getvalue()


class Machine:
    """A temp root with a home folder and a FakeSystem; call close() (or use addCleanup)."""

    def __init__(self, system_writes: bool = True, mode: str = INSTALL) -> None:
        """Create the root, the paths and the context."""
        self.root = Path(tempfile.mkdtemp(prefix="kinobu-test-"))
        self.sys = FakeSystem(self.root, system_writes)
        self.paths = Paths(Path("/usr/local"), Path(HOME))
        (self.root / HOME.lstrip("/")).mkdir(parents=True)
        self.ctx = Ctx(paths=self.paths, sys=self.sys, ui=self.sys.ui, mode=mode, hw=Hardware())

    def real(self, path: str | Path) -> Path:
        """Where an absolute path lives in this machine."""
        return self.sys.files.p(path)

    def write(self, path: str, text: str) -> None:
        """Put a file on the machine (fixtures)."""
        real = self.real(path)
        real.parent.mkdir(parents=True, exist_ok=True)
        real.write_text(text)

    def close(self) -> None:
        """Remove the temp root."""
        self.sys.files.cleanup()
        shutil.rmtree(self.root, ignore_errors=True)
