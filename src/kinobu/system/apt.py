"""APT: waits for other installers, installs what is missing, checks signing keys' fingerprints."""

import re
import time
from pathlib import Path

from kinobu import NAME, catalogue
from kinobu.errors import E_APT, E_KEY, KinobuError
from kinobu.system.files import Files
from kinobu.system.net import Net
from kinobu.system.proc import Proc

ARCHIVES = "/var/cache/apt/archives"
STATUS = ("/var/lib/dpkg/status", "/var/lib/dpkg/updates")       # where dpkg writes what there is, and what it is changing now
LOCKS = ("/var/lib/dpkg/lock-frontend", "/var/lib/dpkg/lock", "/var/lib/apt/lists/lock", f"{ARCHIVES}/lock")
WAIT_LIMIT = 3600
# What a desktop cannot lose: no removal of Kinobu's may take one of these
PROTECTED = ("ubuntu-desktop-minimal", "ubuntu-desktop", "ubuntu-minimal", "ubuntu-standard", "ubuntu-session", "gdm3",
             "gnome-shell", "gnome-session", "gnome-control-center", "nautilus", "network-manager", "snapd", "sudo",
             "systemd", "python3", "linux-generic")
# What dpkg says of a package that is not there: never, or only its settings are left
OUT = {"not-installed", "config-files"}
OF_HERE = ("amd64", "all")            # what a package of this computer is for: dpkg names the others with theirs ("libgl1:i386")
# What APT says of a source that has nothing for this Ubuntu, or that is not signed as it should: "E: … 'https://… name Release' …"
NO_SOURCE = re.compile(r"E: [^\n]*?https?://([^/\s'’»”]+)")
# A source whose key has ended or is not the one that signs it: only a warning for APT, and nothing of it is brought any more
OLD_KEY = re.compile(r"W: [^\n]*?https?://([^/\s'’»”]+)[^\n]*(?:KEYSIG|NO_PUBKEY|BADSIG|KEYEXPIRED)")
APT_GET = ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "-y", "-q", "-o", "DPkg::Lock::Timeout=600",
           "-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold"]


def sources_in(name: str, text: str) -> set[tuple[str, str]]:
    """What a file of APT's sources has on: (address, suite)."""
    if not name.endswith(".sources"):
        lines = re.findall(r"^\s*deb(?:-src)?\s+(?:\[[^\]\n]*\]\s+)?(\S+)\s+(\S+)", text, re.M)
        return {(address.rstrip("/"), suite) for address, suite in lines}
    found = set()
    for stanza in re.split(r"\n\s*\n", re.sub(r"^#.*\n?", "", text, flags=re.M)):
        fields = {key.lower(): value.split() for key, value in re.findall(r"^([\w-]+):((?:.*)(?:\n[ \t].*)*)", stanza, re.M)}
        if fields.get("enabled", ["yes"])[0:1] != ["no"]:
            found |= {(address.rstrip("/"), suite) for address in fields.get("uris", []) for suite in fields.get("suites", [])}
    return found


def going(said: str) -> set[str]:
    """The packages that an apt-get which only says what it would do (-s) would take out."""
    return {line.split()[1] for line in said.splitlines() if line.startswith(("Remv ", "Purg "))}


class Apt:
    """Ubuntu's packages."""

    def __init__(self, proc: Proc, files: Files, net: Net, sleep=time.sleep) -> None:
        """The command runner, the file layer, the downloads; sleep is replaced in tests."""
        self.proc = proc
        self.files = files
        self.net = net
        self.ledger = files.ledger
        self.sleep = sleep
        self.fresh = False                     # whether this run has asked the repositories what they have
        self.told: dict[str, set[str]] = {}    # what dpkg said of each package…
        self.seen: tuple = ()                  # …when its files were these

    # --- waiting for other programs ---
    def lock_holder(self) -> int | None:
        """PID of the process holding an apt or dpkg lock, None if none (from /proc/locks: no sudo)."""
        locks = self.files.read_text("/proc/locks")
        for lock in LOCKS:
            try:
                inode = self.files.p(lock).stat().st_ino
            except OSError:
                continue
            for line in locks.splitlines():
                field = line.split()
                if len(field) > 5 and field[1] != "->" and field[5].split(":")[-1] == str(inode):
                    return int(field[4])
        return None

    def wait_idle(self) -> None:
        """Wait calmly while another program (usually Ubuntu's automatic updates) is using apt."""
        pid = self.lock_holder()
        if pid is None:
            return
        ui = self.proc.ui
        name = self.files.read_text(f"/proc/{pid}/comm").strip()
        if name.startswith(("unattended-upgr", "apt.systemd.dai")):
            what = "Ubuntu is installing its automatic updates in the background"
        elif name == "packagekitd":
            what = "The Software app is installing or updating something"
        else:
            what = f"Another program ({name or f'PID {pid}'}) is installing software"
        ui.info(f"{what}.")
        ui.info(f"Nothing is wrong: {NAME} waits for it and goes on by itself (a slow connection makes it longer).")
        waited = 0
        while self.lock_holder() is not None:
            if waited >= WAIT_LIMIT:
                raise KinobuError(E_APT, f"The system is still busy after {WAIT_LIMIT // 60} minutes "
                                  f"({name or pid}): try again later.")
            self.sleep(5)
            waited += 5
            if waited % 300 == 0:
                ui.info(f"Still waiting ({waited // 60} min)…")
        ui.ok("The system is free, going on")

    # --- packages ---
    def get(self, *args: str, must: bool = True) -> bool:
        """Non-interactive apt-get with sudo: waits for other apt users, finishes what a cut left halfway, keeps changed config
        files. Whether it went well; when it must, a failure ends the step."""
        self.wait_idle()
        self.repair()
        done = self.proc.run([*APT_GET, *args], root=True, check=False).ok
        if must and not done:
            raise KinobuError(E_APT, f"apt-get {args[0]} failed", "the log says why; running Kinobu again goes on from here")
        return done

    def update(self) -> None:
        """Ask every source of programs what it has. One that has nothing for this Ubuntu (an old one of the person's, a vendor
        that is down) does not stop the others: the lists of the rest are there, and what is missing is told where it is needed."""
        ui = self.proc.ui
        at, done = ui.log_end(), self.get("update", must=False)
        names = sorted({found[1] for line in ui.logged(at).splitlines() if (found := NO_SOURCE.match(line) or OLD_KEY.match(line))})
        if not done and not self.proc.ok(["apt-cache", "policy"]):
            raise KinobuError(E_APT, f"Ubuntu cannot read its sources of programs{': ' + ', '.join(names[:3]) if names else ''}",
                              "a file of /etc/apt/sources.list.d is wrong, and nothing is updated until it is put right: the log says which one")
        if names or not done:
            ui.warn(f"Not every source of programs of this computer works{': ' + ', '.join(names[:3]) if names else ''}. What comes from it "
                    "is not updated; the rest is")
        self.fresh = True

    def upgrade(self) -> None:
        """Every update there is. When putting them all would take out the desktop or something that the person asked for (a source
        that does not fit), only the ones that take nothing out."""
        if lost := self.simulate("full-upgrade") & (set(PROTECTED) | self.manual()):
            self.proc.ui.warn(f"Some updates are left for later: with them {sorted(lost)[0]} would have gone")
            self.get("upgrade", "--with-new-pkgs")
        else:
            self.get("full-upgrade")

    def get_packages(self, *args: str) -> None:
        """An apt-get install. If it fails with lists of another day, they are asked for again and it is tried once more: the
        repositories no longer have the versions that old lists name (404), as on an Ubuntu installed some weeks ago."""
        try:
            self.get("install", *args)
        except KinobuError:
            if self.fresh:
                raise
            self.proc.ui.info("It did not work: the list of programs is brought up to date, and it is tried again")
            self.update()
            self.get("install", *args)

    def that_fit(self, names: list[str], lean: bool = False, whole: bool = False) -> tuple[list[str], str]:
        """The ones of these that can be put with what the computer has, without taking out what the person asked for, and why the
        others cannot; nearly always all and "". APT puts all or none, and one that clashes (the Node.js of its maker has its own
        npm) would leave out the rest. whole: they are one thing, all or none."""
        self.wait_idle()
        self.repair()
        keep, lost, good = set(PROTECTED) | self.manual(), set(), []

        def fit(some: list[str]) -> bool:
            """APT can, and nothing of that goes."""
            said = self.proc.run(["apt-get", "-s", "install", *(["--no-install-recommends"] if lean else []), *some],
                                 capture=True, check=False, live=False, env={"LC_ALL": "C"})
            lost.update(gone := going(said.out) & keep)
            return said.ok and not gone

        if fit(names):
            return names, ""
        for name in names if len(names) > 1 and not whole else []:
            if fit([*good, name]):
                good.append(name)
        why = f"would take out {', '.join(sorted(lost))}" if lost else "cannot be put with what this computer has"
        return good, f"{' '.join(name for name in names if name not in good)} {why}"

    def install(self, names: list[str], lean: bool = False) -> None:
        """Install packages (lean: without what they recommend)."""
        self._put(names, *(["--no-install-recommends"] if lean else []), *names)

    def install_file(self, name: str, deb: Path, sha256: str) -> None:
        """Install the package of a .deb file, the one that has this checksum, from a copy of root's."""
        copy = f"{ARCHIVES}/{deb.name}"
        try:
            self.files.hand_over(deb, copy, sha256)
            self._put([name], str(self.files.p(copy)))
        finally:
            self.files.remove(copy)

    def _put(self, names: list[str], *args: str) -> None:
        """Install, with what arrives written down."""
        new = [name for name in names if not self.installed(name)]
        with self.ledger.announced("apt", new, user=False, arrived=self.there, program=catalogue.program_of):
            self.get_packages(*args)

    def simulate(self, *args: str) -> set[str]:
        """The packages an apt-get action would take out (nothing is done, no password)."""
        return going(self.proc.ask(["apt-get", "-s", *args], env={"LC_ALL": "C"}))

    def beyond(self, names: list[str]) -> set[str]:
        """What purging these packages would also take and nobody asked for: packages the person installed, and
        what the desktop cannot lose."""
        asked = self.manual()
        return {p for p in self.simulate("purge", *names) if p in PROTECTED or (p not in names and p in asked)}

    def split(self, names: list[str]) -> tuple[list[str], dict[str, str]]:
        """Which of these packages can go, and which stay with the package that would have gone too."""
        stayed: dict[str, str] = {}
        go = [name for name in names if self.installed(name)]
        while go and (more := self.beyond(go)):
            alone = {name: sorted(found) for name in go if (found := self.beyond([name]))}
            stayed.update({name: found[0] for name, found in alone.items()} or {go[-1]: sorted(more)[0]})
            go = [name for name in go if name not in stayed]
        return go, stayed

    def remove(self, names: list[str], purge: bool = False) -> dict[str, str]:
        """Take packages out, but never one whose removal takes something nobody asked for: what stayed, as
        split() says. Ubuntu's own that go are written down, with the ones that went with them; Kinobu's leave
        the list."""
        self.settle()
        halfway = [n for n in names if purge and self.left_version(n)]      # out, but for their settings
        go, stayed = self.split(names)
        go = [*go, *halfway]
        if not go:
            return stayed
        action, ours = "purge" if purge else "remove", {item.name: item for item in self.ledger.items("apt")}
        going = {name for name in self.simulate(action, *go) if self.there(name)}
        theirs = [] if set(go) <= set(ours) else sorted(going - set(ours))
        with self.ledger.announced("gone", theirs, user=False, arrived=lambda name: not self.there(name)):
            self.take_out(action, *go)
        for name in going & set(ours):
            if not self.there(name):
                self.ledger.drop(ours[name])
        return stayed

    def autoremove(self) -> None:
        """Take out what nothing needs any more, and APT's downloads; never when the desktop would go."""
        self.settle()
        if danger := self.simulate("autoremove", "--purge") & set(PROTECTED):
            self.proc.ui.warn(f"The packages nothing needs were left alone: {sorted(danger)[0]} would have gone too")
        else:
            self.take_out("autoremove", "--purge")
        self.get("clean")

    def take_out(self, *args: str) -> None:
        """An apt-get that removes. APT forgets which packages were automatic before it takes them out: after a power
        cut the ones still there would look like the person's. They are written down first, for settle()."""
        if self.ledger.paths is not None and (going := self.simulate(*args) - self.manual()):
            self.files.put(self.ledger.paths.removing, "".join(f"{name}\n" for name in sorted(going)))
            self.files.on_disk(self.ledger.paths.removing)      # on the disk before APT starts: a power cut left it empty
        self.get(*args)
        self.forget_removal()

    def forget_removal(self) -> None:
        """The removal ended: its note goes."""
        if self.ledger.paths is not None and self.files.is_file(self.ledger.paths.removing):
            self.files.remove(self.ledger.paths.removing)

    def settle(self) -> None:
        """Before choosing what goes: a removal that was cut leaves packages half out, which are neither installed
        nor gone, and automatic ones that look like the person's."""
        self.wait_idle()
        self.repair()
        if self.ledger.paths is None or not self.files.is_file(self.ledger.paths.removing):
            return
        names = [n for n in self.files.read_text(self.ledger.paths.removing).split() if self.installed(n)]
        if names:
            self.proc.run(["apt-mark", "auto", *names], root=True, live=False)
        self.forget_removal()

    def interrupted(self) -> bool:
        """True when dpkg was cut halfway: its journal has entries, or packages are half done. (`dpkg --audit` also speaks of
        what no repair mends.)"""
        journal = [n for n in self.files.listdir("/var/lib/dpkg/updates") if n.isdigit()]
        states = self.proc.out(["dpkg-query", "-W", "-f=${db:Status-Status} ${db:Status-Eflag}\\n"]).splitlines()
        return bool(journal) or not set(states) <= {f"{state} ok" for state in ("installed", *OUT)}

    def repair(self) -> None:
        """Finish an installation that was cut halfway (a power cut, a closed terminal): apt refuses to
        do anything else until then."""
        if not self.interrupted():
            return
        self.proc.ui.info("An earlier installation was cut halfway: it is finished first")
        self.proc.run(["env", "DEBIAN_FRONTEND=noninteractive", "dpkg", "--force-confdef", "--force-confold",
                       "--configure", "-a"], root=True, check=False)     # what is still missing, apt brings next
        try:
            self.proc.run([*APT_GET, "--fix-broken", "install"], root=True)
        except KinobuError as e:
            raise KinobuError(E_APT, "An earlier installation was cut halfway and could not be finished",
                              "the log says which package fails") from e

    def states(self, package: str) -> set[str]:
        """What dpkg says of a package, in each architecture it is in: "installed", "unpacked", "config-files"… All are asked about at
        once, and again only when dpkg has written something: one by one, a run waits for it forty times."""
        now = tuple(map(self.files.stamp, STATUS))
        if now != self.seen or not all(now):
            told: dict[str, set[str]] = {}
            for line in self.proc.ask(["dpkg-query", "-W", "-f=${Package}:${Architecture} ${db:Status-Status}\\n"]).splitlines():
                name, _, state = line.partition(" ")                    # APT says "steam-libs:i386" of one that is not of this computer's kind
                for one in {name, name.partition(":")[0]}:
                    told.setdefault(one, set()).add(state)
            self.told, self.seen = told, now
        return self.told.get(package, set())

    def installed(self, package: str) -> bool:
        """True when a package is installed, whole."""
        return "installed" in self.states(package)

    def there(self, package: str) -> bool:
        """True also for one that was left halfway, which `repair` ends installing."""
        return bool(self.states(package) - OUT)

    def all_there(self) -> set[str]:
        """Every package on the computer, the ones left halfway too; one of another architecture also with it, as it is asked for."""
        self.states("")
        return {name for name, states in self.told.items() if states - OUT and name.partition(":")[2] not in OF_HERE}

    def there_for(self, arch: str) -> set[str]:
        """The packages of another architecture that there are."""
        return {name for name in self.all_there() if name.endswith(f":{arch}")}

    # --- other architectures ---
    def architectures(self) -> set[str]:
        """The other ones whose packages Ubuntu may install here, besides its own."""
        return set(self.proc.ask(["dpkg", "--print-foreign-architectures"]).split())

    def allow(self, arch: str) -> None:
        """Let Ubuntu install the packages of another architecture (`i386`, of 32 bits). What there is of it is asked of the sources again."""
        with self.ledger.announced("arch", [arch], user=False, arrived=lambda name: name in self.architectures()):
            self.dpkg_architecture("add", arch)
        self.fresh = False

    def disallow(self, arch: str) -> None:
        """No more of them, and out with those that nobody needs. dpkg refuses while there is any other."""
        if left := self.of_nobody(arch):
            self.take_out("purge", "--allow-remove-essential", *sorted(left))
        self.dpkg_architecture("remove", arch)

    def of_nobody(self, arch: str) -> set[str]:
        """What there is of another architecture, when nobody needs any of it: APT never takes out by itself what has the name of something
        that the computer cannot be without (`libc6:i386`). Empty as soon as somebody asked for one, a program of here names one, one has no
        twin of this computer's (Wine's), or something else would go with them."""
        left, named = self.there_for(arch), set()
        for line in self.proc.ask(["dpkg-query", "-W", "-f=${Package}:${Architecture} ${Pre-Depends} ${Depends} ${Recommends}\\n"]).splitlines():
            if not line.partition(" ")[0].endswith(f":{arch}"):
                named.update(re.findall(rf"[\w.+-]+:{arch}\b", line))
        twins = all(any(self.installed(f"{name.partition(':')[0]}:{one}") for one in OF_HERE) for name in left)
        return left if left and twins and not left & (self.manual() | named) and self.simulate("purge", *sorted(left)) <= left else set()

    def dpkg_architecture(self, action: str, arch: str) -> None:
        """Add one, or remove it."""
        self.proc.run(["dpkg", f"--{action}-architecture", arch], root=True)

    def manual(self) -> set[str]:
        """The packages someone asked for (APT marks as automatic the ones Ubuntu's installer and the
        dependencies brought)."""
        return set(self.proc.ask(["apt-mark", "showmanual"]).split())

    def version(self, package: str) -> str:
        """The installed version of a package, "" when it is not installed."""
        if not self.installed(package):
            return ""
        return self.proc.out(["dpkg-query", "-W", "-f=${Version}", package]).strip()

    def left_version(self, package: str) -> str:
        """The version of a package that was taken out but keeps its settings, "" for any other."""
        state, _, version = self.proc.out(["dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", package]).partition(" ")
        return version.strip() if state == "config-files" else ""

    def candidate(self, package: str) -> bool:
        """True when the repositories have a version of the package to install."""
        policy = self.proc.out(["apt-cache", "policy", package], env={"LC_ALL": "C"})
        return "Candidate:" in policy and "Candidate: (none)" not in policy

    def missing(self, packages: list[str]) -> tuple[list[str], list[str]]:
        """(packages to install, packages the repositories do not have), skipping installed ones."""
        todo, unavailable = [], []
        for package in packages:
            if self.installed(package):
                continue
            (todo if self.candidate(package) else unavailable).append(package)
        return todo, unavailable

    def version_ge(self, a: str, b: str) -> bool:
        """True when Debian version a >= b."""
        return self.proc.ok(["dpkg", "--compare-versions", a, "ge", b])

    def reboot_required(self) -> list[str]:
        """Packages that asked for a restart (Ubuntu's /var/run/reboot-required.pkgs)."""
        if not self.files.exists("/var/run/reboot-required"):
            return []
        pkgs = self.files.read_text("/var/run/reboot-required.pkgs").split()
        return sorted(set(pkgs)) or ["the system"]

    # --- signing keys ---
    def keys(self, key_file: Path) -> dict[str, bool]:
        """The primary keys in a key file (armored or not): the fingerprint of each one, and whether it still counts (its
        maker gives it an end, and it may have come)."""
        out = self.proc.out([*self.gpg(), "--show-keys", "--with-colons", "--with-fingerprint", str(key_file)])
        found, good, primary = {}, False, False
        for line in out.splitlines():
            kind, *field = line.split(":")
            if kind in ("pub", "sec"):
                primary, good = True, field[0] not in ("e", "r") and not (field[5].isdigit() and int(field[5]) < time.time())
            elif kind in ("sub", "ssb"):
                primary = False
            elif kind == "fpr" and primary:
                found[field[8].upper()], primary = good, False
        return found

    def gpg(self) -> list[str]:
        """gpg with a folder of its own that goes at the end: with the person's it would make them one (~/.gnupg)."""
        home = self.files.temp_file("gnupg")
        home.mkdir(mode=0o700, exist_ok=True)
        return ["gpg", "--homedir", str(home), "--batch"]

    def is_key(self, path: str, fingerprints: tuple[str, ...]) -> bool:
        """True when there is a vendor's key at a path that still counts, and nothing else."""
        found = self.keys(self.files.p(path)) if self.files.is_file(path) else {}
        return all(found.values()) and bool(found) and set(found) <= {f.replace(" ", "").upper() for f in fingerprints}

    def key_file(self, url: str, fingerprints: tuple[str, ...]) -> Path:
        """Download a signing key and check it is the vendor's (a pinned fingerprint); its temp path."""
        tmp = self.files.temp_file("key-" + str(abs(hash(url))))
        self.net.download(url, tmp)
        if not self.is_key(str(tmp), fingerprints):
            found = self.keys(self.files.p(tmp))
            if found and not all(found.values()):
                raise KinobuError(E_KEY, f"The signing key from {url} has ended", "its maker has not put the next one there yet")
            raise KinobuError(E_KEY, f"The signing key from {url} is not the expected one ({', '.join(found) or 'unreadable'})",
                              "the vendor may have changed it")
        return tmp

    def key_bytes(self, key: Path, dest: str) -> bytes:
        """The key as APT wants it: as it is for .asc, dearmored otherwise."""
        real = self.files.p(key)
        if dest.endswith(".asc"):
            return real.read_bytes()
        out = self.files.temp_file(real.name + ".gpg")
        self.proc.run([*self.gpg(), "--yes", "--dearmor", "-o", str(out), str(real)], live=False)
        return out.read_bytes()
