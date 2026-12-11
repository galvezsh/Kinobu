"""The only code that touches the machine: commands, files, downloads, packages, settings.

Blocks get a System (or the tests' FakeSystem) and never run anything themselves.
"""

from pathlib import Path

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
        self.net = Net(self.proc, self.files)
        self.apt = Apt(self.proc, self.files, self.net)
        self.dconf = Dconf(self.proc)

    @property
    def system_writes(self) -> bool:
        """False in user runs: system files are someone else's job."""
        return self.files.system_writes

    def snap_installed(self, name: str) -> bool:
        """True when a snap is installed."""
        return self.proc.ok(["snap", "list", name])

    def user_unit_enabled(self, unit: str) -> bool:
        """True when a systemd user unit is enabled."""
        return self.proc.out(["systemctl", "--user", "is-enabled", unit]).strip() == "enabled"

    def unit_state(self, unit: str) -> str:
        """`systemctl is-enabled` of a system unit ("enabled", "masked", "" when unknown)."""
        return self.proc.out(["systemctl", "is-enabled", unit]).strip()
