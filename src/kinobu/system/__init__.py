"""The only code that touches the machine: commands, files, downloads, packages, settings.

Blocks get a System (or the tests' FakeSystem) and never run anything themselves.
"""

import os
from pathlib import Path

from kinobu import catalogue
from kinobu.errors import E_COMMAND, KinobuError
from kinobu.system import camera
from kinobu.system.apt import Apt
from kinobu.system.dconf import Dconf
from kinobu.system.files import Files
from kinobu.system.net import Net
from kinobu.system.proc import Proc
from kinobu.ui.term import Ui


class System:
    """The machine as the blocks see it."""

    def __init__(self, ui: Ui, root: Path = Path("/"), system_writes: bool = True) -> None:
        """Build the parts around one command runner."""
        self.ui = ui
        self.proc = Proc(ui)
        self.files = Files(self.proc, root, system_writes)
        self.ledger = self.files.ledger
        self.home = Path(os.path.expanduser("~"))
        self.net = Net(self.proc, self.files)
        self.apt = Apt(self.proc, self.files, self.net)
        self.dconf = Dconf(self.proc, self.ledger)

    def infrared(self) -> str:
        """The path of the infrared camera, "" without one."""
        return camera.infrared()

    def howdys_camera(self) -> str:
        """The one that face unlock was told to use, "" when it is gone or is another kind now."""
        return camera.configured()

    @property
    def system_writes(self) -> bool:
        """False in user runs: system files are someone else's job."""
        return self.files.system_writes

    # --- snaps ---
    def snap_installed(self, name: str) -> bool:
        """True when a snap is installed."""
        return name in self.all_snaps()

    def all_snaps(self) -> set[str]:
        """Every installed snap."""
        if self.proc.which("snap") is None:
            return set()
        return {line.split()[0] for line in self.proc.ask(["snap", "list"]).splitlines()[1:] if line.strip()}

    def snap_install(self, name: str, *flags: str) -> None:
        """Install a snap."""
        new = [] if self.snap_installed(name) else [name]
        with self.ledger.announced("snap", new, user=False, arrived=self.snap_installed, program=catalogue.program_of):
            self.proc.run(["snap", "install", name, *flags], root=True)

    def snap_refresh(self) -> None:
        """Update every snap."""
        self.proc.run(["snap", "refresh"], root=True)

    # --- services ---
    def unit_state(self, unit: str, scope: str = "system") -> str:
        """`systemctl is-enabled` of a unit of the system, of the user or of every user ("global"): "enabled",
        "masked"… and "" when there is none."""
        argv = ["systemctl", *([] if scope == "system" else [f"--{scope}"]), "is-enabled", unit]
        state = self.proc.ask(argv, fine=range(5)).strip()
        if not state:
            raise KinobuError(E_COMMAND, f"systemd could not say how {unit} is", "the log says why")
        return "" if state == "not-found" else state

    def unit(self, action: str, name: str, scope: str = "system", now: bool = False) -> None:
        """enable, disable, mask or unmask a unit (now: start or stop it too), and write down what it was."""
        before = self.unit_state(name, scope)
        argv = ["systemctl", *([] if scope == "system" else [f"--{scope}"]), action, *(["--now"] if now else []), name]
        self.proc.run(argv, root=scope != "user", live=False)
        after = self.unit_state(name, scope)
        if after != before:
            self.ledger.record("unit", f"{scope}:{name}", user=scope == "user", was=before, now=after)

    def reload_units(self, scope: str = "system") -> None:
        """Let systemd read unit files that changed."""
        user = scope == "user"
        self.proc.run(["systemctl", *(["--user"] if user else []), "daemon-reload"], root=not user, check=not user,
                      live=False)

    # --- the user's groups and choices ---
    def join_group(self, user: str, group: str) -> None:
        """Add a user to a group (it counts from the next login)."""
        with self.ledger.announced("group", [f"{user}:{group}"], user=False, arrived=lambda name: name in self.members()):
            self.proc.run(["usermod", "-aG", group, user], root=True, live=False)

    def members(self) -> set[str]:
        """Who was put in each group, as "user:group"."""
        lines = [line.split(":") for line in self.files.read_text("/etc/group").splitlines() if line.count(":") == 3]
        return {f"{user}:{line[0]}" for line in lines for user in line[3].split(",") if user}

    def leave_group(self, user: str, group: str) -> None:
        """Take a user out of a group."""
        self.proc.run(["gpasswd", "-d", user, group], root=True, live=False, check=False)

    def choice(self, what: str) -> str:
        """The default browser ("browser") or the folder of npm's global tools the user's ~/.npmrc names
        ("npm-prefix"), "" without one."""
        if what == "browser":
            return self.proc.out(["xdg-settings", "get", "default-web-browser"]).strip()
        lines = [line.partition("=") for line in self.files.read_text(self.home / ".npmrc").splitlines()]
        return next((value.strip() for key, _, value in lines if key.strip() == "prefix"), "")

    def choose(self, what: str, value: str) -> None:
        """Change one of those choices and write down what it was; "" takes npm's folder back to its own."""
        before = self.choice(what)
        if what == "browser":
            argv = ["xdg-settings", "set", "default-web-browser", value]
        else:
            argv = ["npm", "config", "set", "prefix", value] if value else ["npm", "config", "delete", "prefix"]
        self.proc.run(argv, live=False)
        self.ledger.record("choice", what, user=True, was=before, now=value)
